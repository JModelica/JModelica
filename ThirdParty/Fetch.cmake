# Third-party sources that are not in this repository. Each is an archive of a release
# of its authors, named here with its SHA-256, and unpacked into the build tree, never
# into the source tree.
#
# An archive is taken from the first of these that has it, and its SHA-256 is checked
# wherever it came from:
#   1. the folder JMODELICA_ARCHIVES, to build without network;
#   2. the mirror, JMODELICA_MIRROR;
#   3. the URL of its authors.

set(JMODELICA_ARCHIVES "$ENV{JMODELICA_ARCHIVES}" CACHE PATH
    "Folder with the third-party archives, to build without network")
set(JMODELICA_MIRROR "https://github.com/JModelica/third-party-archives/releases/download/archives-1"
    CACHE STRING "Where the third-party archives are also published")

set(JM_FETCH_DIR "${CMAKE_BINARY_DIR}/_thirdparty")

function(jm_check_hash path sha256 source)
    file(SHA256 "${path}" actual)
    if(NOT actual STREQUAL sha256)
        message(FATAL_ERROR
            "Wrong SHA-256 for ${source}\n"
            "  expected ${sha256}\n"
            "  got      ${actual}\n"
            "Nothing is built from a file that does not match.")
    endif()
endfunction()

# Sets RESULT to the path of the archive FILE, whose SHA-256 is SHA256.
function(jm_archive file sha256 url result)
    if(JMODELICA_ARCHIVES AND EXISTS "${JMODELICA_ARCHIVES}/${file}")
        jm_check_hash("${JMODELICA_ARCHIVES}/${file}" ${sha256} "${JMODELICA_ARCHIVES}/${file}")
        set(${result} "${JMODELICA_ARCHIVES}/${file}" PARENT_SCOPE)
        return()
    endif()

    set(path "${JM_FETCH_DIR}/archives/${file}")
    if(EXISTS "${path}")
        jm_check_hash("${path}" ${sha256} "${path}")
        set(${result} "${path}" PARENT_SCOPE)
        return()
    endif()

    set(failures "")
    foreach(source "${JMODELICA_MIRROR}/${file}" "${url}")
        message(STATUS "Downloading ${source}")
        file(DOWNLOAD "${source}" "${path}.part"
             TLS_VERIFY ON INACTIVITY_TIMEOUT 60 STATUS status)
        list(GET status 0 code)
        if(code EQUAL 0)
            jm_check_hash("${path}.part" ${sha256} "${source}")
            file(RENAME "${path}.part" "${path}")
            set(${result} "${path}" PARENT_SCOPE)
            return()
        endif()
        list(GET status 1 reason)
        message(STATUS "  failed: ${reason}")
        string(APPEND failures "  ${source}\n    ${reason}\n")
    endforeach()
    file(REMOVE "${path}.part")

    set(local "")
    if(JMODELICA_ARCHIVES)
        set(local "It is not in JMODELICA_ARCHIVES (${JMODELICA_ARCHIVES}) either.\n")
    endif()
    message(FATAL_ERROR
        "Cannot download ${file}. Tried:\n${failures}${local}"
        "To build without network, put ${file} into a folder and configure with\n"
        "-DJMODELICA_ARCHIVES=<folder>, or set the environment variable of that name.\n"
        "Its SHA-256 is ${sha256}.")
endfunction()

