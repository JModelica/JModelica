# Builds the numerical libraries JModelica links into every FMU, as static
# libraries. Sundials is downloaded as its authors released it and patched
# (Fetch.cmake); the sources of the others are in this directory.
#
# Why built here rather than taken from the host's package manager:
#
#   * The runtime reaches into KINSOL's private KINMemRec structure, so it is
#     tied to one Sundials version. Distributions ship 6.x and 7.x, which
#     changed or removed those internals.
#   * sundials-2.7.0 is built with Modelon's fixes (KINSOL line-search
#     termination, MAX_RECVR, the CVODE backward-difference fallback), in
#     patches/. No packaged Sundials has them, and the solver behaviour depends
#     on them.
#   * An FMU is a self-contained shared library. Linking these statically is
#     what lets it run on a machine that has none of them installed.
#
# The legacy CMakeLists.txt files inside the libraries are left alone; they
# require CMake policies that CMake 4 no longer accepts.

include(CheckLanguage)
include("${CMAKE_CURRENT_SOURCE_DIR}/Fetch.cmake")

set(JM_THIRDPARTY_PREFIX "ThirdParty")

# --- Sundials 2.7.0 ----------------------------------------------------------

jm_fetch(sundials
    FILE sundials-2.7.0.tar.gz
    SHA256 d39fcac7175d701398e4eb209f7e92a5b30a78358d4a0c0fcc23db23c11ba104
    URL https://github.com/LLNL/sundials/releases/download/v2.7.0/sundials-2.7.0.tar.gz
    PATCH_DIR sundials-2.7.0
    PATCHES
        "${CMAKE_CURRENT_SOURCE_DIR}/patches/sundials-2.7.0_src_cvode(s)_bdiff.patch"
        "${CMAKE_CURRENT_SOURCE_DIR}/patches/sundials-2.7.0_src_kinsol_kinsol.c.patch"
        "${CMAKE_CURRENT_SOURCE_DIR}/patches/sundials-2.7.0_src_kinsol_kinsol.c_KIN_REPTD_SYSFUNC_ERR.patch")
set(SUNDIALS_SRC "${JM_sundials_DIR}/sundials-2.7.0")
set(SUNDIALS_STAGE "${CMAKE_CURRENT_BINARY_DIR}/Sundials")

# Values for sundials_config.in, which is the library's own template.
set(PACKAGE_VERSION "2.7.0")
set(F77_MANGLE_MACRO1 "#define SUNDIALS_F77_FUNC(name,NAME) name ## _")
set(F77_MANGLE_MACRO2 "#define SUNDIALS_F77_FUNC_(name,NAME) name ## _")
set(PRECISION_LEVEL "#define SUNDIALS_DOUBLE_PRECISION 1")
set(SUNDIALS_USE_GENERIC_MATH ON)
set(F77_MPI_COMM_F2C "#define SUNDIALS_MPI_COMM_F2C 0")
set(SUNDIALS_EXPORT "#define SUNDIALS_EXPORT")
configure_file("${SUNDIALS_SRC}/include/sundials/sundials_config.in"
               "${SUNDIALS_STAGE}/include/sundials/sundials_config.h")

foreach(component sundials nvector kinsol cvode)
    file(GLOB headers "${SUNDIALS_SRC}/include/${component}/*.h")
    file(COPY ${headers} DESTINATION "${SUNDIALS_STAGE}/include/${component}")
endforeach()
# Private header, needed by jmi_kinsol_solver.c.
file(COPY "${SUNDIALS_SRC}/src/kinsol/kinsol_impl.h"
     DESTINATION "${SUNDIALS_STAGE}/include/kinsol")
# The same for jmi_ode_jacobian.c.
file(COPY "${SUNDIALS_SRC}/src/cvode/cvode_impl.h"
     DESTINATION "${SUNDIALS_STAGE}/include/cvode")

set(SUNDIALS_SHARED_SRC
    sundials_band.c sundials_dense.c sundials_direct.c sundials_iterative.c
    sundials_math.c sundials_nvector.c sundials_spbcgs.c sundials_spfgmr.c
    sundials_spgmr.c sundials_sptfqmr.c)
list(TRANSFORM SUNDIALS_SHARED_SRC PREPEND "${SUNDIALS_SRC}/src/sundials/")

add_library(sundials_nvecserial STATIC
    "${SUNDIALS_SRC}/src/nvec_ser/nvector_serial.c"
    "${SUNDIALS_SRC}/src/sundials/sundials_math.c")

add_library(sundials_kinsol STATIC
    "${SUNDIALS_SRC}/src/kinsol/kinsol.c"
    "${SUNDIALS_SRC}/src/kinsol/kinsol_io.c"
    "${SUNDIALS_SRC}/src/kinsol/kinsol_direct.c"
    "${SUNDIALS_SRC}/src/kinsol/kinsol_dense.c"
    ${SUNDIALS_SHARED_SRC})

add_library(sundials_cvode STATIC
    "${SUNDIALS_SRC}/src/cvode/cvode.c"
    "${SUNDIALS_SRC}/src/cvode/cvode_io.c"
    "${SUNDIALS_SRC}/src/cvode/cvode_direct.c"
    "${SUNDIALS_SRC}/src/cvode/cvode_dense.c"
    ${SUNDIALS_SHARED_SRC})

