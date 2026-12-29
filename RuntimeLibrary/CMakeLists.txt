#    Copyright (C) 2014 Modelon AB

#    This program is free software: you can redistribute it and/or modify
#    it under the terms of the GNU General Public License version 3 as published
#    by the Free Software Foundation, or optionally, under the terms of the
#    Common Public License version 1.0 as published by IBM.

#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU General Public License, or the Common Public License, for more details.

#    You should have received copies of the GNU General Public License
#    and the Common Public License along with this program.  If not,
#    see <http://www.gnu.org/licenses/> or
#    <http://www.ibm.com/developerworks/library/os-cpl.html/> respectively.

# NOTE: CMake 2.8.6 is required since this is the version used in development.
# The script is KNOWN NOT TO WORK WITH 2.8.3 and below (ExternalProject 
# interface changes). CMake 2.8.4 and 2.8.5 are not tested.
cmake_minimum_required (VERSION 3.20 FATAL_ERROR)

project (SimulationRuntime)

#Inputs through flags
add_definitions(-DTOP_SRC)
add_definitions(-DSUNDIALS_HOME)
add_definitions(-DMINPACK_HOME)
if(NOT TOP_SRC)
    set(TOP_SRC ${CMAKE_CURRENT_SOURCE_DIR}/../)
    message(STATUS "TOP_SRC was not defined, using ${TOP_SRC}")
endif()

include_directories(${MINPACK_HOME})

# Install locations, relative to CMAKE_INSTALL_PREFIX. The prefix is what
# JMODELICA_HOME points at; the FMU makefiles look for exactly these paths.
set(RTLIB_INCLUDE_DIR include/RuntimeLibrary)
if(NOT RTLIB_LIB_DIR)
    set(RTLIB_LIB_DIR lib/RuntimeLibrary)
endif()

# These libraries are linked into an FMU, which is a shared library.
set(CMAKE_POSITION_INDEPENDENT_CODE ON)
if(MSVC)
    add_definitions(/D _CRT_SECURE_NO_WARNINGS)
endif()

# Flags shared by every runtime library.
#
# -msse2 -mfpmath=sse is not an optimisation request. It stops 32-bit x86
# evaluating doubles in the x87 unit's 80-bit registers, which makes the
# solvers' results depend on when the compiler happens to spill a register.
# x86-64 already works that way, and no other architecture has the flags.
#
# -ffp-contract=off is the same concern for the other direction: on arm64, GCC
# and Clang fuse a*b+c into one instruction by default, and x86-64 baseline
# cannot, so the same model would take different solver steps on each.
option(JMODELICA_WERROR "Treat compiler warnings in the runtime as errors" OFF)
if(NOT MSVC)
    set(JMI_C_FLAGS "-Wall -g -std=gnu11 -O2 -ffp-contract=off")
    if(CMAKE_SYSTEM_PROCESSOR MATCHES "^(i.86|x86|x86_64|amd64|AMD64)$")
        set(JMI_C_FLAGS "${JMI_C_FLAGS} -msse2 -mfpmath=sse")
    endif()
    # Stop at a write past the end of an array on the stack, instead of going on with wrong data. Not for Windows,
    # where the function that this calls is not in every version of MinGW-w64.
    if(NOT WIN32)
        set(JMI_C_FLAGS "${JMI_C_FLAGS} -fstack-protector-strong")
    endif()
    if(JMODELICA_WERROR)
        set(JMI_C_FLAGS "${JMI_C_FLAGS} -Werror")
    endif()
endif()

#Including Sundials.
message(STATUS SUNDIALS_HOME=${SUNDIALS_HOME})
include_directories(${SUNDIALS_HOME}/include)

set(RuntimeLibrary_BUILD ${SimulationRuntime_BINARY_DIR})

#Add jmi
add_subdirectory(src/jmi)

#Add fmi2
include_directories(src/jmi)
add_subdirectory(src/fmi2)

#Add fmi1_me
add_subdirectory(src/fmi1_me)

#Add fmi1_cs
include_directories(src/fmi1_me)
add_subdirectory(src/fmi1_cs)

#Add modules
include_directories(src/jmi/module_include)
add_subdirectory(src/modules)


if(EXTRA_RUNTIME_MODULES)
    set(index 1)
    foreach(module ${EXTRA_RUNTIME_MODULES})
        add_subdirectory(${module} "extra${index}")
        math(EXPR index "${index}+1")
    endforeach()
endif()

