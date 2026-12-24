# Toolchain file to build the runtime for macOS on Linux:
#
#     cmake -G Ninja -S . -B build -DCMAKE_TOOLCHAIN_FILE=cmake/macos-cross.cmake \
#         -DJMODELICA_MACOS_ARCH=arm64 -DCMAKE_BUILD_TYPE=Release
#
# zig, flang and llvm-ar have to be on the PATH. Zig has a C compiler, a linker, and the
# headers of the C library of macOS. flang compiles BLAS and LAPACK. The result is static
# libraries, which Apple's tools link into an FMU on the user's Mac, and the test programs,
# which can only run there.

set(CMAKE_SYSTEM_NAME Darwin)
set(JMODELICA_MACOS_ARCH arm64 CACHE STRING "arm64 or x86_64")
set(CMAKE_TRY_COMPILE_PLATFORM_VARIABLES JMODELICA_MACOS_ARCH)
set(CMAKE_SYSTEM_PROCESSOR ${JMODELICA_MACOS_ARCH})
string(REPLACE arm64 aarch64 JM_ZIG_ARCH ${JMODELICA_MACOS_ARCH})
set(JM_MACOS_VERSION 11.0)

find_program(JM_ZIG zig REQUIRED)
find_program(JM_FLANG flang REQUIRED)
find_program(JM_LLVM_AR llvm-ar REQUIRED)
find_program(JM_LLVM_RANLIB llvm-ranlib REQUIRED)

# Zig adds checks for undefined behaviour that stop the program, and does not accept the date
# of the build in the source, unless told otherwise.
set(JM_ZIG_FLAGS -target ${JM_ZIG_ARCH}-macos.${JM_MACOS_VERSION} -fno-sanitize=undefined
    -Wno-date-time)
set(CMAKE_C_COMPILER ${JM_ZIG} cc ${JM_ZIG_FLAGS})
set(CMAKE_CXX_COMPILER ${JM_ZIG} c++ ${JM_ZIG_FLAGS})
# The configuration file of the flang from conda-forge is for programs that run on Linux.
set(CMAKE_Fortran_COMPILER ${JM_FLANG} --no-default-config
    -target ${JMODELICA_MACOS_ARCH}-apple-macos${JM_MACOS_VERSION})
set(CMAKE_AR ${JM_LLVM_AR} CACHE FILEPATH "")
set(CMAKE_RANLIB ${JM_LLVM_RANLIB} CACHE FILEPATH "")
# Zig links the test programs, and nothing links Fortran on its own.
set(CMAKE_TRY_COMPILE_TARGET_TYPE STATIC_LIBRARY)
