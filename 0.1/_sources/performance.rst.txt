Performance
===========

nanopb-mcpp encodes and decodes with nanopb's runtime, so its cost is
nanopb's cost plus what the C++ layer adds: the struct layout, the inline
templates and the shared runtime functions. The benchmark in ``bench/``
measures that difference on a microcontroller, against nanopb C built from
the same schema, and CI enforces budgets on it.

Method
------

- **Target**: Arm Cortex-M33 (``-mcpu=cortex-m33 -mfloat-abi=hard``), Zephyr
  SDK GCC 14.3 with picolibc, ``-Os -ffunction-sections -fdata-sections``,
  linked with ``--gc-sections``. C++ with ``-std=c++20 -fno-exceptions
  -fno-rtti``.
- **Run**: QEMU ``mps2-an505`` with ``-icount shift=0``, which advances the
  clock by one tick per instruction, so instruction counts are exact and
  reproducible. They are instructions, not cycles: flash wait states and
  pipeline effects are not modelled.
- **Libraries**: nanopb C (the reference) and three variants of
  nanopb-mcpp: ``mcpp`` with the defaults (``enum_size=nanopb``,
  ``order=declared``), ``mcpp_int_enums`` with ``enum_size=int`` and
  ``mcpp_aligned`` with ``order=aligned``. Both generators use the same nanopb checkout. EmbeddedProto can be added
  with ``--with-embeddedproto``; it is fetched at run time and never
  committed, as it is under GPLv3.
- **Message sets**: ``telemetry``, 12 hand-written messages of a device
  interface (``bench/proto/telemetry.proto``), and ``synthetic``, 30
  generated messages with a fixed seed (``bench/gen_synthetic.py``), the set
  of the evaluation that preceded the project.
- **Vectors**: each message is filled by Google's Python protobuf within the
  bounds and serialized. The harness decodes the vector, encodes the message
  again and compares the bytes.
- **Flash**: the image's flash minus that of an image with the same harness
  and vectors and no library, so it holds the runtime, the generated code
  and tables, and the call sites. Fixed and per-message costs are a
  least-squares fit over images with 1 to all messages.
- **RAM**: the static message objects of all messages.
- **Stack**: the deepest stack of one decode or encode call, measured with a
  painted window below the caller's stack pointer.

Running it
----------

.. code-block:: sh

   python bench/run_bench.py --build build/bench \
       --nanopb /path/to/nanopb \
       --toolchain ~/zephyr-sdk-1.0.1/gnu/arm-zephyr-eabi/bin/arm-zephyr-eabi-
   python bench/summarize.py build/bench/results            # Markdown tables
   python bench/check_budgets.py build/bench/results        # exit 1 on a violation

``--runtime-include`` and ``--runtime-source`` build the nanopb-mcpp
variants with another runtime, to compare a change of the runtime before
committing it.

Budgets
-------

``bench/check_budgets.py`` checks each message set against nanopb C:

- **Flash**: the library's flash with all messages and its per-message
  cost at most 5 % above nanopb C's.
- **Instructions**: per message, decoding and encoding each at most 5 %
  above nanopb C, or at most 32 instructions above for the smallest
  messages (an empty message takes 141 instructions to decode, so 5 % would
  be less than the cost of one function call); the sum over all messages at
  most 5 % above.
- **RAM**: with the default generator parameters at most 5 % above nanopb
  C's. The RAM of ``enum_size=int`` depends on how many enum fields a
  schema has, and is reported but not budgeted.
- Every round trip reproduces the vector.

The benchmark workflow runs on pull requests and on ``main``, fails when a
budget is exceeded, and publishes the results of ``main`` with this
documentation.

Latest results of ``main``
--------------------------

.. include:: _generated/bench-latest.inc

Measured results
----------------

