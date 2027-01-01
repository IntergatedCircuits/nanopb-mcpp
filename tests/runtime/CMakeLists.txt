# SPDX-License-Identifier: Zlib
#
# Runtime unit tests, encode/decode tests on generated fixtures,
# nanopb configuration variants and builds that must fail.

set(fx_root "${NPBM_GOLDEN}/features")
set(
  fx_protos
  fx/scalars/v1/scalars.proto
  fx/text/v1/text.proto
  fx/enums/v1/enums.proto
  fx/maps/v1/maps.proto
  fx/nesting/v1/nesting.proto
  fx/keywords/v1/keywords.proto
  fx/deprecated/v1/deprecated.proto
  fx/comments/v1/comments.proto
  fx/base/v1/base.proto
  fx/user/v1/user.proto
  fx/inline/v1/inline.proto
  fx/order/v1/order.proto
  fx/order/v1/cycle.proto
  nopackage.proto
)
# files without 64-bit integer fields, for PB_WITHOUT_64BIT
set(
  fx_protos_32
  fx/text/v1/text.proto
  fx/enums/v1/enums.proto
  fx/nesting/v1/nesting.proto
  fx/keywords/v1/keywords.proto
  fx/deprecated/v1/deprecated.proto
  fx/base/v1/base.proto
  fx/user/v1/user.proto
  fx/inline/v1/inline.proto
  fx/order/v1/order.proto
  fx/order/v1/cycle.proto
  nopackage.proto
)
list(TRANSFORM fx_protos PREPEND "${fx_root}/" OUTPUT_VARIABLE fx_abs)

function(npbm_fixtures target enum_size)
  add_library(${target} STATIC)
  npbm_strict(${target})
  npbm_no_exceptions(${target})
  nanopb_mcpp_generate(
    ${target}
    PROTOS
      ${fx_abs}
      "${NPBM_GOLDEN}/intsize/fx/intsize/v1/intsize.proto"
      "${fx_root}/fx/wkt/v1/wkt.proto"
    IMPORT_DIRS "${fx_root}" "${NPBM_GOLDEN}/intsize" "${npbm_nanopb_proto}"
    ENUM_SIZE ${enum_size}
    OUTPUT_DIR "${CMAKE_CURRENT_BINARY_DIR}/gen_${enum_size}"
    WELL_KNOWN_TYPES
  )
endfunction()
npbm_fixtures(npbm_fixtures_int int)
npbm_fixtures(npbm_fixtures_nanopb nanopb)

add_executable(npbm_test_storage test_storage.cpp)
target_link_libraries(npbm_test_storage PRIVATE nanopb_mcpp::runtime npbm_ut)
npbm_strict(npbm_test_storage)
add_test(NAME runtime.storage COMMAND npbm_test_storage)

foreach(es IN ITEMS int nanopb)
  add_executable(npbm_test_codec_${es} test_codec.cpp)
  target_link_libraries(npbm_test_codec_${es} PRIVATE npbm_fixtures_${es} npbm_ut)
  target_compile_definitions(
    npbm_test_codec_${es}
    PRIVATE NPBM_WITH_WKT NPBM_WITH_INTSIZE $<$<STREQUAL:${es},nanopb>:NPBM_ENUM_NANOPB>
  )
  npbm_strict(npbm_test_codec_${es})
  add_test(NAME runtime.codec.${es} COMMAND npbm_test_codec_${es})
endforeach()

# --- The tests with each nanopb configuration that changes code paths ---
if(NANOPB_MCPP_NANOPB_SOURCES_DIR)
  set(np "${NANOPB_MCPP_NANOPB_SOURCES_DIR}")
  set(gen "${CMAKE_CURRENT_BINARY_DIR}/gen_int")
  foreach(variant IN ITEMS FIELD_32BIT NO_ERRMSG BUFFER_ONLY WITHOUT_64BIT)
    string(TOLOWER "${variant}" v)
    set(protos ${fx_protos})
    set(defs "PB_${variant}")
    if(variant STREQUAL "WITHOUT_64BIT")
      set(protos ${fx_protos_32})
      list(APPEND defs NPBM_ONLY_32BIT)
    endif()
    set(sources "")
    foreach(p IN LISTS protos)
      string(REGEX REPLACE "\\.proto$" ".pb.cpp" s "${p}")
      list(APPEND sources "${gen}/${s}")
    endforeach()
    add_executable(
      npbm_test_codec_${v}
      test_codec.cpp
      ${sources}
      "${PROJECT_SOURCE_DIR}/src/runtime.cpp"
      "${np}/pb_common.c"
      "${np}/pb_encode.c"
      "${np}/pb_decode.c"
    )
    target_include_directories(
      npbm_test_codec_${v}
      PRIVATE "${gen}" "${PROJECT_SOURCE_DIR}/include" "${np}"
    )
    target_compile_definitions(npbm_test_codec_${v} PRIVATE ${defs})
    target_link_libraries(npbm_test_codec_${v} PRIVATE npbm_ut)
    target_compile_features(npbm_test_codec_${v} PRIVATE cxx_std_20)
    add_dependencies(npbm_test_codec_${v} npbm_fixtures_int)
    npbm_strict(npbm_test_codec_${v})
    add_test(NAME runtime.codec.${v} COMMAND npbm_test_codec_${v})
  endforeach()
