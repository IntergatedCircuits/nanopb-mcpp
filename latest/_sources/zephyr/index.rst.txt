.. _zephyr-guide:

Zephyr guide
############

nanopb_mcpp is a Zephyr module. It builds the runtime as a Zephyr
library, uses the nanopb library and generator of Zephyr's nanopb module,
and provides the CMake function ``zephyr_nanopb_mcpp_sources()``, the
counterpart of Zephyr's ``zephyr_nanopb_sources()``.

Supported versions: the latest Zephyr LTS and the latest release; ``main``
is tested nightly. The module is developed against Zephyr 4.5.

Adding the module
*****************

Add the repository to your ``west.yml``. Your manifest must also contain
Zephyr's nanopb module; if you import Zephyr's manifest with a
``name-allowlist``, add ``nanopb`` to it.

.. code-block:: yaml

   manifest:
     projects:
       - name: zephyr
         url: https://github.com/zephyrproject-rtos/zephyr
         revision: v4.5.1
         import:
           name-allowlist:
             - nanopb
             # ... the modules of your boards
       - name: nanopb-mcpp
         url: https://github.com/IntergatedCircuits/nanopb-mcpp
         revision: v0.1.0
         path: modules/lib/nanopb-mcpp

Then run ``west update`` and install the Python packages the generator
needs, which ``west packages pip`` lists from the module:

.. code-block:: console

   west update
   west packages pip --install

The generator runs from the module's source tree, so no separate
``pip install nanopb-mcpp`` is needed. It needs ``protoc`` on the
``PATH``, as Zephyr's nanopb support does, and the Python packages
``protobuf`` and ``grpcio-tools``.

Configuration
*************

Enable the module in ``prj.conf``. It needs C++20 and the full C++ standard
library, which ``CONFIG_NANOPB_MCPP`` selects (the runtime uses ``<span>``,
``<string_view>``, ``<optional>`` and ``<array>``, which Zephyr's minimal C++
library lacks):

.. code-block:: kconfig

   CONFIG_CPP=y
   CONFIG_STD_CPP20=y
   CONFIG_NANOPB=y
   CONFIG_NANOPB_MCPP=y

.. list-table:: Kconfig options
   :header-rows: 1
   :widths: 40 60

   * - Option
     - Effect
   * - ``CONFIG_NANOPB_MCPP``
     - Build the runtime and provide ``zephyr_nanopb_mcpp_sources()``.
       Depends on ``CONFIG_NANOPB``, ``CONFIG_CPP`` and C++20 or newer;
       selects ``CONFIG_REQUIRES_FULL_LIBCPP``.
   * - ``CONFIG_NANOPB_MCPP_ENUM_SIZE_NANOPB`` (default),
       ``CONFIG_NANOPB_MCPP_ENUM_SIZE_INT``
     - Default ``enum_size`` of generated code. See :ref:`enum-size-guide`.
   * - ``CONFIG_NANOPB_MCPP_ORDER_DECLARED`` (default),
       ``CONFIG_NANOPB_MCPP_ORDER_ALIGNED``
     - Default member order of generated structs: the order of the
       ``.proto`` file, or by descending alignment. Designated initializers
       follow it.

The nanopb configuration follows the nanopb module: ``CONFIG_NANOPB_NO_ERRMSG``,
``CONFIG_NANOPB_BUFFER_ONLY``, ``CONFIG_NANOPB_WITHOUT_64BIT``,
``CONFIG_NANOPB_ENCODE_ARRAYS_UNPACKED``, ``CONFIG_NANOPB_VALIDATE_UTF8`` and
``CONFIG_NANOPB_ENABLE_MALLOC`` become compile definitions of every Zephyr
library and of the application, so nanopb's C code, the nanopb-mcpp
runtime and all generated code use the same configuration. Code built with
another configuration fails to link, see the runtime reference.

Assertions
**********

The module defines ``NANOPB_MCPP_ASSERT(cond)`` as ``__ASSERT_NO_MSG(cond)``,
so the unchecked operations of the runtime are checked when
``CONFIG_ASSERT`` is enabled: ``operator[]`` of a
``nanopb::inplace_vector`` with an index out of range, ``front()``,
``back()`` and ``pop_back()`` of an empty one, ``*`` and ``->`` of an empty
``nanopb::optional``, ``erase()`` outside the
container, and the value or error of a ``nanopb::result`` in the wrong
state. A definition of ``NANOPB_MCPP_ASSERT`` of the application (on the
command line or in a ``NANOPB_MCPP_CONFIG_HEADER``) takes precedence; see
:doc:`/reference/runtime-api`.

Generating code
***************

