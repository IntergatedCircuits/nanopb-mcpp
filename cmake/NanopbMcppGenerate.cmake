# SPDX-License-Identifier: Zlib
#
# nanopb_mcpp_generate(): generate C++ sources from .proto files at build
# time and add them to a target. Finds protoc and the Python interpreter the
# generator runs with.
#
# Cache variables, all optional:
#
#   NANOPB_MCPP_PROTOC          protoc executable; empty: search for it
#   NANOPB_MCPP_PYTHON          Python interpreter for the generator
#   NANOPB_MCPP_PLUGIN          protoc-gen-nanopb_mcpp to use instead of
#                                   the generator next to this file
#   NANOPB_MCPP_NANOPB_DIR      nanopb checkout whose generator to use
#                                   (default: the nanopb Python package)
#   NANOPB_MCPP_ENUM_SIZE       default ENUM_SIZE (nanopb or int)
#   NANOPB_MCPP_ORDER           default ORDER (declared or aligned)
#   NANOPB_MCPP_RUNTIME_TARGET  target that generated code links to

include_guard(GLOBAL)

# The locations below are global properties, not variables, because this
# file may be included in a subdirectory scope (add_subdirectory()) and its
# functions called from another scope.
get_filename_component(_npbm_root "${CMAKE_CURRENT_LIST_DIR}/.." ABSOLUTE)
if(NOT DEFINED NANOPB_MCPP_ROOT)
  set(NANOPB_MCPP_ROOT "${_npbm_root}")
endif()
set_property(GLOBAL PROPERTY NANOPB_MCPP_ROOT "${NANOPB_MCPP_ROOT}")
set_property(GLOBAL PROPERTY NANOPB_MCPP_CMAKE_DIR "${CMAKE_CURRENT_LIST_DIR}")

set(NANOPB_MCPP_PROTOC "" CACHE STRING "protoc executable for nanopb_mcpp_generate()")
set(NANOPB_MCPP_PLUGIN "" CACHE FILEPATH "protoc-gen-nanopb_mcpp to use")
set(NANOPB_MCPP_NANOPB_DIR "" CACHE PATH "nanopb checkout whose generator to use")
set(NANOPB_MCPP_ENUM_SIZE "nanopb" CACHE STRING "Default enum_size of generated code")
set_property(CACHE NANOPB_MCPP_ENUM_SIZE PROPERTY STRINGS nanopb int)
set(NANOPB_MCPP_ORDER "declared" CACHE STRING "Default member order of generated code")
set_property(CACHE NANOPB_MCPP_ORDER PROPERTY STRINGS declared aligned)
if(NOT DEFINED NANOPB_MCPP_RUNTIME_TARGET)
  set(NANOPB_MCPP_RUNTIME_TARGET nanopb_mcpp::runtime)
endif()
set_property(GLOBAL PROPERTY NANOPB_MCPP_RUNTIME_TARGET "${NANOPB_MCPP_RUNTIME_TARGET}")

# --- the generator's Python package -------------------------------------------

# Source tree: <root>/generator/nanopb_mcpp; wheel: <site-packages>/
# nanopb_mcpp/_data is the root; install: <prefix>/share/nanopb_mcpp.
if(EXISTS "${NANOPB_MCPP_ROOT}/generator/nanopb_mcpp/plugin.py")
  set(_npbm_gen "${NANOPB_MCPP_ROOT}/generator")
elseif(EXISTS "${NANOPB_MCPP_ROOT}/../plugin.py")
  get_filename_component(_npbm_gen "${NANOPB_MCPP_ROOT}/../.." ABSOLUTE)
else()
  set(_npbm_gen "")
endif()
set(_npbm_gen_sources "")
if(_npbm_gen)
  file(GLOB _npbm_gen_sources "${_npbm_gen}/nanopb_mcpp/*.py")
endif()
set_property(GLOBAL PROPERTY NANOPB_MCPP_GENERATOR_PATH "${_npbm_gen}")
set_property(GLOBAL PROPERTY NANOPB_MCPP_GENERATOR_SOURCES "${_npbm_gen_sources}")

# --- Python -------------------------------------------------------------------

