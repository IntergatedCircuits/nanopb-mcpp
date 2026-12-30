# SPDX-License-Identifier: Zlib
#
# Find nanopb's core library (pb_common.c, pb_encode.c, pb_decode.c) for the
# runtime, in this order:
#
# 1. an existing target named by NANOPB_MCPP_NANOPB_TARGET;
# 2. nanopb's own CMake package, find_package(nanopb CONFIG);
# 3. nanopb sources in NANOPB_MCPP_NANOPB_SOURCE_DIR (or the NANOPB_DIR
#    environment variable);
# 4. nanopb sources fetched with FetchContent at NANOPB_MCPP_NANOPB_GIT_TAG,
#    if NANOPB_MCPP_FETCH_NANOPB is ON.
#
# Sets NANOPB_MCPP_NANOPB_LIBRARY to the target to link and
# NANOPB_MCPP_NANOPB_SOURCES_DIR to the nanopb tree, if known (the
# generator uses its generator/ directory).

include_guard(GLOBAL)

set(
  NANOPB_MCPP_NANOPB_TARGET
  ""
  CACHE STRING
  "Existing CMake target of nanopb's core library to link the runtime to"
)
set(NANOPB_MCPP_NANOPB_SOURCE_DIR "" CACHE PATH "nanopb source tree to build the core library from")
option(NANOPB_MCPP_FETCH_NANOPB "Fetch nanopb with FetchContent when it is not found" ON)
set(
  NANOPB_MCPP_NANOPB_GIT_REPOSITORY
  "https://github.com/nanopb/nanopb.git"
  CACHE STRING
  "nanopb repository to fetch"
)
set(NANOPB_MCPP_NANOPB_GIT_TAG "0.4.9.1" CACHE STRING "nanopb release to fetch")

set(NANOPB_MCPP_NANOPB_SOURCES_DIR "")

function(_nanopb_mcpp_nanopb_from_sources dir)
  if(NOT EXISTS "${dir}/pb_encode.c")
    message(FATAL_ERROR "nanopb_mcpp: ${dir} is not a nanopb source tree (no pb_encode.c)")
  endif()
  if(NOT TARGET nanopb_mcpp_nanopb)
    add_library(
      nanopb_mcpp_nanopb
      STATIC
      "${dir}/pb_common.c"
      "${dir}/pb_encode.c"
      "${dir}/pb_decode.c"
    )
    target_include_directories(
      nanopb_mcpp_nanopb
      PUBLIC
        "$<BUILD_INTERFACE:${dir}>"
        "$<INSTALL_INTERFACE:${CMAKE_INSTALL_INCLUDEDIR}/nanopb_mcpp/nanopb>"
    )
    set_target_properties(
      nanopb_mcpp_nanopb
      PROPERTIES POSITION_INDEPENDENT_CODE ON EXPORT_NAME nanopb C_STANDARD 99
    )
  endif()
  set(NANOPB_MCPP_NANOPB_LIBRARY nanopb_mcpp_nanopb PARENT_SCOPE)
  set(NANOPB_MCPP_NANOPB_SOURCES_DIR "${dir}" PARENT_SCOPE)
  set(NANOPB_MCPP_NANOPB_BUILT ON PARENT_SCOPE)
endfunction()

set(NANOPB_MCPP_NANOPB_BUILT OFF)
if(NANOPB_MCPP_NANOPB_TARGET)
  if(NOT TARGET "${NANOPB_MCPP_NANOPB_TARGET}")
    message(
      FATAL_ERROR
      "nanopb_mcpp: NANOPB_MCPP_NANOPB_TARGET names "
      "'${NANOPB_MCPP_NANOPB_TARGET}', which is not a target"
    )
  endif()
  set(NANOPB_MCPP_NANOPB_LIBRARY "${NANOPB_MCPP_NANOPB_TARGET}")
  message(STATUS "nanopb_mcpp: nanopb from target ${NANOPB_MCPP_NANOPB_TARGET}")