# Applies the unified diff PATCH to the files under DIR. It is done in CMake because not
# every build machine has a `patch` program. It is stricter than one: the lines that a
# hunk replaces, with those around them, must be in the file exactly once. Line numbers
# are not used.
function(jm_apply_patch patch dir)
    file(READ "${patch}" text)
    string(REPLACE "\r\n" "\n" text "${text}")
    set(target "")
    set(old_left 0)
    set(new_left 0)
    set(hunks 0)
    while(NOT text STREQUAL "")
        string(FIND "${text}" "\n" end)
        if(end EQUAL -1)
            set(line "${text}")
            set(text "")
        else()
            string(SUBSTRING "${text}" 0 ${end} line)
            math(EXPR end "${end} + 1")
            string(SUBSTRING "${text}" ${end} -1 text)
        endif()

        if(old_left GREATER 0 OR new_left GREATER 0)
            # A line of a hunk. Its first character says which side it belongs to.
            if(line STREQUAL "")
                set(kind " ")
                set(rest "")
            else()
                string(SUBSTRING "${line}" 0 1 kind)
                string(SUBSTRING "${line}" 1 -1 rest)
            endif()
            if(kind STREQUAL " ")
                string(APPEND old "${rest}\n")
                string(APPEND new "${rest}\n")
                math(EXPR old_left "${old_left} - 1")
                math(EXPR new_left "${new_left} - 1")
            elseif(kind STREQUAL "-")
                string(APPEND old "${rest}\n")
                math(EXPR old_left "${old_left} - 1")
            elseif(kind STREQUAL "+")
                string(APPEND new "${rest}\n")
                math(EXPR new_left "${new_left} - 1")
            else()
                message(FATAL_ERROR "${patch}: not a line of a hunk: ${line}")
            endif()
            if(old_left EQUAL 0 AND new_left EQUAL 0)
                set(searched "\n${content}")
                string(FIND "${searched}" "\n${old}" first)
                string(FIND "${searched}" "\n${old}" last REVERSE)
                if(old STREQUAL "" OR first EQUAL -1 OR NOT first EQUAL last)
                    message(FATAL_ERROR "${patch} does not apply: hunk ${hunks} does not match exactly "
                        "one place in ${target}")
                endif()
                string(LENGTH "${old}" length)
                math(EXPR after "${first} + ${length}")
                string(SUBSTRING "${content}" 0 ${first} head)
                string(SUBSTRING "${content}" ${after} -1 tail)
                set(content "${head}${new}${tail}")
            endif()
        elseif(line MATCHES "^\\+\\+\\+ (b/)?([^\t ]+)")
            set(name "${CMAKE_MATCH_2}")
            if(NOT target STREQUAL "")
                file(WRITE "${target}" "${content}")
            endif()
            set(target "${dir}/${name}")
            if(NOT EXISTS "${target}")
                message(FATAL_ERROR "${patch} does not apply: there is no ${target}")
            endif()
            file(READ "${target}" content)
            string(REPLACE "\r\n" "\n" content "${content}")
        elseif(line MATCHES "^@@ -[0-9]+,?([0-9]*) \\+[0-9]+,?([0-9]*) @@")
            set(old_left "${CMAKE_MATCH_1}")
            set(new_left "${CMAKE_MATCH_2}")
            if(old_left STREQUAL "")
                set(old_left 1)
            endif()
            if(new_left STREQUAL "")
                set(new_left 1)
            endif()
            set(old "")
            set(new "")
            math(EXPR hunks "${hunks} + 1")
        endif()
    endwhile()

    if(hunks EQUAL 0 OR old_left GREATER 0 OR new_left GREATER 0)
        message(FATAL_ERROR "${patch}: no hunk, or the last one is cut off")
    endif()
    file(WRITE "${target}" "${content}")
endfunction()

# jm_fetch(NAME FILE <file> SHA256 <hash> URL <url> [PATTERNS <pattern>...]
#          [PATCH_DIR <folder> PATCHES <patch>...])
#
# Unpacks the archive, or only what matches PATTERNS, into <build>/_thirdparty/NAME,
# applies the patches in PATCH_DIR below that, and sets JM_NAME_DIR to the folder. It
# does this once: again only when the archive, a pattern or a patch named here is
# another one.
function(jm_fetch name)
    cmake_parse_arguments(ARG "" "FILE;SHA256;URL;PATCH_DIR" "PATTERNS;PATCHES" ${ARGN})
    set(dir "${JM_FETCH_DIR}/${name}")
    set(JM_${name}_DIR "${dir}" PARENT_SCOPE)

    set(key "${ARG_SHA256} ${ARG_PATTERNS}")
    foreach(patch IN LISTS ARG_PATCHES)
        file(SHA256 "${patch}" patch_hash)
        string(APPEND key " ${patch_hash}")
        set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${patch}")
    endforeach()
    set(done "")
    if(EXISTS "${dir}.stamp")
        file(READ "${dir}.stamp" done)
    endif()
    if(done STREQUAL key)
        return()
    endif()

    jm_archive("${ARG_FILE}" ${ARG_SHA256} "${ARG_URL}" archive)
    file(REMOVE "${dir}.stamp")
    file(REMOVE_RECURSE "${dir}")
    set(only "")
    if(ARG_PATTERNS)
        set(only PATTERNS ${ARG_PATTERNS})
    endif()
    file(ARCHIVE_EXTRACT INPUT "${archive}" DESTINATION "${dir}" ${only})
    # The files have the times of the release, which are older than any object file, so
    # that a build after another patch would not compile them again.
    file(GLOB_RECURSE unpacked "${dir}/*")
    file(TOUCH_NOCREATE ${unpacked})
    foreach(patch IN LISTS ARG_PATCHES)
        jm_apply_patch("${patch}" "${dir}/${ARG_PATCH_DIR}")
    endforeach()
    file(WRITE "${dir}.stamp" "${key}")
endfunction()
