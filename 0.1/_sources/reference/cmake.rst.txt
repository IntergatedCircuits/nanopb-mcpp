CMake reference
===============

Getting the package
-------------------

The runtime library is the target ``nanopb_mcpp::runtime``. The same code
works with three ways of getting it:

.. code-block:: cmake

   # 1. a copy in the project
   add_subdirectory(third_party/nanopb-mcpp)

   # 2. FetchContent
   include(FetchContent)
   FetchContent_Declare(nanopb_mcpp
     GIT_REPOSITORY https://github.com/IntergatedCircuits/nanopb-mcpp.git
     GIT_TAG v0.1.0)
   FetchContent_MakeAvailable(nanopb_mcpp)

   # 3. an installed package, the source tree, or the Python wheel:
   #    -Dnanopb_mcpp_DIR=$(python -m nanopb_mcpp --cmake-dir)
   find_package(nanopb_mcpp 0.1 CONFIG REQUIRED)

Before 1.0, ``find_package()`` accepts the same minor version only.

nanopb
------

The runtime links to nanopb's core library, found in this order:

1. the target named by ``NANOPB_MCPP_NANOPB_TARGET``;
2. nanopb's own CMake package, ``find_package(nanopb CONFIG)``;
3. the nanopb sources in ``NANOPB_MCPP_NANOPB_SOURCE_DIR`` or the
   environment variable ``NANOPB_DIR``;
4. nanopb fetched with FetchContent at ``NANOPB_MCPP_NANOPB_GIT_TAG`` (if
   ``NANOPB_MCPP_FETCH_NANOPB`` is ``ON``, the default).

The nanopb configuration is set once and reaches every target that links the
runtime, and nanopb's core library if this project builds it:

.. list-table::
   :header-rows: 1

   * - Option
     - Defines
   * - ``NANOPB_MCPP_FIELD_32BIT``
     - ``PB_FIELD_32BIT``
   * - ``NANOPB_MCPP_NO_ERRMSG``
     - ``PB_NO_ERRMSG``
   * - ``NANOPB_MCPP_BUFFER_ONLY``
     - ``PB_BUFFER_ONLY``
   * - ``NANOPB_MCPP_WITHOUT_64BIT``
     - ``PB_WITHOUT_64BIT``
   * - ``NANOPB_MCPP_CONVERT_DOUBLE_FLOAT``
     - ``PB_CONVERT_DOUBLE_FLOAT``
   * - ``NANOPB_MCPP_DEFINITIONS``
     - further macros, as ``NAME`` or ``NAME=VALUE``, for example
       ``NANOPB_MCPP_CONFIG_HEADER=<my_config.h>`` to define
       ``NANOPB_MCPP_ASSERT()`` (:doc:`runtime-api`)

The configuration is checked at compile time. Configuring computes the
runtime's configuration from these options and from the definitions that
nanopb's core library exports, and defines it as
``NANOPB_MCPP_EXPECTED_CFG`` for every target that links the runtime. A
source compiled with other macros, for example because a target adds
``PB_NO_ERRMSG`` for itself, fails to compile. When nanopb's core library is
a target of the same build, it gets a check source as well and fails to
compile with another configuration. An imported core library, from
``find_package(nanopb)`` or an imported ``NANOPB_MCPP_NANOPB_TARGET``, cannot
be checked: configuring prints the macros it must be built with.

Code that escapes the compile-time check (generator expressions in the
definitions, or a build without CMake) still fails to link, with an undefined
symbol whose name contains the configuration
(``npb_desc_cfg_f1_e0_b0_w0_d0``).

nanopb_mcpp_generate()
----------------------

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
time, add them to ``<target>``, add the output directory to its public
include directories and link it to ``nanopb_mcpp::runtime``.

``PROTOS``
   The proto files. Each must be inside one of the ``IMPORT_DIRS``; its path
   relative to that directory is the path of the generated files.
``IMPORT_DIRS``
   protoc's import paths, also searched for ``<name>.options``. Default: the
   current source directory.
``OPTIONS_FILES``
   Options files for all proto files, instead of ``<name>.options`` next to
   each. Several files are merged.
``OPTIONS_DIRS``
   Further directories to search for ``<name>.options``.
``ENUM_SIZE``, ``ORDER``
   The generator parameters (:doc:`/reference/options`). Defaults: the cache
   variables ``NANOPB_MCPP_ENUM_SIZE`` (``nanopb``) and ``NANOPB_MCPP_ORDER``
   (``declared``).
``OUTPUT_DIR``
   Where the files go. Default: ``<binary dir>/nanopb_mcpp/<target>``.
``GENERATOR_ARGS``
   Further generator parameters or nanopb options, as in
   ``--nanopb_mcpp_opt``.
``DEPENDS``
   Other targets made with this function whose proto files these import.
   Their import and options directories are used and they are linked. Targets
   already linked to ``<target>`` count as well.
``WELL_KNOWN_TYPES``
   Link the generated well-known types (``nanopb_mcpp::well_known_types``):
   ``Empty``, ``Timestamp``, ``Duration``, the wrappers, ``FieldMask`` and
   ``Any``, with the bounds of the shipped options.

Generation runs again when a proto file, an imported proto file, an options
file or the generator changes, and only then.

.. code-block:: cmake

   add_library(common_protos STATIC)
   nanopb_mcpp_generate(common_protos PROTOS proto/common/v1/common.proto
                        IMPORT_DIRS proto)

   add_executable(app main.cpp)
   nanopb_mcpp_generate(app PROTOS proto/app/v1/app.proto
                        IMPORT_DIRS proto DEPENDS common_protos
                        ENUM_SIZE int WELL_KNOWN_TYPES)

Tools
-----

.. list-table::
   :header-rows: 1

   * - Cache variable
     - Meaning
   * - ``NANOPB_MCPP_PROTOC``
     - protoc to use. Default: ``protoc`` on the path, else the target
       ``protobuf::protoc``, else ``python -m grpc_tools.protoc``.
   * - ``NANOPB_MCPP_PYTHON``
     - Python for the generator, 3.11 or newer. Its packages ``protobuf``
       and ``nanopb`` are checked at configure time.
   * - ``NANOPB_MCPP_NANOPB_DIR``
     - A nanopb checkout whose generator to use instead of the ``nanopb``
       package.
   * - ``NANOPB_MCPP_PLUGIN``
     - A ``protoc-gen-nanopb_mcpp`` to use instead of the generator next to
       the CMake files.
   * - ``NANOPB_MCPP_WKT_DIR``
     - The directory with ``google/protobuf/*.proto``, if not found.

The generator runs on the build host, so cross-compiling needs no further
settings.

Installing
----------

``cmake --install`` installs the headers, the library, the CMake package with
its version file and functions, the generator and the shipped options. The
installed package is relocatable. With ``NANOPB_MCPP_INSTALL`` (on for a
top-level build) the rules are created.

Other options
-------------

``NANOPB_MCPP_BUILD_TESTS``, ``NANOPB_MCPP_BUILD_EXAMPLES``: build the tests
and the examples. The tests take ``NANOPB_MCPP_SANITIZE``,
``NANOPB_MCPP_COVERAGE``, ``NANOPB_MCPP_WERROR``,
``NANOPB_MCPP_BUILD_COMPAT_TESTS``, ``NANOPB_MCPP_BUILD_INTEROP_TESTS`` and
``NANOPB_MCPP_BUILD_FUZZERS``. The CMake code changes no global state: it
sets no global compile flags, and every option and cache variable starts with
``NANOPB_MCPP_``.
