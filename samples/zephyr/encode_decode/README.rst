.. _nanopb_mcpp_sample_encode_decode:

nanopb-mcpp: encode and decode
##############################

Overview
********

The sample builds a ``Status`` struct that nanopb-mcpp generates from
``src/sample/v1/status.proto`` with designated initializers, encodes it with
``nanopb::encode()`` into a ``nanopb::buffer_for<Status>`` of
``Status::max_encoded_size`` octets, decodes it into a second message with
``nanopb::decode()`` and prints both. It also shows that
``inplace_string::try_assign()`` refuses a value longer than the bound from
``status.options`` and keeps the old value; a string literal over the bound
would not compile.

Building and running
********************

.. code-block:: console

   west build -b qemu_cortex_m3 samples/zephyr/encode_decode -t run

Sample output
*************

.. code-block:: console

   original: mode=MODE_RUNNING name=pump-3 temperatures=21,-4, uptime=3600 message=all good
   set_name too long: refused, name still pump-3
   encoded 27 of at most 82 octets: 08 02 12 06 70 75 6d 70 2d 33 ...
   decoded: mode=MODE_RUNNING name=pump-3 temperatures=21,-4, uptime=3600 message=all good
   done
