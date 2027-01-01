# SPDX-License-Identifier: Zlib
#
# Interoperation with nanopb C and Google's Python protobuf, descriptor
# equivalence, maximum sizes, and nanopb C's --cpp-descriptors output
# and nanopb-mcpp's output in one translation unit.

if(NOT NANOPB_MCPP_NANOPB_SOURCES_DIR)
  message(STATUS "nanopb_mcpp: interop tests need nanopb sources; skipped")
  return()
endif()
execute_process(
  COMMAND "${NANOPB_MCPP_PYTHON}" -c "import grpc_tools"
  RESULT_VARIABLE rc
  OUTPUT_QUIET
  ERROR_QUIET
)
if(NOT rc EQUAL 0)
  message(STATUS "nanopb_mcpp: interop tests need grpcio-tools; skipped")
  return()
endif()

set(root "${NPBM_GOLDEN}/features")
set(
  files
  fx/scalars/v1/scalars.proto
  fx/text/v1/text.proto
  fx/enums/v1/enums.proto
  fx/maps/v1/maps.proto
  fx/nesting/v1/nesting.proto
  fx/base/v1/base.proto
  fx/user/v1/user.proto
  fx/deprecated/v1/deprecated.proto
  fx/comments/v1/comments.proto
  fx/inline/v1/inline.proto
  fx/order/v1/order.proto
  fx/order/v1/cycle.proto
)
list(TRANSFORM files PREPEND "${root}/" OUTPUT_VARIABLE abs)

# nanopb's own generator for the C output, from the nanopb the generator uses
set(c_out "${CMAKE_CURRENT_BINARY_DIR}/c")
set(plugin "${CMAKE_CURRENT_BINARY_DIR}/protoc-gen-nanopb")
if(NANOPB_MCPP_NANOPB_DIR)
  set(
    import
    "import sys; sys.path.insert(0, '${NANOPB_MCPP_NANOPB_DIR}/generator'); import nanopb_generator as g"
  )
else()
  set(import "from nanopb.generator import nanopb_generator as g")
endif()
if(CMAKE_HOST_WIN32)
  string(APPEND plugin ".bat")
  file(
    CONFIGURE
    OUTPUT "${plugin}"
    CONTENT "@echo off\n\"${NANOPB_MCPP_PYTHON}\" -c \"${import}; g.main_plugin()\" %*\n"
    NEWLINE_STYLE CRLF
  )
else()
  file(
    CONFIGURE
    OUTPUT "${plugin}"
    CONTENT "#!/bin/sh\nexec '${NANOPB_MCPP_PYTHON}' -c \"${import}; g.main_plugin()\"\n"
  )
  file(
    CHMOD "${plugin}"
    PERMISSIONS OWNER_READ OWNER_WRITE OWNER_EXECUTE GROUP_READ WORLD_READ
  )
endif()
set(c_sources "")
foreach(f IN LISTS files)
  string(REGEX REPLACE "\\.proto$" ".pb.c" s "${f}")
  list(APPEND c_sources "${c_out}/${s}")
endforeach()
get_property(protoc GLOBAL PROPERTY NANOPB_MCPP_PROTOC_COMMAND)
add_custom_command(
  OUTPUT ${c_sources}
  COMMAND "${CMAKE_COMMAND}" -E make_directory "${c_out}"
  COMMAND
    ${protoc} "--plugin=protoc-gen-nanopb=${plugin}" "--nanopb_out=${c_out}"
    "--nanopb_opt=-I${root},--cpp-descriptors" "-I${root}" "-I${npbm_nanopb_proto}" ${files}
  WORKING_DIRECTORY "${root}"
  DEPENDS ${abs}
  COMMENT "Generating nanopb C output of the interop fixtures"
  VERBATIM
  COMMAND_EXPAND_LISTS
)

foreach(es IN ITEMS int nanopb)
  set(gen "${CMAKE_CURRENT_BINARY_DIR}/${es}")
  add_custom_command(
    OUTPUT "${gen}/interop_main.cpp" "${gen}/vectors.json"
    COMMAND
      "${CMAKE_COMMAND}" -E env "PYTHONPATH=${PROJECT_SOURCE_DIR}/generator" "${NANOPB_MCPP_PYTHON}"
      "${CMAKE_CURRENT_SOURCE_DIR}/interop.py" generate --root "${root}" --include
      "${npbm_nanopb_proto}" --out "${gen}" --enum-size ${es} --files ${files}
    DEPENDS interop.py ${abs} ${NANOPB_MCPP_GENERATOR_SOURCES}
    COMMENT "Generating the interop test (${es})"
    VERBATIM
    COMMAND_EXPAND_LISTS
  )
  add_executable(npbm_interop_${es} "${gen}/interop_main.cpp" ${c_sources})
  target_include_directories(npbm_interop_${es} PRIVATE "${c_out}" "${CMAKE_CURRENT_SOURCE_DIR}")
  target_link_libraries(npbm_interop_${es} PRIVATE npbm_fixtures_${es})
  add_test(
    NAME interop.${es}
    COMMAND
      "${CMAKE_COMMAND}" -E env "PYTHONPATH=${PROJECT_SOURCE_DIR}/generator" "${NANOPB_MCPP_PYTHON}"
      "${CMAKE_CURRENT_SOURCE_DIR}/interop.py" check --root "${root}" --include
      "${npbm_nanopb_proto}" --files ${files} --binary $<TARGET_FILE:npbm_interop_${es}> --vectors
      "${gen}/vectors.json"
    COMMAND_EXPAND_LISTS
  )
endforeach()
