# SPDX-License-Identifier: Zlib
#
# Zephyr integration: the runtime as a Zephyr library and
# zephyr_nanopb_mcpp_sources().

if(CONFIG_NANOPB_MCPP)
  get_filename_component(NANOPB_MCPP_MODULE_DIR "${CMAKE_CURRENT_LIST_DIR}/.." ABSOLUTE)

  # The nanopb configuration macros (PB_NO_ERRMSG...) come from the nanopb
  # module as zephyr_compile_definitions() and so reach this library, the
  # application and every other Zephyr library alike.
  zephyr_library_named(nanopb_mcpp)
  zephyr_library_sources(${NANOPB_MCPP_MODULE_DIR}/src/runtime.cpp)
  zephyr_include_directories(${NANOPB_MCPP_MODULE_DIR}/include)

  # Zephyr links every Zephyr library into the image, so generated code
  # needs no runtime target to link to.
  set(NANOPB_MCPP_RUNTIME_TARGET "")
  set(NANOPB_MCPP_ROOT "${NANOPB_MCPP_MODULE_DIR}")
  include(${NANOPB_MCPP_MODULE_DIR}/cmake/NanopbMcppGenerate.cmake)
  include(${CMAKE_CURRENT_LIST_DIR}/nanopb_mcpp.cmake)
endif()
