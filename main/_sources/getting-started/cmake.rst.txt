Getting started with CMake
==========================

This page builds a host program that encodes and decodes a message. The
complete project is in ``examples/cmake/`` of the repository.

Prerequisites
-------------

- A C++20 compiler: GCC 12, Clang 16, Apple Clang or MSVC 2022, or newer.
- CMake 3.20 or newer.
- Python 3.11 or newer with the generator:

  .. code-block:: sh

     python -m pip install 'nanopb-mcpp[protoc]'

  This installs the ``protoc`` plugin ``protoc-gen-nanopb_mcpp``, its
  dependencies ``nanopb`` and ``protobuf``, and, through the ``[protoc]``
  extra, ``protoc`` itself as the Python package ``grpcio-tools``. Leave the
  extra out if ``protoc`` 3.21 or newer is installed otherwise.

The schema
----------

``proto/example/v1/sensor.proto``:

.. literalinclude:: ../../examples/cmake/proto/example/v1/sensor.proto
   :language: proto
   :lines: 2-

Every string, bytes, repeated and map field needs a bound, which nanopb reads
from an options file next to the proto file,
``proto/example/v1/sensor.options``:

.. literalinclude:: ../../examples/cmake/proto/example/v1/sensor.options
   :language: text
   :lines: 2-

A field without a bound stops the generator with an error that names the
field and the option to set. See :doc:`/concepts/bounds`.

The project
-----------

``CMakeLists.txt``:

.. code-block:: cmake

   cmake_minimum_required(VERSION 3.20)
   project(sensor_example LANGUAGES C CXX)

   find_package(nanopb_mcpp 0.1 CONFIG REQUIRED)

   add_executable(sensor_example main.cpp)
   target_compile_features(sensor_example PRIVATE cxx_std_20)
   nanopb_mcpp_generate(sensor_example
                            PROTOS proto/example/v1/sensor.proto
                            IMPORT_DIRS proto)

``nanopb_mcpp_generate()`` runs ``protoc`` with the plugin at build time,
adds ``example/v1/sensor.pb.hpp`` and ``sensor.pb.cpp`` to the target, adds
their directory to its include path and links it to the runtime library
``nanopb_mcpp::runtime``. Generation runs again when the proto file, a
proto file it imports, an options file or the generator changes. All
arguments are described in :doc:`/reference/cmake`.

Point CMake to the package that pip installed:

.. code-block:: sh

   cmake -S . -B build \
     -Dnanopb_mcpp_DIR="$(python -m nanopb_mcpp --cmake-dir)"
   cmake --build build

The Python distribution holds the runtime sources and the CMake package, so
no separate download is needed. The runtime is built as part of your project
and links to nanopb's core library, which CMake finds in this order:

#. an existing target named by ``NANOPB_MCPP_NANOPB_TARGET``;
#. nanopb's own CMake package, ``find_package(nanopb CONFIG)``;
#. nanopb sources in ``NANOPB_MCPP_NANOPB_SOURCE_DIR`` or the
   ``NANOPB_DIR`` environment variable;
#. nanopb fetched with FetchContent (``NANOPB_MCPP_FETCH_NANOPB``, on
   by default).

The program
-----------

``main.cpp`` builds a reading, encodes it, decodes it and prints it. The
parts below are taken from it.

A message is a struct with a member per field. Designated initializers name
the members in the order of the ``.proto`` file; a string literal longer than
its bound does not compile. Values known only at run time go through the
``try_...`` functions, which return ``false`` or ``nullptr`` when a bound is
reached and leave the field unchanged:

.. literalinclude:: ../../examples/cmake/main.cpp
   :language: cpp
   :start-after: // [build]
   :end-before: // [build]
   :dedent: 4

``nanopb::buffer_for<Reading>`` is a ``std::array`` of
``Reading::max_encoded_size`` octets, the largest encoded size the message
can have as nanopb computes it, so it always holds the message.
``nanopb::encode()`` returns the encoded octets, a prefix of the buffer, or
nanopb's error:

.. literalinclude:: ../../examples/cmake/main.cpp
   :language: cpp
   :start-after: // [encode]
   :end-before: // [encode]
   :dedent: 4

``nanopb::decode()`` replaces the message; after a failure it equals
``Reading{}``:

.. literalinclude:: ../../examples/cmake/main.cpp
   :language: cpp
   :start-after: // [decode]
   :end-before: // [decode]
   :dedent: 4

Members are read as they are: a string converts to ``std::string_view``, a
repeated field is a range, a map lookup returns a pointer, a ``oneof`` tells
which member it holds:

.. literalinclude:: ../../examples/cmake/main.cpp
   :language: cpp
   :start-after: // [read]
   :end-before: // [read]
   :dedent: 4

The results of ``encode()``, ``decode()`` and the ``try_...`` functions are
``[[nodiscard]]``. All member types and functions are described in
:doc:`/reference/generated-api` and :doc:`/reference/runtime-api`.

Other ways to get the package
-----------------------------

FetchContent
   Build nanopb-mcpp from a release archive or the repository as part
   of your project. The generator then runs from that source tree; pip only
   has to provide ``nanopb`` and ``protobuf``.

   .. code-block:: cmake

      include(FetchContent)
      FetchContent_Declare(nanopb_mcpp
        GIT_REPOSITORY https://github.com/IntergatedCircuits/nanopb-mcpp.git
        GIT_TAG v0.1.0)
      FetchContent_MakeAvailable(nanopb_mcpp)

``add_subdirectory()``
   The same with a copy of the repository in your tree, for example as a git
   submodule.

Installed package
   ``cmake --install`` installs the headers, the library, the CMake package
   and the generator under a prefix; ``find_package(nanopb_mcpp CONFIG)``
   then finds it through ``CMAKE_PREFIX_PATH``.

Mixed projects
--------------

Code generated by nanopb's C generator and by nanopb-mcpp can share one
schema and one program; see :doc:`/guides/mixed-projects`.
