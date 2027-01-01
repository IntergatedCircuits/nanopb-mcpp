Getting started with plain protoc
=================================

Without a build system, run ``protoc`` with the plugin and compile the
output together with the runtime and nanopb's core library.

Generating
----------

.. code-block:: sh

   python -m pip install 'nanopb-mcpp[protoc]'

   python -m grpc_tools.protoc -Iproto \
     --nanopb_mcpp_out=generated \
     --nanopb_mcpp_opt=-Iproto \
     proto/example/v1/sensor.proto

With another ``protoc`` (3.21 or newer) the call is the same with ``protoc``
in place of ``python -m grpc_tools.protoc``. When the plugin is not on the
``PATH``, name it with
``--plugin=protoc-gen-nanopb_mcpp=/path/to/protoc-gen-nanopb_mcpp``.

For each input file ``<path>/<name>.proto`` the plugin writes
``<path>/<name>.pb.hpp`` and ``<path>/<name>.pb.cpp`` below the output
directory.

The parameter ``--nanopb_mcpp_opt`` takes a comma-separated list:

- the generator's parameters as ``key=value``, such as ``enum_size=nanopb``
  or ``order=declared``;
- nanopb's own command-line options, with the meaning nanopb gives them:
  ``-I<dir>`` adds a directory in which nanopb looks for ``<name>.options``,
  ``-f<file>`` names an options file, ``-s<option>:<value>`` sets an option
  for all fields.

Give ``-I`` with the same directories as ``protoc``'s ``-I``, so that nanopb
finds the options files of imported proto files too: their bounds enter the
maximum encoded sizes. All parameters and options are listed in
:doc:`/reference/options`.

Compiling
---------

.. code-block:: sh

   NANOPB=/path/to/nanopb                       # pb.h, pb_*.c
   MCPP=$(python -m nanopb_mcpp --root-dir)

   c++ -std=c++20 -Igenerated -I"$MCPP/include" -I"$NANOPB" \
     main.cpp generated/example/v1/sensor.pb.cpp "$MCPP/src/runtime.cpp" \
     "$NANOPB"/pb_common.c "$NANOPB"/pb_encode.c "$NANOPB"/pb_decode.c \
     -o sensor_example

Compile all of them with the same nanopb configuration macros
(``PB_FIELD_32BIT``, ``PB_NO_ERRMSG``, ``PB_BUFFER_ONLY``,
``PB_WITHOUT_64BIT``, ``PB_CONVERT_DOUBLE_FLOAT``). A mismatch between the
runtime and the generated code fails at link time with an undefined symbol
whose name contains ``cfg_f…_e…_b…_w…_d…``: the digits tell which macros
each side was built with.

nanopb's ``.c`` files compile as C; with a C++ compiler driver, compile them
separately or with ``-x c``.

Choosing the nanopb generator
-----------------------------

The plugin uses nanopb's generator from the ``nanopb`` Python package by
default. To use the generator of a nanopb checkout instead, so that the
generator and the C runtime come from the same nanopb release, set the
environment variable ``NANOPB_DIR`` or pass ``nanopb_dir=<path>`` in the
parameter. Supported nanopb releases are listed in
:doc:`/reference/compatibility`.