function(_nanopb_mcpp_find_python)
  if(NANOPB_MCPP_PYTHON)
    return()
  endif()
  if(DEFINED Python3_EXECUTABLE AND EXISTS "${Python3_EXECUTABLE}")
    set(py "${Python3_EXECUTABLE}")
  elseif(DEFINED PYTHON_EXECUTABLE AND EXISTS "${PYTHON_EXECUTABLE}")
    set(py "${PYTHON_EXECUTABLE}") # Zephyr
  else()
    find_package(Python3 3.11 COMPONENTS Interpreter QUIET)
    if(NOT Python3_Interpreter_FOUND)
      message(FATAL_ERROR "nanopb_mcpp: no Python 3.11 or newer found; set NANOPB_MCPP_PYTHON")
    endif()
    set(py "${Python3_EXECUTABLE}")
  endif()
  set(NANOPB_MCPP_PYTHON "${py}" CACHE FILEPATH "Python interpreter for the generator")
endfunction()

function(_nanopb_mcpp_check_python_module module package)
  execute_process(
    COMMAND
      "${NANOPB_MCPP_PYTHON}" -c
      "import importlib.util,sys; sys.exit(importlib.util.find_spec('${module}') is None)"
    RESULT_VARIABLE rc
    OUTPUT_QUIET
    ERROR_QUIET
  )
  if(NOT rc EQUAL 0)
    message(
      FATAL_ERROR
      "nanopb_mcpp: the Python package '${package}' is missing for ${NANOPB_MCPP_PYTHON}. "
      "Install it with: ${NANOPB_MCPP_PYTHON} -m pip install ${package}"
    )
  endif()
endfunction()

# --- protoc -------------------------------------------------------------------

function(_nanopb_mcpp_find_protoc)
  if(DEFINED NANOPB_MCPP_PROTOC_COMMAND)
    return()
  endif()
  if(NANOPB_MCPP_PROTOC)
    set(cmd "${NANOPB_MCPP_PROTOC}")
  else()
    find_program(NANOPB_MCPP_PROTOC_PROGRAM protoc)
    if(NANOPB_MCPP_PROTOC_PROGRAM)
      set(cmd "${NANOPB_MCPP_PROTOC_PROGRAM}")
    elseif(TARGET protobuf::protoc)
      set(cmd "$<TARGET_FILE:protobuf::protoc>")
    else()
      execute_process(
        COMMAND "${NANOPB_MCPP_PYTHON}" -c "import grpc_tools.protoc"
        RESULT_VARIABLE rc
        OUTPUT_QUIET
        ERROR_QUIET
      )
      if(NOT rc EQUAL 0)
        message(
          FATAL_ERROR
          "nanopb_mcpp: protoc not found. Install protoc, provide the target "
          "protobuf::protoc, or install the Python package 'grpcio-tools' for "
          "${NANOPB_MCPP_PYTHON} (pip install 'nanopb-mcpp[protoc]')"
        )
      endif()
      set(cmd "${NANOPB_MCPP_PYTHON}" -m grpc_tools.protoc)
    endif()
  endif()
  set(NANOPB_MCPP_PROTOC_COMMAND "${cmd}" PARENT_SCOPE)
  message(STATUS "nanopb_mcpp: protoc: ${cmd}")
endfunction()

# --- the plugin wrapper ---------------------------------------------------------