Measured with the native API on 2026-12-21 with nanopb 0.4.9 (the Zephyr
module's) and the GCC of the Zephyr SDK 1.0.1. All round trips reproduce the
vectors.

.. list-table:: synthetic, 30 messages: library flash, RAM and instructions
   :header-rows: 1

   * - Library
     - Flash
     - Fixed + per message (fit)
     - RAM
     - Decode, all messages
     - Encode, all messages
   * - nanopb C
     - 9554
     - 6974 + 85.6
     - 5344
     - 292831
     - 326197
   * - nanopb-mcpp, defaults (``enum_size=nanopb``, ``order=declared``)
     - 9547 (−0.1 %)
     - 7184 + 78.8
     - 5384 (+0.7 %)
     - 293051 (+0.1 %)
     - 326461 (+0.1 %)
   * - nanopb-mcpp, ``enum_size=int``
     - 9555 (0.0 %)
     - 7183 + 79.0
     - 5680 (+6.3 %)
     - 293209 (+0.1 %)
     - 326657 (+0.1 %)
   * - nanopb-mcpp, ``order=aligned``
     - 9567 (+0.1 %)
     - 7180 + 79.5
     - 5068 (−5.2 %)
     - 293422 (+0.2 %)
     - 326623 (+0.1 %)

.. list-table:: telemetry, 12 messages: library flash, RAM and instructions
   :header-rows: 1

   * - Library
     - Flash
     - Fixed + per message (fit)
     - RAM
     - Decode, all messages
     - Encode, all messages
   * - nanopb C
     - 8466
     - 6992 + 121.1
     - 737
     - 44820
     - 44982
   * - nanopb-mcpp, defaults (``enum_size=nanopb``, ``order=declared``)
     - 8647 (+2.1 %)
     - 7182 + 120.4
     - 741 (+0.5 %)
     - 45028 (+0.5 %)
     - 45218 (+0.5 %)
   * - nanopb-mcpp, ``enum_size=int``
     - 8647 (+2.1 %)
     - 7182 + 120.4
     - 761 (+3.3 %)
     - 45124 (+0.7 %)
     - 45242 (+0.6 %)
   * - nanopb-mcpp, ``order=aligned``
     - 8647 (+2.1 %)
     - 7182 + 120.4
     - 741 (+0.5 %)
     - 45286 (+1.0 %)
     - 45281 (+0.7 %)

The deepest stack is 24 bytes deeper for decoding and 32 bytes deeper for
encoding than nanopb C's, the frames of the free functions and the runtime
functions between the caller and ``pb_decode()``/``pb_encode()``.

Reading the results
-------------------

- **Flash** per message type is below nanopb C's, because each field takes
  the narrowest descriptor format. The runtime adds a fixed part of about
  190 bytes, the shared encode and decode functions with their error
  reporting and the clearing of a message after a failed decode, so a small
  schema takes more flash in total (+2.1 % with 12 messages) and a larger one less (−0.1 % with 30).
- **RAM** with the defaults is 0.5 to 0.75 % above nanopb C's: flags, counts
  and oneof cases are inside the member types, which are aligned as units,
  so they cannot use the padding after the member before them as nanopb C's
  separate members can (:doc:`/concepts/member-layout`). This cost is accepted for designated
  initializers in the order of the ``.proto`` file. ``order=aligned`` saves
  the padding between members and is 5 % below nanopb C on the synthetic
  set. ``enum_size=int`` adds 3 bytes per enum field and per item of a
  repeated enum field (``StateChange`` holds 6 states in 24 bytes instead
  of 6): 3 to 6 % above nanopb C.
- **Instructions** are within 0.5 % of nanopb C over all messages with the
  defaults. A single call costs about 20 instructions more, the free
  function and the runtime function between the caller and nanopb.

EmbeddedProto
-------------

Measured in the same run with ``--with-embeddedproto`` (EmbeddedProto 4.0.0):

.. list-table:: EmbeddedProto against nanopb-mcpp (previous, protobuf-style API, ``enum_size=int``, ``order=aligned``; not measured again)
   :header-rows: 1

   * - Set
     - Flash, nanopb-mcpp
     - Flash, EmbeddedProto
     - RAM, nanopb-mcpp
     - RAM, EmbeddedProto
     - Decode + encode instructions, nanopb-mcpp
     - Decode + encode instructions, EmbeddedProto
   * - telemetry (12)
     - 8603
     - 10994
     - 757
     - 1192
     - 90306
     - 42564
   * - synthetic (30)
     - 9539
     - 27064
     - 5352
     - 7908
     - 620147
     - 341951

EmbeddedProto generates the encoding code per message type: about 840
bytes per type against about 80--130 for nanopb-mcpp's tables, with a
small fixed part. Below three or four message types it takes less flash;
above, nanopb-mcpp does. EmbeddedProto needs about half the instructions
and less stack. Its round trip of an empty message fails in the harness,
and it encodes some synthetic messages in another field order (same
content).

Comparison with the evaluation
------------------------------

The evaluation that preceded the project measured its prototype on the
synthetic set with the same method: flash 9474 bytes, RAM 5420 bytes with
``enum_size=int`` and 5068 bytes with ``enum_size=nanopb``, instructions
within 0.6 % of nanopb C. The previous API of nanopb-mcpp took 65 bytes
more flash, for the runtime functions that report the encoded size and
nanopb's error message, and less RAM (5352 and 5016 bytes) since it stored
the presence flags next to their fields instead of in a wrapper. The native
API stores them in a wrapper again (``nanopb::optional<T>``), as the
evaluation's prototype did.
