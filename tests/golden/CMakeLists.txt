# SPDX-License-Identifier: Zlib
#
# Every checked-in golden output compiles with the project's warning flags,
# without exceptions and RTTI, in the C++ standard of the build (20 or 23).

add_custom_target(golden_compile)
file(GLOB npbm_golden_cases LIST_DIRECTORIES true "${CMAKE_CURRENT_SOURCE_DIR}/expected/*")
foreach(case_dir IN LISTS npbm_golden_cases)
  get_filename_component(case "${case_dir}" NAME)
  foreach(es IN ITEMS int nanopb)
    set(dir "${case_dir}/${es}")
    if(NOT IS_DIRECTORY "${dir}")
      continue()
    endif()
    file(GLOB_RECURSE sources CONFIGURE_DEPENDS "${dir}/*.pb.cpp")
    set(target npbm_golden_${case}_${es})
    add_library(${target} OBJECT ${sources})
    target_include_directories(
      ${target}
      PRIVATE "${dir}" "${CMAKE_CURRENT_SOURCE_DIR}/expected/extsize_a/${es}"
    )
    target_link_libraries(${target} PRIVATE nanopb_mcpp::runtime)
    if(case STREQUAL "features")
      # the well-known types the fixture imports
      nanopb_mcpp_well_known_types(wkt)
      target_link_libraries(${target} PRIVATE ${wkt})
    endif()
    npbm_strict(${target})
    npbm_no_exceptions(${target})
    add_dependencies(golden_compile ${target})
  endforeach()
endforeach()