function(_nanopb_mcpp_plugin out_var)
  get_property(NANOPB_MCPP_GENERATOR_PATH GLOBAL PROPERTY NANOPB_MCPP_GENERATOR_PATH)
  if(NANOPB_MCPP_PLUGIN)
    set(${out_var} "${NANOPB_MCPP_PLUGIN}" PARENT_SCOPE)
    return()
  endif()
  set(dir "${CMAKE_BINARY_DIR}/nanopb_mcpp")
  if(NOT NANOPB_MCPP_GENERATOR_PATH)
    # an installed CMake package without the generator: use the pip entry point
    find_program(NANOPB_MCPP_PLUGIN_PROGRAM protoc-gen-nanopb_mcpp)
    if(NOT NANOPB_MCPP_PLUGIN_PROGRAM)
      message(
        FATAL_ERROR
        "nanopb_mcpp: protoc-gen-nanopb_mcpp not found; "
        "pip install nanopb-mcpp, or set NANOPB_MCPP_PLUGIN"
      )
    endif()
    set(${out_var} "${NANOPB_MCPP_PLUGIN_PROGRAM}" PARENT_SCOPE)
    return()
  endif()
  set(env_nanopb "")
  if(NANOPB_MCPP_NANOPB_DIR)
    set(env_nanopb "${NANOPB_MCPP_NANOPB_DIR}")
  endif()
  if(CMAKE_HOST_WIN32)
    set(file "${dir}/protoc-gen-nanopb_mcpp.bat")
    file(TO_NATIVE_PATH "${NANOPB_MCPP_GENERATOR_PATH}" gen)
    file(TO_NATIVE_PATH "${NANOPB_MCPP_PYTHON}" py)
    set(content "@echo off\r\nset \"PYTHONPATH=${gen};%PYTHONPATH%\"\r\n")
    if(env_nanopb)
      string(APPEND content "set \"NANOPB_DIR=${env_nanopb}\"\r\n")
    endif()
    string(APPEND content "\"${py}\" -m nanopb_mcpp.plugin %*\r\n")
    file(CONFIGURE OUTPUT "${file}" CONTENT "${content}" @ONLY NEWLINE_STYLE CRLF)
  else()
    set(file "${dir}/protoc-gen-nanopb_mcpp")
    set(
      content
      "#!/bin/sh\nPYTHONPATH='${NANOPB_MCPP_GENERATOR_PATH}'\${PYTHONPATH:+:\$PYTHONPATH}\nexport PYTHONPATH\n"
    )
    if(env_nanopb)
      string(APPEND content "NANOPB_DIR='${env_nanopb}'\nexport NANOPB_DIR\n")
    endif()
    string(APPEND content "exec '${NANOPB_MCPP_PYTHON}' -m nanopb_mcpp.plugin \"\$@\"\n")
    # file(CONFIGURE) writes only when the content changes, so that a new
    # configure run does not make every generation step run again.
    file(CONFIGURE OUTPUT "${file}" CONTENT "${content}" @ONLY)
    file(
      CHMOD "${file}"
      PERMISSIONS
        OWNER_READ
        OWNER_WRITE
        OWNER_EXECUTE
        GROUP_READ
        GROUP_EXECUTE
        WORLD_READ
        WORLD_EXECUTE
    )
  endif()
  set(${out_var} "${file}" PARENT_SCOPE)
endfunction()

function(_nanopb_mcpp_setup)
  get_property(done GLOBAL PROPERTY NANOPB_MCPP_SETUP_DONE)
  if(done)
    get_property(protoc GLOBAL PROPERTY NANOPB_MCPP_PROTOC_COMMAND)
    get_property(plugin GLOBAL PROPERTY NANOPB_MCPP_PLUGIN_FILE)
    set(_NANOPB_MCPP_PROTOC "${protoc}" PARENT_SCOPE)
    set(_NANOPB_MCPP_PLUGIN_FILE "${plugin}" PARENT_SCOPE)
    return()
  endif()
  _nanopb_mcpp_find_python()
  _nanopb_mcpp_check_python_module(google.protobuf protobuf)
  if(NOT NANOPB_MCPP_NANOPB_DIR AND NOT DEFINED ENV{NANOPB_DIR})
    _nanopb_mcpp_check_python_module(nanopb.generator nanopb)
  endif()
  _nanopb_mcpp_find_protoc()
  _nanopb_mcpp_plugin(plugin)
  set_property(GLOBAL PROPERTY NANOPB_MCPP_SETUP_DONE TRUE)
  set_property(GLOBAL PROPERTY NANOPB_MCPP_PROTOC_COMMAND "${NANOPB_MCPP_PROTOC_COMMAND}")
  set_property(GLOBAL PROPERTY NANOPB_MCPP_PLUGIN_FILE "${plugin}")
  set(_NANOPB_MCPP_PROTOC "${NANOPB_MCPP_PROTOC_COMMAND}" PARENT_SCOPE)
  set(_NANOPB_MCPP_PLUGIN_FILE "${plugin}" PARENT_SCOPE)
endfunction()

# --- well-known types -------------------------------------------------------------

function(_nanopb_mcpp_wkt_dir out_var)
  if(NANOPB_MCPP_WKT_DIR)
    set(${out_var} "${NANOPB_MCPP_WKT_DIR}" PARENT_SCOPE)
    return()
  endif()
  set(hints "")
  list(GET _NANOPB_MCPP_PROTOC 0 protoc0)
  if(protoc0 STREQUAL NANOPB_MCPP_PYTHON)
    execute_process(
      COMMAND
        "${NANOPB_MCPP_PYTHON}" -c
        "import grpc_tools,os;print(os.path.join(os.path.dirname(grpc_tools.__file__),'_proto'))"
      OUTPUT_VARIABLE d
      OUTPUT_STRIP_TRAILING_WHITESPACE
      ERROR_QUIET
    )
    list(APPEND hints "${d}")
  elseif(EXISTS "${protoc0}")
    get_filename_component(d "${protoc0}" DIRECTORY)
    list(APPEND hints "${d}/../include")
  endif()
  find_path(
    NANOPB_MCPP_WKT_DIR
    google/protobuf/timestamp.proto
    HINTS ${hints} ${Protobuf_INCLUDE_DIRS}
    PATHS /usr/include /usr/local/include
    NO_CMAKE_FIND_ROOT_PATH
  )
  if(NOT NANOPB_MCPP_WKT_DIR)
    message(
      FATAL_ERROR
      "nanopb_mcpp: google/protobuf/timestamp.proto not found; "
      "set NANOPB_MCPP_WKT_DIR to protoc's include directory"
    )
  endif()
  set(${out_var} "${NANOPB_MCPP_WKT_DIR}" PARENT_SCOPE)