endif()

# --- A mismatched configuration or runtime version must not build ------
# A user translation unit built with another configuration than the runtime
# refers to descriptor and runtime symbols that do not exist.
add_executable(npbm_mismatch_config EXCLUDE_FROM_ALL mismatch_config.cpp)
target_link_libraries(npbm_mismatch_config PRIVATE npbm_fixtures_int)
target_compile_definitions(npbm_mismatch_config PRIVATE PB_FIELD_32BIT)
add_test(
  NAME runtime.mismatch.config
  COMMAND "${CMAKE_COMMAND}" --build "${CMAKE_BINARY_DIR}" --target npbm_mismatch_config
)
set_tests_properties(
  runtime.mismatch.config
  PROPERTIES
    RUN_SERIAL TRUE
    PASS_REGULAR_EXPRESSION "this source has another nanopb configuration"
    FAIL_REGULAR_EXPRESSION "Linking CXX executable.*\n.*Build files have been"
)

# nanopb's core library built by the user with another configuration than
# the runtime: the core library fails to compile.
if(NANOPB_MCPP_NANOPB_SOURCES_DIR)
  add_test(
    NAME runtime.mismatch.core
    COMMAND
      "${CMAKE_COMMAND}" -DSOURCE_DIR=${CMAKE_CURRENT_SOURCE_DIR}/core_mismatch
      -DBINARY_DIR=${CMAKE_CURRENT_BINARY_DIR}/core_mismatch -DGENERATOR=${CMAKE_GENERATOR}
      -DC_COMPILER=${CMAKE_C_COMPILER} -DCXX_COMPILER=${CMAKE_CXX_COMPILER}
      -DNANOPB_MCPP_ROOT=${PROJECT_SOURCE_DIR} -DNANOPB_SOURCES=${NANOPB_MCPP_NANOPB_SOURCES_DIR} -P
      "${CMAKE_CURRENT_SOURCE_DIR}/core_mismatch/run.cmake"
  )
  set_tests_properties(
    runtime.mismatch.core
    PROPERTIES
      RUN_SERIAL TRUE
      PASS_REGULAR_EXPRESSION "core library has another nanopb configuration"
  )
endif()

# Generated code of another version fails with both versions named.
add_library(npbm_mismatch_version OBJECT EXCLUDE_FROM_ALL mismatch_version.cpp)
target_link_libraries(npbm_mismatch_version PRIVATE nanopb_mcpp::runtime)
add_test(
  NAME runtime.mismatch.version
  COMMAND "${CMAKE_COMMAND}" --build "${CMAKE_BINARY_DIR}" --target npbm_mismatch_version
)
string(REPLACE "." "\\." _npbm_version_re "${nanopb_mcpp_VERSION}")
set_tests_properties(
  runtime.mismatch.version
  PROPERTIES
    RUN_SERIAL TRUE
    PASS_REGULAR_EXPRESSION
      "GeneratedCodeVersion<0, ?99>.*runtime ${_npbm_version_re}|runtime ${_npbm_version_re}.*GeneratedCodeVersion<0, ?99>"
)

# A field larger than 65535 octets or items without PB_FIELD_32BIT fails and
# names the option, rather than nanopb reading its size truncated.
if(NOT NANOPB_MCPP_FIELD_32BIT)
  add_library(npbm_field32_required OBJECT EXCLUDE_FROM_ALL field32_required.cpp)
  target_link_libraries(npbm_field32_required PRIVATE nanopb_mcpp::runtime)
  add_test(
    NAME runtime.field32.required
    COMMAND "${CMAKE_COMMAND}" --build "${CMAKE_BINARY_DIR}" --target npbm_field32_required
  )
  set_tests_properties(
    runtime.field32.required
    PROPERTIES RUN_SERIAL TRUE PASS_REGULAR_EXPRESSION "field_size_or_count_needs_PB_FIELD_32BIT"
  )
endif()
