# SPDX-License-Identifier: Zlib
#
# zephyr_nanopb_mcpp_sources(): the Zephyr counterpart of
# zephyr_nanopb_sources() for nanopb-mcpp.

include_guard(GLOBAL)

# Use the generator of the nanopb module, so that C and C++ code see the same
# nanopb release. A user setting wins.
if(NOT NANOPB_MCPP_NANOPB_DIR AND DEFINED ZEPHYR_NANOPB_MODULE_DIR)
  set(
    NANOPB_MCPP_NANOPB_DIR
    "${ZEPHYR_NANOPB_MODULE_DIR}"
    CACHE PATH
    "nanopb checkout whose generator to use"
    FORCE
  )
endif()
# Kconfig decides the defaults of ENUM_SIZE and ORDER.
set(
  NANOPB_MCPP_ENUM_SIZE
  "${CONFIG_NANOPB_MCPP_ENUM_SIZE}"
  CACHE STRING
  "Default enum_size of generated code"
  FORCE
)
set(
  NANOPB_MCPP_ORDER
  "${CONFIG_NANOPB_MCPP_ORDER}"
  CACHE STRING
  "Default member order of generated code"
  FORCE
)

#[=======================================================================[.rst:
zephyr_nanopb_mcpp_sources
--------------------------

.. code-block:: cmake

  zephyr_nanopb_mcpp_sources(<target> <proto>...
    [IMPORT_DIRS <dir>...]
    [OPTIONS_FILES <file>...]
    [OPTIONS_DIRS <dir>...]
    [ENUM_SIZE nanopb|int]
    [ORDER declared|aligned]
    [OPTIONS <generator parameter>...])

Generate ``<name>.pb.hpp`` and ``<name>.pb.cpp`` for each proto file into the
build directory and add them to ``<target>``, an application (``app``) or a
Zephyr library. Proto files are named relative to the current source
directory, as for ``zephyr_nanopb_sources()``, unless ``IMPORT_DIRS`` gives
other import paths. ``OPTIONS`` passes further generator parameters and
nanopb options (``-s``, ``-f``...). ``ENUM_SIZE`` and ``ORDER`` default to
``CONFIG_NANOPB_MCPP_ENUM_SIZE`` and ``CONFIG_NANOPB_MCPP_ORDER``.
#]=======================================================================]
function(zephyr_nanopb_mcpp_sources target)
  cmake_parse_arguments(
    PARSE_ARGV 1
    arg
    ""
    "ENUM_SIZE;ORDER"
    "IMPORT_DIRS;OPTIONS_FILES;OPTIONS_DIRS;OPTIONS"
  )
  set(protos ${arg_UNPARSED_ARGUMENTS})
  if(NOT protos)
    message(FATAL_ERROR "zephyr_nanopb_mcpp_sources: no proto files given")
  endif()
  set(args PROTOS ${protos})
  if(arg_IMPORT_DIRS)
    list(APPEND args IMPORT_DIRS ${arg_IMPORT_DIRS})
  else()
    list(APPEND args IMPORT_DIRS "${CMAKE_CURRENT_SOURCE_DIR}")
  endif()
  foreach(key IN ITEMS OPTIONS_FILES OPTIONS_DIRS)
    if(arg_${key})
      list(APPEND args ${key} ${arg_${key}})
    endif()
  endforeach()
  foreach(key IN ITEMS ENUM_SIZE ORDER)
    if(arg_${key})
      list(APPEND args ${key} ${arg_${key}})
    endif()
  endforeach()
  if(arg_OPTIONS)
    list(APPEND args GENERATOR_ARGS ${arg_OPTIONS})
  endif()
  nanopb_mcpp_generate(
    ${target}
    ${args}
    OUTPUT_DIR "${CMAKE_CURRENT_BINARY_DIR}/nanopb_mcpp/${target}"
  )
endfunction()
