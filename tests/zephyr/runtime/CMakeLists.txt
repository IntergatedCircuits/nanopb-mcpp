# SPDX-License-Identifier: Zlib

cmake_minimum_required(VERSION 3.20.0)
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(nanopb_mcpp_ztest)

set(protos src/proto/ztest/common/v1/common.proto src/proto/ztest/v1/messages.proto)
if(NOT CONFIG_NANOPB_WITHOUT_64BIT)
  list(APPEND protos src/proto/ztest/wide/v1/wide.proto)
  target_compile_definitions(app PRIVATE ZTEST_HAVE_WIDE=1)
endif()
zephyr_nanopb_mcpp_sources(app ${protos} IMPORT_DIRS src/proto)

# One schema for nanopb C and nanopb-mcpp.
list(APPEND CMAKE_MODULE_PATH ${ZEPHYR_BASE}/modules/nanopb)
include(nanopb)
zephyr_nanopb_sources(app src/c/interop.proto)
zephyr_nanopb_mcpp_sources(app src/c/interop.proto IMPORT_DIRS src/c)

target_sources(app PRIVATE src/runtime.cpp src/enum_size.cpp src/interop.cpp src/interop_c.c)
