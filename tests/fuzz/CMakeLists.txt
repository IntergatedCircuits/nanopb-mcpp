# SPDX-License-Identifier: Zlib
#
# libFuzzer targets: fuzz_<name> decodes arbitrary input into one fixture
# message. The seeds in seeds/<target>.txtpb are encoded into the build tree;
# no binary corpus is kept in the repository. Run, for example:
#   build/tests/fuzz/fuzz_text -max_total_time=60 \
#       build/tests/fuzz/corpus/fuzz_text build/tests/fuzz/seeds/fuzz_text

if(NOT CMAKE_CXX_COMPILER_ID MATCHES "Clang")
  message(FATAL_ERROR "nanopb_mcpp: the fuzz targets need Clang")
endif()

set(root "${NPBM_GOLDEN}/features")
add_library(npbm_fuzz_fixtures STATIC)
target_compile_options(npbm_fuzz_fixtures PRIVATE -fsanitize=address,undefined,fuzzer-no-link)
nanopb_mcpp_generate(
  npbm_fuzz_fixtures
  PROTOS
    "${root}/fx/scalars/v1/scalars.proto"
    "${root}/fx/text/v1/text.proto"
    "${root}/fx/enums/v1/enums.proto"
    "${root}/fx/maps/v1/maps.proto"
    "${root}/fx/nesting/v1/nesting.proto"
    "${root}/fx/base/v1/base.proto"
    "${root}/fx/user/v1/user.proto"
  IMPORT_DIRS "${root}"
  OUTPUT_DIR "${CMAKE_CURRENT_BINARY_DIR}/gen"
)
foreach(t IN ITEMS nanopb_mcpp_runtime nanopb_mcpp_nanopb)
  if(TARGET ${t})
    target_compile_options(${t} PRIVATE -fsanitize=address,undefined,fuzzer-no-link)
  endif()
endforeach()

get_property(protoc GLOBAL PROPERTY NANOPB_MCPP_PROTOC_COMMAND)
string(REPLACE ";" "|" protoc "${protoc}")

function(npbm_fuzz name header type)
  add_executable(${name} fuzz_decode.cpp)
  target_compile_definitions(${name} PRIVATE "FUZZ_HEADER=\"${header}\"" "FUZZ_TYPE=${type}")
  target_link_libraries(${name} PRIVATE npbm_fuzz_fixtures)
  separate_arguments(engine UNIX_COMMAND "${NANOPB_MCPP_FUZZING_ENGINE}")
  target_compile_options(${name} PRIVATE -fsanitize=address,undefined ${engine})
  target_link_options(${name} PRIVATE -fsanitize=address,undefined ${engine})
  string(REPLACE ".pb.hpp" ".proto" proto "${header}")
  string(REGEX REPLACE "^::" "" message "${type}")
  string(REPLACE "::" "." message "${message}")
  set(text "${CMAKE_CURRENT_SOURCE_DIR}/seeds/${name}.txtpb")
  set(seeds "${CMAKE_CURRENT_BINARY_DIR}/seeds/${name}")
  set(corpus "${CMAKE_CURRENT_BINARY_DIR}/corpus/${name}")
  file(MAKE_DIRECTORY "${seeds}" "${corpus}")
  add_custom_command(
    OUTPUT "${seeds}/vector"
    COMMAND
      "${CMAKE_COMMAND}" "-DPROTOC=${protoc}" "-DROOT=${root}" "-DPROTO=${root}/${proto}"
      "-DTYPE=${message}" "-DIN=${text}" "-DOUT=${seeds}/vector" -P
      "${CMAKE_CURRENT_SOURCE_DIR}/encode_seed.cmake"
    DEPENDS "${text}" "${root}/${proto}" "${CMAKE_CURRENT_SOURCE_DIR}/encode_seed.cmake"
    VERBATIM
  )
  add_custom_target(${name}_seeds ALL DEPENDS "${seeds}/vector")
  # a short run as a test; libFuzzer writes new inputs to the first directory
  add_test(
    NAME fuzz.${name}
    COMMAND ${name} -runs=2000 -max_len=4096 "${corpus}" "${seeds}"
  )
endfunction()

npbm_fuzz(fuzz_scalars fx/scalars/v1/scalars.pb.hpp ::fx::scalars::v1::Holder)
npbm_fuzz(fuzz_oneof fx/scalars/v1/scalars.pb.hpp ::fx::scalars::v1::OneofScalars)
npbm_fuzz(fuzz_large fx/scalars/v1/scalars.pb.hpp ::fx::scalars::v1::Large)
npbm_fuzz(fuzz_text fx/text/v1/text.pb.hpp ::fx::text::v1::Text)
npbm_fuzz(fuzz_enums fx/enums/v1/enums.pb.hpp ::fx::enums::v1::Holder)
npbm_fuzz(fuzz_maps fx/maps/v1/maps.pb.hpp ::fx::maps::v1::Maps)
npbm_fuzz(fuzz_nesting fx/nesting/v1/nesting.pb.hpp ::fx::nesting::v1::Outer)
npbm_fuzz(fuzz_shape fx/user/v1/user.pb.hpp ::fx::user::v1::Shape)
