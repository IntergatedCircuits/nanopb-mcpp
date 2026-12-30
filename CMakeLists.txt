# SPDX-License-Identifier: Zlib
#
# The nanopb-mcpp runtime library, nanopb_mcpp_generate() and the
# CMake package. Use it with add_subdirectory(), FetchContent or
# find_package(nanopb_mcpp CONFIG).

cmake_minimum_required(VERSION 3.20)
if(POLICY CMP0116)
  cmake_policy(SET CMP0116 NEW) # depfile paths of custom commands
endif()
project(nanopb_mcpp VERSION 0.1.0 LANGUAGES C CXX)

set(NANOPB_MCPP_IS_TOP_LEVEL OFF)
if(CMAKE_SOURCE_DIR STREQUAL PROJECT_SOURCE_DIR)
  set(NANOPB_MCPP_IS_TOP_LEVEL ON)
endif()

option(NANOPB_MCPP_INSTALL "Generate the install rules" ${NANOPB_MCPP_IS_TOP_LEVEL})
option(NANOPB_MCPP_BUILD_TESTS "Build the tests" OFF)
option(NANOPB_MCPP_BUILD_EXAMPLES "Build the examples" OFF)

# nanopb configuration: set here once, it reaches every target that
# links the runtime and nanopb's core library if this project builds it.
option(NANOPB_MCPP_FIELD_32BIT "Define PB_FIELD_32BIT" OFF)
option(NANOPB_MCPP_NO_ERRMSG "Define PB_NO_ERRMSG" OFF)
option(NANOPB_MCPP_BUFFER_ONLY "Define PB_BUFFER_ONLY" OFF)
option(NANOPB_MCPP_WITHOUT_64BIT "Define PB_WITHOUT_64BIT" OFF)
option(NANOPB_MCPP_CONVERT_DOUBLE_FLOAT "Define PB_CONVERT_DOUBLE_FLOAT" OFF)
set(
  NANOPB_MCPP_DEFINITIONS
  ""
  CACHE STRING
  "Further nanopb configuration macros, as NAME or NAME=VALUE"
)

set(NANOPB_MCPP_ROOT "${PROJECT_SOURCE_DIR}")
include(GNUInstallDirs)
include("${PROJECT_SOURCE_DIR}/cmake/NanopbMcppNanopb.cmake")

set(_npbm_defs ${NANOPB_MCPP_DEFINITIONS})
foreach(
  opt
  IN
  ITEMS FIELD_32BIT NO_ERRMSG BUFFER_ONLY WITHOUT_64BIT CONVERT_DOUBLE_FLOAT
)
  if(NANOPB_MCPP_${opt})
    list(APPEND _npbm_defs "PB_${opt}")
  endif()
endforeach()
if(NANOPB_MCPP_NANOPB_BUILT AND _npbm_defs)
  target_compile_definitions(nanopb_mcpp_nanopb PUBLIC ${_npbm_defs})
endif()

add_library(nanopb_mcpp_runtime src/runtime.cpp)
add_library(nanopb_mcpp::runtime ALIAS nanopb_mcpp_runtime)
target_include_directories(
  nanopb_mcpp_runtime
  PUBLIC
    "$<BUILD_INTERFACE:${PROJECT_SOURCE_DIR}/include>"
    "$<INSTALL_INTERFACE:${CMAKE_INSTALL_INCLUDEDIR}>"
)
target_compile_features(nanopb_mcpp_runtime PUBLIC cxx_std_20)
target_link_libraries(nanopb_mcpp_runtime PUBLIC ${NANOPB_MCPP_NANOPB_LIBRARY})
if(_npbm_defs)
  target_compile_definitions(nanopb_mcpp_runtime PUBLIC ${_npbm_defs})
endif()

# The runtime's nanopb configuration as a number. Every source that
# includes the runtime's headers, and nanopb's core library if it is a target
# of this build, checks its own configuration against it at compile time.
get_target_property(_npbm_core_defs ${NANOPB_MCPP_NANOPB_LIBRARY} INTERFACE_COMPILE_DEFINITIONS)
if(NOT _npbm_core_defs)
  set(_npbm_core_defs "")
endif()
get_directory_property(_npbm_dir_defs COMPILE_DEFINITIONS)
string(REGEX MATCHALL "-DPB_[A-Za-z0-9_]+" _npbm_flag_defs "${CMAKE_CXX_FLAGS}")
_nanopb_mcpp_cfg_bits(
  _npbm_cfg
  ${_npbm_defs}
  ${_npbm_core_defs}
  ${_npbm_dir_defs}
  ${_npbm_flag_defs}
)
if(_npbm_cfg STREQUAL "")
  message(
    STATUS
    "nanopb_mcpp: the nanopb configuration uses generator expressions; "
    "a mismatch is found at link time only"
  )