.. code-block:: cmake

   zephyr_nanopb_mcpp_sources(<target> <proto>...
     [IMPORT_DIRS <dir>...]
     [OPTIONS_FILES <file>...]
     [OPTIONS_DIRS <dir>...]
     [ENUM_SIZE nanopb|int]
     [ORDER declared|aligned]
     [OPTIONS <generator parameter>...])

The function generates ``<name>.pb.hpp`` and ``<name>.pb.cpp`` for each proto
file into ``<build>/nanopb_mcpp/<target>/``, adds the sources to
``<target>`` and that directory to its include path. ``<target>`` is ``app``
or a Zephyr library (``zephyr_library_named()``). Generation reruns when a
proto file, an imported proto file, an options file or the generator
changes.

- Proto files are named relative to the current source directory, as for
  ``zephyr_nanopb_sources()``; ``IMPORT_DIRS`` gives other import paths,
  and each proto file must be inside one of them. The include path of a
  generated header follows: ``src/sample/v1/status.proto`` with
  ``IMPORT_DIRS src`` gives ``#include "sample/v1/status.pb.hpp"``.
- nanopb finds ``<name>.options`` next to each proto file in the import
  directories and in ``OPTIONS_DIRS``; ``OPTIONS_FILES`` names options files
  for all proto files instead.
- ``OPTIONS`` passes further generator parameters (``key=value``) and nanopb
  options (``-s``...), see the options reference.
- The generator is the nanopb module's: ``NANOPB_MCPP_NANOPB_DIR``
  defaults to ``ZEPHYR_NANOPB_MODULE_DIR``.

Example, from ``samples/zephyr/encode_decode``:

.. code-block:: cmake

   cmake_minimum_required(VERSION 3.20.0)
   find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
   project(nanopb_mcpp_encode_decode)

   target_sources(app PRIVATE src/main.cpp)
   zephyr_nanopb_mcpp_sources(app src/sample/v1/status.proto IMPORT_DIRS src)

nanopb C and nanopb-mcpp in one application
*******************************************

Both generators can process the same schema in one application; their names
do not collide (``mixed_v1_Telemetry`` against ``mixed::v1::Telemetry``) and
both headers may be included in one translation unit:

.. code-block:: cmake

   list(APPEND CMAKE_MODULE_PATH ${ZEPHYR_BASE}/modules/nanopb)
   include(nanopb)
   zephyr_nanopb_sources(app src/mixed/v1/telemetry.proto)
   zephyr_nanopb_mcpp_sources(app src/mixed/v1/telemetry.proto IMPORT_DIRS src)

Both read the same ``.options`` file, so bounds and maximum encoded sizes
agree: ``mixed::v1::Telemetry::max_encoded_size`` equals
``mixed_v1_Telemetry_size``. The structures differ in layout and may differ
in size, because the C++ member types are aligned as units
(:doc:`/concepts/member-layout`); messages are exchanged in encoded form.

Samples
*******

``samples/zephyr/encode_decode``
   Builds a message with designated initializers, encodes it, decodes it and
   prints both; shows that ``try_assign()`` refuses a string over its
   bound.

``samples/zephyr/mixed_c_cpp``
   One schema from nanopb C and nanopb-mcpp; a C module and a C++ module
   exchange messages in both directions.

Both run under twister with a console harness:

.. code-block:: console

   west twister -T modules/lib/nanopb-mcpp/samples/zephyr -p qemu_cortex_m3

Tests
*****

``tests/zephyr/runtime`` holds three ztest suites: the runtime
(``mcpp_runtime``: round trips of every field kind, bounds, decoding of
data over a bound, oneofs, maps, enum helpers, streams, 64-bit fields), the
interoperation with nanopb C (``mcpp_interop``) and the enum sizes
(``mcpp_enum_size``). Its twister variants cover both ``enum_size``
values, both member orders, ``CONFIG_NANOPB_NO_ERRMSG``,
``CONFIG_NANOPB_BUFFER_ONLY``, ``CONFIG_NANOPB_WITHOUT_64BIT``, all options
at once, and newlib instead of picolibc. They run on ``native_sim``,
``native_sim/native/64``, ``qemu_cortex_m3``, ``mps2/an521/cpu0``,
``qemu_x86`` and ``qemu_riscv32``, and build for ``nrf52840dk/nrf52840``,
``nrf5340dk/nrf5340/cpuapp``, ``hifive_unleashed/fu540/e51`` and
``intel_adl_crb``.

The repository's ``west.yml`` sets up a workspace with only Zephyr, nanopb
and the modules these platforms need:

.. code-block:: console

   west init -l nanopb_mcpp
   west update --narrow
   west twister -j 4 -T nanopb_mcpp/tests/zephyr -T nanopb_mcpp/samples/zephyr

CI also records the ROM and RAM use of the samples and fails a pull request
whose samples grow by more than 64 bytes and 1 % against the base branch
(``zephyr/scripts/compare_footprint.py``).