endfunction()

#[=======================================================================[.rst:
nanopb_mcpp_well_known_types
--------------------------------

Return in ``<out_var>`` the target holding the generated code of the
well-known types Empty, Timestamp, Duration, the wrappers, FieldMask and
Any, with the bounds of the shipped ``proto/google/protobuf/*.options``.
The target is created on the first call.
#]=======================================================================]
function(nanopb_mcpp_well_known_types out_var)
  if(NOT TARGET nanopb_mcpp_well_known_types)
    _nanopb_mcpp_setup()
    _nanopb_mcpp_wkt_dir(wkt)
    set(protos "")
    foreach(
      name
      IN
      ITEMS empty timestamp duration wrappers field_mask any
    )
      list(APPEND protos "${wkt}/google/protobuf/${name}.proto")
    endforeach()
    add_library(nanopb_mcpp_well_known_types STATIC)
    add_library(nanopb_mcpp::well_known_types ALIAS nanopb_mcpp_well_known_types)
    nanopb_mcpp_generate(
      nanopb_mcpp_well_known_types
      PROTOS ${protos}
      IMPORT_DIRS "${wkt}"
      OUTPUT_DIR "${CMAKE_BINARY_DIR}/nanopb_mcpp/well_known_types"
    )
  endif()
  set(${out_var} nanopb_mcpp_well_known_types PARENT_SCOPE)
endfunction()

#[=======================================================================[.rst:
nanopb_mcpp_generate
------------------------

.. code-block:: cmake

  nanopb_mcpp_generate(<target>
    PROTOS <file>...
    [IMPORT_DIRS <dir>...]
    [OPTIONS_FILES <file>...]
    [OPTIONS_DIRS <dir>...]
    [ENUM_SIZE nanopb|int]
    [ORDER declared|aligned]
    [OUTPUT_DIR <dir>]
    [GENERATOR_ARGS <arg>...]
    [DEPENDS <target>...]
    [WELL_KNOWN_TYPES])

Generate ``<name>.pb.hpp`` and ``<name>.pb.cpp`` for each proto file at build
time, add the sources to ``<target>``, add the output directory to its
public include directories and link it to the runtime.

``IMPORT_DIRS`` are the protoc import paths; each proto file must be inside
one of them (default: the current source directory). nanopb looks for
``<name>.options`` next to each proto file in the import and options
directories. ``OPTIONS_FILES`` name options files to use for all proto files
instead. ``DEPENDS`` names other targets made with this function whose proto
files these import: their import and options directories are added and they
are linked. ``WELL_KNOWN_TYPES`` links the generated well-known types.
#]=======================================================================]
function(nanopb_mcpp_generate target)
  cmake_parse_arguments(
    PARSE_ARGV 1
    arg
    "WELL_KNOWN_TYPES"
    "ENUM_SIZE;ORDER;OUTPUT_DIR"
    "PROTOS;IMPORT_DIRS;OPTIONS_FILES;OPTIONS_DIRS;GENERATOR_ARGS;DEPENDS"
  )
  if(arg_UNPARSED_ARGUMENTS)
    message(FATAL_ERROR "nanopb_mcpp_generate: unknown arguments: ${arg_UNPARSED_ARGUMENTS}")
  endif()
  if(NOT TARGET "${target}")
    message(FATAL_ERROR "nanopb_mcpp_generate: '${target}' is not a target")
  endif()
  if(NOT arg_PROTOS)
    message(FATAL_ERROR "nanopb_mcpp_generate: no PROTOS given")
  endif()
  if(NOT arg_ENUM_SIZE)
    set(arg_ENUM_SIZE "${NANOPB_MCPP_ENUM_SIZE}")
  endif()
  if(NOT arg_ENUM_SIZE MATCHES "^(int|nanopb)$")
    message(FATAL_ERROR "nanopb_mcpp_generate: ENUM_SIZE must be int or nanopb")
  endif()
  if(NOT arg_ORDER)
    set(arg_ORDER "${NANOPB_MCPP_ORDER}")
  endif()
  if(NOT arg_ORDER MATCHES "^(aligned|declared)$")
    message(FATAL_ERROR "nanopb_mcpp_generate: ORDER must be aligned or declared")
  endif()
  if(NOT arg_OUTPUT_DIR)
    set(arg_OUTPUT_DIR "${CMAKE_CURRENT_BINARY_DIR}/nanopb_mcpp/${target}")
  endif()
  get_filename_component(out "${arg_OUTPUT_DIR}" ABSOLUTE BASE_DIR "${CMAKE_CURRENT_BINARY_DIR}")
  if(NOT arg_IMPORT_DIRS)
    set(arg_IMPORT_DIRS "${CMAKE_CURRENT_SOURCE_DIR}")
  endif()

  _nanopb_mcpp_setup()
  get_property(NANOPB_MCPP_ROOT GLOBAL PROPERTY NANOPB_MCPP_ROOT)
  get_property(NANOPB_MCPP_CMAKE_DIR GLOBAL PROPERTY NANOPB_MCPP_CMAKE_DIR)
  get_property(NANOPB_MCPP_GENERATOR_SOURCES GLOBAL PROPERTY NANOPB_MCPP_GENERATOR_SOURCES)
  if(NOT DEFINED NANOPB_MCPP_RUNTIME_TARGET)
    get_property(NANOPB_MCPP_RUNTIME_TARGET GLOBAL PROPERTY NANOPB_MCPP_RUNTIME_TARGET)
  endif()

  set(import_dirs "")
  foreach(d IN LISTS arg_IMPORT_DIRS)
    get_filename_component(d "${d}" ABSOLUTE)
    list(APPEND import_dirs "${d}")
  endforeach()
  set(options_dirs "")
  foreach(d IN LISTS arg_OPTIONS_DIRS)
    get_filename_component(d "${d}" ABSOLUTE)
    list(APPEND options_dirs "${d}")
  endforeach()

  # import and options directories of the proto libraries this one uses
  set(deps ${arg_DEPENDS})
  get_target_property(linked "${target}" LINK_LIBRARIES)
  if(linked)
    list(APPEND deps ${linked})
  endif()
  set(dep_import_dirs "")
  set(dep_options_dirs "")
  foreach(dep IN LISTS deps)
    if(TARGET "${dep}")
      get_target_property(di "${dep}" NANOPB_MCPP_IMPORT_DIRS)
      get_target_property(do "${dep}" NANOPB_MCPP_OPTIONS_DIRS)
      if(di)
        list(APPEND dep_import_dirs ${di})
      endif()
      if(do)
        list(APPEND dep_options_dirs ${do})
      endif()
    endif()
  endforeach()
  list(REMOVE_DUPLICATES dep_import_dirs)
  list(REMOVE_DUPLICATES dep_options_dirs)
  set_property(
    TARGET "${target}"
    APPEND
    PROPERTY NANOPB_MCPP_IMPORT_DIRS ${import_dirs} ${dep_import_dirs}
  )
  set_property(
    TARGET "${target}"
    APPEND
    PROPERTY NANOPB_MCPP_OPTIONS_DIRS ${options_dirs} ${dep_options_dirs}
  )

  # the generator parameter: own parameters, then nanopb's options
  set(params "enum_size=${arg_ENUM_SIZE}" "order=${arg_ORDER}")
  if(NANOPB_MCPP_NANOPB_DIR)
    list(APPEND params "nanopb_dir=${NANOPB_MCPP_NANOPB_DIR}")
  endif()
  foreach(d IN LISTS import_dirs dep_import_dirs options_dirs dep_options_dirs)
    list(APPEND params "-I${d}")
  endforeach()
  list(APPEND params "-I${NANOPB_MCPP_ROOT}/proto")

  set(options_deps "")
  list(LENGTH arg_OPTIONS_FILES n_options)
  if(n_options EQUAL 1)
    get_filename_component(f "${arg_OPTIONS_FILES}" ABSOLUTE)
    list(APPEND params "-f${f}")
    list(APPEND options_deps "${f}")
  elseif(n_options GREATER 1)
    set(merged "${out}/${target}.options")
    set(abs_files "")
    foreach(f IN LISTS arg_OPTIONS_FILES)
      get_filename_component(f "${f}" ABSOLUTE)
      list(APPEND abs_files "${f}")
    endforeach()
    add_custom_command(
      OUTPUT "${merged}"
      COMMAND
        "${CMAKE_COMMAND}" "-DOUTPUT=${merged}" "-DINPUTS=${abs_files}" -P
        "${NANOPB_MCPP_CMAKE_DIR}/NanopbMcppConcat.cmake"
      DEPENDS ${abs_files} "${NANOPB_MCPP_CMAKE_DIR}/NanopbMcppConcat.cmake"
      COMMENT "Merging nanopb options for ${target}"
      VERBATIM
    )
    list(APPEND params "-f${merged}")
    list(APPEND options_deps "${merged}")
  endif()
  list(APPEND params ${arg_GENERATOR_ARGS})
  # every .options file the generator may read
  foreach(d IN LISTS import_dirs dep_import_dirs options_dirs dep_options_dirs)
    file(GLOB_RECURSE found CONFIGURE_DEPENDS "${d}/*.options")
    list(APPEND options_deps ${found})
  endforeach()
  file(GLOB wkt_options CONFIGURE_DEPENDS "${NANOPB_MCPP_ROOT}/proto/google/protobuf/*.options")
  list(APPEND options_deps ${wkt_options})
  list(REMOVE_DUPLICATES options_deps)
  list(JOIN params "," param_string)

  set(protoc_includes "")
  foreach(d IN LISTS import_dirs dep_import_dirs)
    list(APPEND protoc_includes "-I${d}")
  endforeach()
  list(REMOVE_DUPLICATES protoc_includes)

  set(use_depfile OFF)
  if(CMAKE_GENERATOR MATCHES "Ninja|Makefiles" OR CMAKE_VERSION VERSION_GREATER_EQUAL 3.21)
    set(use_depfile ON)
  endif()

  foreach(proto IN LISTS arg_PROTOS)
    get_filename_component(proto "${proto}" ABSOLUTE)
    set(rel "")
    foreach(d IN LISTS import_dirs)
      file(RELATIVE_PATH r "${d}" "${proto}")
      if(NOT r MATCHES "^\\.\\./" AND NOT IS_ABSOLUTE "${r}")
        set(rel "${r}")
        break()
      endif()
    endforeach()
    if(NOT rel)
      message(
        FATAL_ERROR
        "nanopb_mcpp_generate: ${proto} is not inside any of IMPORT_DIRS "
        "(${import_dirs})"
      )
    endif()
    string(REGEX REPLACE "\\.proto$" "" stem "${rel}")
    set(header "${out}/${stem}.pb.hpp")
    set(source "${out}/${stem}.pb.cpp")
    set(depfile "${out}/${stem}.pb.d")
    set(depfile_args "")
    if(use_depfile)
      set(depfile_args DEPFILE "${depfile}")
    endif()
    add_custom_command(
      OUTPUT "${header}" "${source}"
      COMMAND "${CMAKE_COMMAND}" -E make_directory "${out}"
      COMMAND
        ${_NANOPB_MCPP_PROTOC} "--plugin=protoc-gen-nanopb_mcpp=${_NANOPB_MCPP_PLUGIN_FILE}"
        "--nanopb_mcpp_out=${out}" "--nanopb_mcpp_opt=${param_string}" ${protoc_includes}
        "--dependency_out=${depfile}" "${proto}"
      DEPENDS
        "${proto}"
        ${options_deps}
        ${NANOPB_MCPP_GENERATOR_SOURCES}
        "${_NANOPB_MCPP_PLUGIN_FILE}"
        ${depfile_args}
      COMMENT "Generating C++ from ${rel} with nanopb_mcpp"
      VERBATIM
      COMMAND_EXPAND_LISTS
    )
    target_sources("${target}" PRIVATE "${header}" "${source}")
  endforeach()

  target_include_directories("${target}" PUBLIC "$<BUILD_INTERFACE:${out}>")
  if(NANOPB_MCPP_RUNTIME_TARGET)
    target_link_libraries("${target}" PUBLIC ${NANOPB_MCPP_RUNTIME_TARGET})
  endif()
  foreach(dep IN LISTS arg_DEPENDS)
    target_link_libraries("${target}" PUBLIC "${dep}")
  endforeach()
  if(arg_WELL_KNOWN_TYPES)
    nanopb_mcpp_well_known_types(wkt_target)
    target_link_libraries("${target}" PUBLIC "${wkt_target}")
  endif()
endfunction()
