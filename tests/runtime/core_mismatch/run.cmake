# SPDX-License-Identifier: Zlib
#
# Configure and build the project in this directory, and print the output
# of both, for the test runtime.mismatch.core.
file(REMOVE_RECURSE "${BINARY_DIR}")
execute_process(
  COMMAND
    "${CMAKE_COMMAND}" -S "${SOURCE_DIR}" -B "${BINARY_DIR}" -G "${GENERATOR}"
    "-DCMAKE_C_COMPILER=${C_COMPILER}" "-DCMAKE_CXX_COMPILER=${CXX_COMPILER}"
    "-DNANOPB_MCPP_ROOT=${NANOPB_MCPP_ROOT}" "-DNANOPB_SOURCES=${NANOPB_SOURCES}"
    -DNANOPB_MCPP_NANOPB_TARGET=user_nanopb -DNANOPB_MCPP_INSTALL=OFF
  RESULT_VARIABLE rc
  OUTPUT_VARIABLE out
  ERROR_VARIABLE out
)
message("${out}")
if(NOT rc EQUAL 0)
  message(FATAL_ERROR "configuring failed")
endif()
execute_process(
  COMMAND "${CMAKE_COMMAND}" --build "${BINARY_DIR}" --target user_nanopb
  RESULT_VARIABLE rc
  OUTPUT_VARIABLE out
  ERROR_VARIABLE out
)
message("${out}")
