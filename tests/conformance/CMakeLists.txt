# SPDX-License-Identifier: Zlib
#
# Conformance testee: a standalone project, built against a protobuf
# source tree that provides conformance.proto and test_messages_proto3.proto
# and builds conformance_test_runner.
#
#   cmake -S tests/conformance -B build/conformance \
#         -DPROTOBUF_SOURCE_DIR=<protobuf checkout> -Dnanopb_mcpp_DIR=$PWD/cmake
#   cmake --build build/conformance
#   tests/conformance/run.sh <conformance_test_runner> build/conformance/conformance_testee

cmake_minimum_required(VERSION 3.20)
project(nanopb_mcpp_conformance LANGUAGES C CXX)

set(PROTOBUF_SOURCE_DIR "" CACHE PATH "protobuf source tree")
if(NOT EXISTS "${PROTOBUF_SOURCE_DIR}/conformance/conformance.proto")
  message(FATAL_ERROR "set PROTOBUF_SOURCE_DIR to a protobuf checkout")
endif()

find_package(nanopb_mcpp CONFIG REQUIRED)

add_executable(conformance_testee testee.cpp)
target_compile_features(conformance_testee PRIVATE cxx_std_20)
nanopb_mcpp_generate(
  conformance_testee
  PROTOS
    "${PROTOBUF_SOURCE_DIR}/conformance/conformance.proto"
    "${PROTOBUF_SOURCE_DIR}/src/google/protobuf/test_messages_proto3.proto"
  # src first: a file is named relative to the first import directory holding it
  IMPORT_DIRS "${PROTOBUF_SOURCE_DIR}/src" "${PROTOBUF_SOURCE_DIR}"
  OPTIONS_DIRS "${CMAKE_CURRENT_SOURCE_DIR}/options"
  # struct.proto holds recursive types; its fields are ignored (see options)
  GENERATOR_ARGS "-xgoogle/protobuf/struct.proto"
  WELL_KNOWN_TYPES
)
