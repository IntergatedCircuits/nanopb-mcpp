# SPDX-License-Identifier: Zlib
#
# A host program using generated code. Built three ways in CI:
#   - as part of nanopb-mcpp (NANOPB_MCPP_BUILD_EXAMPLES=ON)
#   - standalone with find_package(nanopb_mcpp CONFIG)
#   - standalone with FetchContent (EXAMPLE_USE_FETCHCONTENT=ON)

cmake_minimum_required(VERSION 3.20)
project(nanopb_mcpp_example LANGUAGES C CXX)

if(NOT TARGET nanopb_mcpp::runtime)
  option(EXAMPLE_USE_FETCHCONTENT "Get nanopb-mcpp with FetchContent" OFF)
  if(EXAMPLE_USE_FETCHCONTENT)
    include(FetchContent)
    set(
      EXAMPLE_NANOPB_MCPP_SOURCE
      "${CMAKE_CURRENT_LIST_DIR}/../.."
      CACHE PATH
      "Where FetchContent gets nanopb-mcpp from; a URL or a git repository in real use"
    )
    FetchContent_Declare(nanopb_mcpp SOURCE_DIR "${EXAMPLE_NANOPB_MCPP_SOURCE}")
    FetchContent_MakeAvailable(nanopb_mcpp)
  else()
    find_package(nanopb_mcpp 0.1 CONFIG REQUIRED)
  endif()
endif()

add_executable(sensor_example main.cpp)
target_compile_features(sensor_example PRIVATE cxx_std_20)
nanopb_mcpp_generate(sensor_example PROTOS proto/example/v1/sensor.proto IMPORT_DIRS proto)
