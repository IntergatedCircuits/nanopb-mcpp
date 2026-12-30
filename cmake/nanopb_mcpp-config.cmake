# SPDX-License-Identifier: Zlib
#
# Package configuration for a source tree or the copy in the Python wheel
# (python -m nanopb_mcpp --cmake-dir): builds the runtime as part of the
# consuming project. An install() of the project installs a different
# configuration file that imports the installed library.

include_guard(GLOBAL)
get_filename_component(_nanopb_mcpp_root "${CMAKE_CURRENT_LIST_DIR}/.." ABSOLUTE)
if(NOT TARGET nanopb_mcpp::runtime)
  add_subdirectory(
    "${_nanopb_mcpp_root}"
    "${CMAKE_BINARY_DIR}/_deps/nanopb_mcpp-build"
    EXCLUDE_FROM_ALL
  )
endif()
include("${CMAKE_CURRENT_LIST_DIR}/NanopbMcppGenerate.cmake")
set(nanopb_mcpp_FOUND TRUE)