foreach(target sundials_nvecserial sundials_kinsol sundials_cvode)
    target_include_directories(${target}
        PUBLIC  "${SUNDIALS_STAGE}/include"
        PRIVATE "${SUNDIALS_SRC}/src/sundials")
endforeach()
target_include_directories(sundials_kinsol PRIVATE "${SUNDIALS_SRC}/src/kinsol")
target_include_directories(sundials_cvode  PRIVATE "${SUNDIALS_SRC}/src/cvode")

install(TARGETS sundials_nvecserial sundials_kinsol sundials_cvode
        ARCHIVE DESTINATION "${JM_THIRDPARTY_PREFIX}/Sundials/lib")
install(DIRECTORY "${SUNDIALS_STAGE}/include"
        DESTINATION "${JM_THIRDPARTY_PREFIX}/Sundials")
install(FILES "${SUNDIALS_SRC}/LICENSE"
        DESTINATION "${JM_THIRDPARTY_PREFIX}/Sundials")

# --- cminpack 1.3.2 ----------------------------------------------------------

set(CMINPACK_SRC "${CMAKE_CURRENT_SOURCE_DIR}/Minpack/cminpack-1.3.2")
file(GLOB CMINPACK_FILES "${CMINPACK_SRC}/*.c")
add_library(cminpack STATIC ${CMINPACK_FILES})
target_compile_definitions(cminpack PUBLIC CMINPACK_NO_DLL)
target_include_directories(cminpack PUBLIC "${CMINPACK_SRC}")

install(TARGETS cminpack
        ARCHIVE DESTINATION "${JM_THIRDPARTY_PREFIX}/Minpack/lib")
install(FILES "${CMINPACK_SRC}/cminpack.h" "${CMINPACK_SRC}/minpack.h"
        DESTINATION "${JM_THIRDPARTY_PREFIX}/Minpack/include")
install(FILES "${CMINPACK_SRC}/CopyrightMINPACK.txt"
        DESTINATION "${JM_THIRDPARTY_PREFIX}/Minpack")

# --- Reference BLAS and LAPACK -----------------------------------------------
#
# The reference implementation on purpose: it has no processor-specific kernels,
# so one archive is valid on every CPU of its architecture.
#
# Building it needs a Fortran compiler. *Linking* it does not: lapack_support.c
# replaces the only routines that call into the Fortran runtime, so a machine
# that compiles FMUs needs a C compiler and nothing more.

check_language(Fortran)
if(NOT CMAKE_Fortran_COMPILER)
    message(FATAL_ERROR
        "A Fortran compiler is needed to build the vendored BLAS and LAPACK. "
        "Install gfortran (Debian/Ubuntu: gfortran; macOS: brew install gcc; "
        "MSYS2: mingw-w64-ucrt-x86_64-gcc-fortran).")
endif()
enable_language(Fortran)

file(GLOB BLAS_FILES "${CMAKE_CURRENT_SOURCE_DIR}/Blas/*.f")
file(GLOB LAPACK_FILES "${CMAKE_CURRENT_SOURCE_DIR}/Lapack/*.f")
list(FILTER BLAS_FILES EXCLUDE REGEX "/xerbla\\.f$")
# Nothing calls dlasq3 and dlasq4, and they keep data between calls. dlasq2 calls dlazq3, which does not.
list(FILTER LAPACK_FILES EXCLUDE REGEX "/(xerbla|dlamch|dlasq[34])\\.f$")

add_library(blas STATIC ${BLAS_FILES}
    "${CMAKE_CURRENT_SOURCE_DIR}/Lapack/lapack_support.c")
add_library(lapack STATIC ${LAPACK_FILES})
# Several threads use these at the same time. Without -frecursive, gfortran gives a local array that is larger than a
# limit, which was 32768 bytes before version 10, a fixed place in memory, which all threads share. flang does not.
foreach(target blas lapack)
    target_compile_options(${target} PRIVATE
        $<$<COMPILE_LANG_AND_ID:Fortran,GNU>:-std=legacy;-w;-frecursive>
        # As in the runtime: without it, arm64 gets other results than x86_64. jmi_dense_lu.c relies on it.
        $<$<COMPILE_LANG_AND_ID:Fortran,GNU,LLVMFlang>:-ffp-contract=off>)
endforeach()
target_link_libraries(lapack PUBLIC blas)

install(TARGETS blas lapack ARCHIVE DESTINATION "${RTLIB_LIB_DIR}")
install(FILES "${CMAKE_CURRENT_SOURCE_DIR}/Lapack/COPYING"
        DESTINATION "${JM_THIRDPARTY_PREFIX}/Lapack")

# None of this is code JModelica maintains, and warnings in it are not
# actionable here.
foreach(target sundials_nvecserial sundials_kinsol sundials_cvode cminpack blas lapack)
    set_target_properties(${target} PROPERTIES
        POSITION_INDEPENDENT_CODE ON
        C_STANDARD 11
        C_EXTENSIONS ON)
    target_compile_options(${target} PRIVATE
        $<$<COMPILE_LANG_AND_ID:C,GNU,Clang,AppleClang>:-w>)
endforeach()