else()
  if(NOT NANOPB_MCPP_NANOPB_SOURCE_DIR)
    find_package(nanopb CONFIG QUIET)
  endif()
  if(TARGET nanopb::protobuf-nanopb-static AND NOT NANOPB_MCPP_NANOPB_SOURCE_DIR)
    set(NANOPB_MCPP_NANOPB_LIBRARY nanopb::protobuf-nanopb-static)
    message(STATUS "nanopb_mcpp: nanopb from find_package(nanopb) at ${nanopb_DIR}")
  elseif(TARGET nanopb::protobuf-nanopb AND NOT NANOPB_MCPP_NANOPB_SOURCE_DIR)
    set(NANOPB_MCPP_NANOPB_LIBRARY nanopb::protobuf-nanopb)
    message(STATUS "nanopb_mcpp: nanopb from find_package(nanopb) at ${nanopb_DIR}")
  else()
    set(_npb_dir "${NANOPB_MCPP_NANOPB_SOURCE_DIR}")
    if(NOT _npb_dir AND DEFINED ENV{NANOPB_DIR})
      set(_npb_dir "$ENV{NANOPB_DIR}")
    endif()
    if(_npb_dir)
      _nanopb_mcpp_nanopb_from_sources("${_npb_dir}")
      message(STATUS "nanopb_mcpp: nanopb sources in ${_npb_dir}")
    elseif(NANOPB_MCPP_FETCH_NANOPB)
      include(FetchContent)
      # SOURCE_SUBDIR names a directory without CMakeLists.txt, so that
      # nanopb's own CMake project is not added; only its sources are used.
      FetchContent_Declare(
        nanopb_mcpp_nanopb_src
        GIT_REPOSITORY "${NANOPB_MCPP_NANOPB_GIT_REPOSITORY}"
        GIT_TAG "${NANOPB_MCPP_NANOPB_GIT_TAG}"
        GIT_SHALLOW ON
        SOURCE_SUBDIR nanopb_mcpp_sources_only
      )
      FetchContent_MakeAvailable(nanopb_mcpp_nanopb_src)
      _nanopb_mcpp_nanopb_from_sources("${nanopb_mcpp_nanopb_src_SOURCE_DIR}")
      message(STATUS "nanopb_mcpp: nanopb ${NANOPB_MCPP_NANOPB_GIT_TAG} fetched")
    else()
      message(
        FATAL_ERROR
        "nanopb_mcpp: nanopb not found. Set NANOPB_MCPP_NANOPB_TARGET to a target, "
        "install nanopb's CMake package, set NANOPB_MCPP_NANOPB_SOURCE_DIR, or enable "
        "NANOPB_MCPP_FETCH_NANOPB"
      )
    endif()
    unset(_npb_dir)
  endif()
endif()

# Set <out_var> to the nanopb configuration number of the definitions given
# after it (NANOPB_MCPP_CFG_BITS in include/nanopb_mcpp/config.hpp), or to ""
# when one of them is a generator expression.
function(_nanopb_mcpp_cfg_bits out_var)
  set(bits 0)
  set(bit 1)
  foreach(
    opt
    IN
    ITEMS FIELD_32BIT NO_ERRMSG BUFFER_ONLY WITHOUT_64BIT CONVERT_DOUBLE_FLOAT
  )
    foreach(def IN LISTS ARGN)
      if(def MATCHES "\\$<")
        set(${out_var} "" PARENT_SCOPE)
        return()
      endif()
      if(def MATCHES "^(-D)?PB_${opt}(=.*)?$")
        math(EXPR bits "${bits} | ${bit}")
        break()
      endif()
    endforeach()
    math(EXPR bit "${bit} << 1")
  endforeach()
  set(${out_var} "${bits}" PARENT_SCOPE)
endfunction()

# Make nanopb's core library <target> fail to compile when its nanopb
# configuration differs from <expected>, the runtime's. An imported target
# cannot be checked; <macros> names the configuration it must be built with.
function(_nanopb_mcpp_check_core_config target expected macros)
  get_target_property(aliased ${target} ALIASED_TARGET)
  if(aliased)
    set(target ${aliased})
  endif()
  get_target_property(imported ${target} IMPORTED)
  get_target_property(type ${target} TYPE)
  if(imported OR NOT type MATCHES "^(STATIC|SHARED|MODULE|OBJECT)_LIBRARY$")
    message(
      STATUS
      "nanopb_mcpp: the nanopb configuration of ${target} cannot be checked; "
      "it must be built with ${macros}"
    )
    return()
  endif()
  set(check "${NANOPB_MCPP_ROOT}/src/nanopb_core_check.c")
  target_sources(${target} PRIVATE "${check}")
  set_source_files_properties(
    "${check}"
    TARGET_DIRECTORY ${target}
    PROPERTIES COMPILE_DEFINITIONS "NANOPB_MCPP_EXPECTED_CFG=${expected}"
  )
endfunction()
