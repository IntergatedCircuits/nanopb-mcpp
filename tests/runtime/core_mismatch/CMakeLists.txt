# SPDX-License-Identifier: Zlib
#
# A user build of nanopb's core library with PB_NO_ERRMSG, for a runtime
# without it. Building it must fail in the core library.
cmake_minimum_required(VERSION 3.20)
project(npbm_core_mismatch LANGUAGES C CXX)

add_library(
  user_nanopb
  STATIC
  "${NANOPB_SOURCES}/pb_common.c"
  "${NANOPB_SOURCES}/pb_encode.c"
  "${NANOPB_SOURCES}/pb_decode.c"
)
target_include_directories(user_nanopb PUBLIC "${NANOPB_SOURCES}")
target_compile_definitions(user_nanopb PRIVATE PB_NO_ERRMSG)

add_subdirectory("${NANOPB_MCPP_ROOT}" nanopb_mcpp)
