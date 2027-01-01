# SPDX-License-Identifier: Zlib
#
# Host tests of the runtime and the generated code (ctest).

option(NANOPB_MCPP_WERROR "Treat warnings in the tests as errors" ON)
option(NANOPB_MCPP_SANITIZE "Build the tests with AddressSanitizer and UBSan" OFF)
option(NANOPB_MCPP_COVERAGE "Build the runtime and tests with coverage instrumentation" OFF)
option(NANOPB_MCPP_BUILD_FUZZERS "Build the libFuzzer targets (needs Clang)" OFF)
option(NANOPB_MCPP_BUILD_INTEROP_TESTS "Build the tests against nanopb C and Google protobuf" ON)
set(
  NANOPB_MCPP_FUZZING_ENGINE
  "-fsanitize=fuzzer"
  CACHE STRING
  "Compile and link flags of the fuzzing engine (OSS-Fuzz passes $LIB_FUZZING_ENGINE)"
)

# nanopb.proto, for fixtures with inline (nanopb) options
execute_process(
  COMMAND
    "${NANOPB_MCPP_PYTHON}" -c
    "import nanopb,os;print(os.path.join(os.path.dirname(nanopb.__file__),'generator','proto'))"
  OUTPUT_VARIABLE npbm_nanopb_proto
  OUTPUT_STRIP_TRAILING_WHITESPACE
  ERROR_QUIET
)
if(NANOPB_MCPP_NANOPB_DIR)
  set(npbm_nanopb_proto "${NANOPB_MCPP_NANOPB_DIR}/generator/proto")
endif()

set(NPBM_TESTS_DIR "${CMAKE_CURRENT_SOURCE_DIR}")
set(NPBM_GOLDEN "${CMAKE_CURRENT_SOURCE_DIR}/golden")

# Warning flags of the runtime and generated code, without suppressions.
function(npbm_strict target)
  if(MSVC)
    target_compile_options(${target} PRIVATE /W4 /permissive- $<$<BOOL:${NANOPB_MCPP_WERROR}>:/WX>)
  else()
    target_compile_options(
      ${target}
      PRIVATE
        -Wall
        -Wextra
        -Wpedantic
        -Wshadow
        -Wconversion
        # on by default in Clang, but not in Apple's
        $<$<COMPILE_LANG_AND_ID:CXX,Clang,AppleClang>:-Wreorder-init-list>
        $<$<BOOL:${NANOPB_MCPP_WERROR}>:-Werror>
    )
  endif()
endfunction()

# No exceptions, no RTTI.
function(npbm_no_exceptions target)
  if(MSVC)
    target_compile_options(${target} PRIVATE /EHs-c- /GR-)
    target_compile_definitions(${target} PRIVATE _HAS_EXCEPTIONS=0)
  else()
    target_compile_options(${target} PRIVATE -fno-exceptions -fno-rtti)
  endif()
endfunction()

set(npbm_instrument_compile "")
set(npbm_instrument_link "")
if(NANOPB_MCPP_SANITIZE)
  if(MSVC)
    list(APPEND npbm_instrument_compile /fsanitize=address)
  else()
    list(
      APPEND npbm_instrument_compile
      -fsanitize=address,undefined
      -fno-omit-frame-pointer
      -fno-sanitize-recover=all
    )
    list(APPEND npbm_instrument_link -fsanitize=address,undefined)
  endif()
endif()
if(NANOPB_MCPP_COVERAGE)
  list(APPEND npbm_instrument_compile --coverage -O0)
  list(APPEND npbm_instrument_link --coverage)
endif()
if(NANOPB_MCPP_BUILD_FUZZERS)
  # the fuzz targets instrument the runtime, so every test links the sanitizers
  list(APPEND npbm_instrument_compile -fsanitize=address,undefined)
  list(APPEND npbm_instrument_link -fsanitize=address,undefined)
endif()
add_compile_options(${npbm_instrument_compile})
add_link_options(${npbm_instrument_link})
foreach(t IN ITEMS nanopb_mcpp_runtime nanopb_mcpp_nanopb)
  if(TARGET ${t})
    target_compile_options(${t} PRIVATE ${npbm_instrument_compile})
    # every program that links an instrumented library needs the sanitizer
    # runtime, also those outside this directory (the examples)
    target_link_options(${t} INTERFACE ${npbm_instrument_link})
  endif()
endforeach()
npbm_strict(nanopb_mcpp_runtime)
npbm_no_exceptions(nanopb_mcpp_runtime)

# Compile the golden output; this part also builds when cross-compiling.
add_subdirectory(golden)
if(CMAKE_CROSSCOMPILING)
  return()
endif()

include(FetchContent)
# boost-ext/ut v2.3.1, pinned by commit
FetchContent_Declare(
  nanopb_mcpp_ut
  GIT_REPOSITORY https://github.com/boost-ext/ut.git
  GIT_TAG f923e6fe4b7542d75e0c4ee54ad0af6a5382a87c
  SOURCE_SUBDIR header_only_no_cmake
)
FetchContent_MakeAvailable(nanopb_mcpp_ut)
add_library(npbm_ut INTERFACE)
target_include_directories(npbm_ut SYSTEM INTERFACE "${nanopb_mcpp_ut_SOURCE_DIR}/include")
target_compile_features(npbm_ut INTERFACE cxx_std_20)

add_subdirectory(runtime)
add_subdirectory(behaviour)
if(NANOPB_MCPP_BUILD_INTEROP_TESTS)
  add_subdirectory(interop)
endif()
if(NANOPB_MCPP_BUILD_FUZZERS)
  add_subdirectory(fuzz)
endif()