else()
  target_compile_definitions(nanopb_mcpp_runtime PUBLIC NANOPB_MCPP_EXPECTED_CFG=${_npbm_cfg})
  set(_npbm_macros "")
  set(_npbm_bit 1)
  foreach(
    opt
    IN
    ITEMS FIELD_32BIT NO_ERRMSG BUFFER_ONLY WITHOUT_64BIT CONVERT_DOUBLE_FLOAT
  )
    math(EXPR _npbm_set "${_npbm_cfg} & ${_npbm_bit}")
    if(_npbm_set)
      list(APPEND _npbm_macros "PB_${opt}")
    endif()
    math(EXPR _npbm_bit "${_npbm_bit} << 1")
  endforeach()
  if(NOT _npbm_macros)
    set(
      _npbm_macros
      "none of PB_FIELD_32BIT, PB_NO_ERRMSG, PB_BUFFER_ONLY, PB_WITHOUT_64BIT and PB_CONVERT_DOUBLE_FLOAT"
    )
  endif()
  string(REPLACE ";" ", " _npbm_macros "${_npbm_macros}")
  _nanopb_mcpp_check_core_config(${NANOPB_MCPP_NANOPB_LIBRARY} ${_npbm_cfg} "${_npbm_macros}")
endif()
set_target_properties(
  nanopb_mcpp_runtime
  PROPERTIES EXPORT_NAME runtime OUTPUT_NAME nanopb_mcpp POSITION_INDEPENDENT_CODE ON
)

include("${PROJECT_SOURCE_DIR}/cmake/NanopbMcppGenerate.cmake")

if(NANOPB_MCPP_INSTALL)
  include(CMakePackageConfigHelpers)
  set(NANOPB_MCPP_INSTALL_CMAKEDIR "${CMAKE_INSTALL_LIBDIR}/cmake/nanopb_mcpp")
  set(NANOPB_MCPP_INSTALL_DATADIR "${CMAKE_INSTALL_DATADIR}/nanopb_mcpp")
  set(_targets nanopb_mcpp_runtime)
  if(NANOPB_MCPP_NANOPB_BUILT)
    list(APPEND _targets nanopb_mcpp_nanopb)
    install(
      FILES
        "${NANOPB_MCPP_NANOPB_SOURCES_DIR}/pb.h"
        "${NANOPB_MCPP_NANOPB_SOURCES_DIR}/pb_common.h"
        "${NANOPB_MCPP_NANOPB_SOURCES_DIR}/pb_encode.h"
        "${NANOPB_MCPP_NANOPB_SOURCES_DIR}/pb_decode.h"
      DESTINATION "${CMAKE_INSTALL_INCLUDEDIR}/nanopb_mcpp/nanopb"
    )
  endif()
  install(
    TARGETS ${_targets}
    EXPORT nanopb_mcpp-targets
    ARCHIVE DESTINATION "${CMAKE_INSTALL_LIBDIR}"
    LIBRARY DESTINATION "${CMAKE_INSTALL_LIBDIR}"
    RUNTIME DESTINATION "${CMAKE_INSTALL_BINDIR}"
  )
  install(DIRECTORY include/nanopb_mcpp DESTINATION "${CMAKE_INSTALL_INCLUDEDIR}")
  install(
    EXPORT nanopb_mcpp-targets
    NAMESPACE nanopb_mcpp::
    DESTINATION "${NANOPB_MCPP_INSTALL_CMAKEDIR}"
  )
  configure_package_config_file(
    cmake/nanopb_mcpp-config-install.cmake.in
    "${PROJECT_BINARY_DIR}/nanopb_mcpp-config.cmake"
    INSTALL_DESTINATION "${NANOPB_MCPP_INSTALL_CMAKEDIR}"
    PATH_VARS NANOPB_MCPP_INSTALL_DATADIR
  )
  write_basic_package_version_file(
    "${PROJECT_BINARY_DIR}/nanopb_mcpp-config-version.cmake"
    COMPATIBILITY SameMinorVersion
  )
  install(
    FILES
      "${PROJECT_BINARY_DIR}/nanopb_mcpp-config.cmake"
      "${PROJECT_BINARY_DIR}/nanopb_mcpp-config-version.cmake"
      cmake/NanopbMcppGenerate.cmake
      cmake/NanopbMcppConcat.cmake
    DESTINATION "${NANOPB_MCPP_INSTALL_CMAKEDIR}"
  )
  # The generator, so that the installed package generates code that matches
  # its runtime without a separate pip install.
  install(
    DIRECTORY generator/nanopb_mcpp
    DESTINATION "${NANOPB_MCPP_INSTALL_DATADIR}/generator"
    PATTERN "__pycache__" EXCLUDE
  )
  install(DIRECTORY proto/ DESTINATION "${NANOPB_MCPP_INSTALL_DATADIR}/proto")
endif()

if(NANOPB_MCPP_BUILD_TESTS)
  enable_testing()
  add_subdirectory(tests)
endif()
if(NANOPB_MCPP_BUILD_EXAMPLES)
  add_subdirectory(examples/cmake)
endif()
