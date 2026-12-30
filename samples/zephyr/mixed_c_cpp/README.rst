.. _nanopb_mcpp_sample_mixed_c_cpp:

nanopb_mcpp: nanopb C and C++ in one application
################################################

Overview
********

One schema, ``src/mixed/v1/telemetry.proto`` with its ``.options`` file, is
generated twice: by ``zephyr_nanopb_sources()`` into nanopb's C structures
for ``src/sensor_c.c``, and by ``zephyr_nanopb_mcpp_sources()`` into C++
structs for ``src/main.cpp``. The C module encodes a record that the C++
module decodes, and the C++ module encodes one that the C module decodes.
``main.cpp`` includes both generated headers in one translation unit and
checks at compile time that both generators compute the same maximum
encoded size.

Building and running
********************

.. code-block:: console

   west build -b qemu_cortex_m3 samples/zephyr/mixed_c_cpp -t run

Sample output
*************

.. code-block:: console

   C -> C++: ok (34 octets)
   C++ -> C: ok (34 octets)
   sizeof C 64, C++ 72
   PASS
