cmake_minimum_required(VERSION 3.20)
project(JModelica VERSION 2.17 LANGUAGES C CXX)

# Set C/C++ standards
set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

message(STATUS "========================================")
message(STATUS "JModelica Build Configuration")
message(STATUS "========================================")

option(JMODELICA_SYSTEM_SUNDIALS
    "Use an installed Sundials 6 instead of the patched 2.7.0 (unsupported: loses Modelon's solver fixes)" OFF)

enable_testing()

if(CMAKE_INSTALL_PREFIX_INITIALIZED_TO_DEFAULT)
    set(CMAKE_INSTALL_PREFIX "${CMAKE_BINARY_DIR}/install" CACHE PATH
        "The JMODELICA_HOME to install into" FORCE)
endif()

# Set TOP_SRC for subprojects
set(TOP_SRC ${CMAKE_SOURCE_DIR})
set(RTLIB_LIB_DIR lib/RuntimeLibrary)

# BLAS, LAPACK, cminpack, Sundials and the external C sources of the MSL. Sets MINPACK_HOME
# and MSLCSOURCES.
add_subdirectory(ThirdParty)

if(JMODELICA_SYSTEM_SUNDIALS)
    # Conda environment detection
    if(DEFINED ENV{CONDA_PREFIX})
        set(CONDA_PREFIX $ENV{CONDA_PREFIX})
        message(STATUS "Conda environment: ${CONDA_PREFIX}")

        # Add conda paths
        list(APPEND CMAKE_PREFIX_PATH 
            "${CONDA_PREFIX}"
            "${CONDA_PREFIX}/Library"
            "${CONDA_PREFIX}/lib/cmake"
            "${CONDA_PREFIX}/Library/lib/cmake"
        )

        # Set paths for finding libraries
        set(CMAKE_LIBRARY_PATH "${CONDA_PREFIX}/lib;${CONDA_PREFIX}/Library/lib")
        set(CMAKE_INCLUDE_PATH "${CONDA_PREFIX}/include;${CONDA_PREFIX}/Library/include")

        # Include and link directories
        include_directories("${CONDA_PREFIX}/include" "${CONDA_PREFIX}/Library/include")
        link_directories("${CONDA_PREFIX}/lib" "${CONDA_PREFIX}/Library/lib")
    endif()

    find_library(SUNDIALS_CVODE_LIB NAMES sundials_cvode REQUIRED)
    find_library(SUNDIALS_KINSOL_LIB NAMES sundials_kinsol REQUIRED)
    find_library(SUNDIALS_NVECSERIAL_LIB NAMES sundials_nvecserial REQUIRED)
    find_path(SUNDIALS_INCLUDE_DIR sundials/sundials_types.h REQUIRED)
    message(STATUS "Sundials: ${SUNDIALS_KINSOL_LIB} (system)")
    include_directories(${SUNDIALS_INCLUDE_DIR})
    set(SUNDIALS_HOME ${SUNDIALS_INCLUDE_DIR}/..)
    set(JMI_SOLVER_LIBRARIES ${SUNDIALS_CVODE_LIB} ${SUNDIALS_KINSOL_LIB}
        ${SUNDIALS_NVECSERIAL_LIB} cminpack lapack blas)
else()
    message(STATUS "Sundials: 2.7.0 (patched, built here)")
    set(SUNDIALS_HOME ${CMAKE_BINARY_DIR}/ThirdParty/Sundials)
    set(JMI_SOLVER_LIBRARIES sundials_cvode sundials_kinsol sundials_nvecserial
        cminpack lapack blas)
endif()
if(UNIX)
    list(APPEND JMI_SOLVER_LIBRARIES m)
endif()

# Add RuntimeLibrary
add_subdirectory(RuntimeLibrary)

# Everything else the compiler reads from JMODELICA_HOME at run time.
if(WIN32)
    set(JM_MAKEFILE Makefile.windows)
elseif(APPLE)
    set(JM_MAKEFILE Makefile.macosx)
else()
    set(JM_MAKEFILE Makefile.linux)
endif()
install(FILES "RuntimeLibrary/Makefiles/${JM_MAKEFILE}"
        DESTINATION Makefiles RENAME MakeFile)
install(DIRECTORY Compiler/ModelicaCBackEnd/templates/ DESTINATION CodeGenTemplates)
install(DIRECTORY Compiler/ModelicaFMUXBackEnd/templates/ DESTINATION CodeGenTemplates
        FILES_MATCHING PATTERN "*.tpl")
install(DIRECTORY XML/ DESTINATION XML FILES_MATCHING PATTERN "*.xsd" PATTERN "LICENSE")
# The texts that LICENSE and README.md refer to, for the runtime and the compilers.
install(FILES RuntimeLibrary/LICENSE_CPL RuntimeLibrary/LICENSE_GPL DESTINATION .)
# lib/beaver-rt.jar, from Maven Central, does not carry the licence it is under.
install(FILES ThirdParty/Beaver/LICENSE DESTINATION ThirdParty/Beaver)
install(DIRECTORY ThirdParty/MSL/Modelica ThirdParty/MSL/ModelicaServices
        DESTINATION ThirdParty/MSL)
install(FILES ThirdParty/MSL/Complex.mo DESTINATION ThirdParty/MSL)

# Custom target for Java compiler
add_custom_target(compiler_build
    COMMAND ${CMAKE_COMMAND} -E chdir ${CMAKE_SOURCE_DIR}/Compiler 
            $<IF:$<PLATFORM_ID:Windows>,gradlew.bat,./gradlew> build
    COMMENT "Building Java compiler with Gradle"
    VERBATIM
)

message(STATUS "========================================")
message(STATUS "Configuration Complete")
message(STATUS "Build targets:")
message(STATUS "  cmake --build . (build all)")
message(STATUS "  cmake --build . --target compiler_build (Java only)")
message(STATUS "========================================")
