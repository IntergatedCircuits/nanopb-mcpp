Getting started with Zephyr
###########################

This page takes a Zephyr application from nothing to a message encoded and
decoded on ``qemu_cortex_m3``. The :ref:`zephyr-guide` has the details.

1. Add the module to the workspace
**********************************

In your application's ``west.yml``, next to Zephyr (which must import its
``nanopb`` module):

.. code-block:: yaml

   - name: nanopb-mcpp
     url: https://github.com/IntergatedCircuits/nanopb-mcpp
     revision: v0.1.0
     path: modules/lib/nanopb-mcpp

.. code-block:: console

   west update
   west packages pip --install

2. Write a schema and its bounds
********************************

The application is the repository's ``samples/zephyr/encode_decode``.
``src/sample/v1/status.proto``:

.. literalinclude:: ../../samples/zephyr/encode_decode/src/sample/v1/status.proto
   :language: proto
   :lines: 2-

nanopb stores every field in place, so strings, bytes, repeated and map
fields need a bound, in ``src/sample/v1/status.options``:

.. literalinclude:: ../../samples/zephyr/encode_decode/src/sample/v1/status.options
   :language: text
   :lines: 2-

3. Enable the module and generate the code
******************************************

``prj.conf``:

.. literalinclude:: ../../samples/zephyr/encode_decode/prj.conf
   :language: kconfig
   :lines: 2-

``CMakeLists.txt``:

.. literalinclude:: ../../samples/zephyr/encode_decode/CMakeLists.txt
   :language: cmake
   :lines: 3-

4. Use the generated struct
***************************

``src/main.cpp`` builds a ``Status`` with designated initializers, shows
that ``try_assign()`` refuses a name over its bound, encodes the message
into a ``nanopb::buffer_for<Status>``, decodes it and prints both:

.. literalinclude:: ../../samples/zephyr/encode_decode/src/main.cpp
   :language: cpp
   :lines: 2-

The unchecked operations of the runtime (``operator[]``, ``*`` of an empty
``nanopb::optional``, ...) are checked with ``__ASSERT_NO_MSG`` when
``CONFIG_ASSERT`` is enabled (:ref:`zephyr-guide`).

5. Build and run
****************

.. code-block:: console

   west build -b qemu_cortex_m3 -t run

To build the sample in the module instead of a copy:
``west build -b qemu_cortex_m3 -t run modules/lib/nanopb-mcpp/samples/zephyr/encode_decode``.
