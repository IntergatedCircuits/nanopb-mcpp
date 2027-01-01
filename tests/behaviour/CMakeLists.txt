# SPDX-License-Identifier: Zlib
#
# The behaviour suite pins the documented behaviour of the member types
# and the runtime functions; the must_fail cases are code that must not
# compile, checked by the compiler's message.

add_library(npbm_behaviour_fixtures STATIC)
target_compile_definitions(
  npbm_behaviour_fixtures
  PUBLIC "NANOPB_MCPP_CONFIG_HEADER=<assert_hook.hpp>"
)
target_include_directories(npbm_behaviour_fixtures PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}")
npbm_strict(npbm_behaviour_fixtures)
npbm_no_exceptions(npbm_behaviour_fixtures)
nanopb_mcpp_generate(
  npbm_behaviour_fixtures
  PROTOS "${CMAKE_CURRENT_SOURCE_DIR}/proto/behaviour/v1/behaviour.proto"
  IMPORT_DIRS "${CMAKE_CURRENT_SOURCE_DIR}/proto"
  OUTPUT_DIR "${CMAKE_CURRENT_BINARY_DIR}/gen"
)

add_executable(npbm_behaviour behaviour.cpp)
target_link_libraries(npbm_behaviour PRIVATE npbm_behaviour_fixtures npbm_ut)
npbm_strict(npbm_behaviour)
add_test(NAME behaviour COMMAND npbm_behaviour)

# Each case must fail to compile, with a message that names the reason.
set(
  npbm_must_fail
  "string_literal_over_bound=string literal over the bound"
  "string_literal_with_nul=string_literal_contains_nul"
  "bytes_over_bound=initializer_exceeds_bound"
  "repeated_over_bound=initializer_exceeds_bound"
  "map_over_bound=initializer_exceeds_bound"
  "map_repeated_key=initializer_repeats_key"
  "map_key_over_bound=string literal over the bound"
  "fixed_count_over_bound=too many initializers|excess elements"
  "runtime_value_in_initializer=not a constant expression"
  "designators_out_of_order=designator order|declaration order"
  "ignored_try_assign=nodiscard|ignoring return value"
  "ignored_try_assign_range=nodiscard|ignoring return value"
  "single_pass_range=compatible_range"
  "ignored_try_push_back=nodiscard|ignoring return value"
  "ignored_decode=nodiscard|ignoring return value"
  "narrowing_int_size=may change value|loses integer precision|possible loss of data"
)
if(MSVC AND NOT CMAKE_CXX_COMPILER_ID STREQUAL "Clang")
  # checked at run time here, see NANOPB_MCPP_CONSTEVAL
  list(
    FILTER npbm_must_fail
    EXCLUDE
    REGEX
      "^(string_literal_with_nul|bytes_over_bound|repeated_over_bound|map_over_bound|map_repeated_key|runtime_value_in_initializer)="
  )
endif()
foreach(entry IN LISTS npbm_must_fail)
  string(REPLACE "=" ";" parts "${entry}")
  list(GET parts 0 name)
  list(GET parts 1 pattern)
  set(target npbm_must_fail_${name})
  add_library(${target} OBJECT EXCLUDE_FROM_ALL must_fail.cpp)
  target_link_libraries(${target} PRIVATE npbm_behaviour_fixtures)
  target_compile_definitions(${target} PRIVATE NPBM_CASE_${name})
  npbm_strict(${target})
  add_test(
    NAME behaviour.must_fail.${name}
    COMMAND "${CMAKE_COMMAND}" --build "${CMAKE_BINARY_DIR}" --target ${target}
  )
  set_tests_properties(
    behaviour.must_fail.${name}
    PROPERTIES RUN_SERIAL TRUE PASS_REGULAR_EXPRESSION "${pattern}" WILL_FAIL FALSE
  )
endforeach()
