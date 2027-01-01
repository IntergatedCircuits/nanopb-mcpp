.. _enum-size-guide:

Enum size guide
###############

The size of an enum decides how much RAM a message takes and which values a
receiver can decode. This page explains how C compilers size enums, what
nanopb does with values that do not fit, how nanopb_mcpp's ``enum_size``
parameter and nanopb's ``enum_intsize`` option choose the size, and the
schema rules that follow.

Short enums
***********

C leaves the size of an enum to the compiler. The ARM EABI for bare-metal
targets, which GCC and Clang follow for ``arm-none-eabi`` and Zephyr's
``arm-zephyr-eabi`` toolchain, sizes an enum by its values, as GCC does on
other targets with ``-fshort-enums``:

.. list-table::
   :header-rows: 1

   * - Values of the enum
     - Size with short enums
     - Size on x86, RISC-V, Linux ARM
   * - 0 to 255
     - 1 byte
     - 4 bytes
   * - −128 to 127
     - 1 byte
     - 4 bytes
   * - 0 to 65535, or −32768 to 32767
     - 2 bytes
     - 4 bytes
   * - wider
     - 4 bytes
     - 4 bytes

So nanopb's C structures for one schema differ between a Cortex-M firmware
and a Linux host. The wire format is the same.

How nanopb decodes an enum
**************************

nanopb stores a received enum value in a field of the enum's size, and
rejects the whole message ("integer too large") when the value does not fit.
proto3 requires a receiver to keep enum values it does not know, so that a
newer revision of the schema can add values. That works only while the new
values fit the old receiver's enum:

.. list-table:: A receiver built before the values were added
   :header-rows: 1

   * - Received value
     - 1-byte enum
     - 4-byte enum
   * - 200
     - decoded and kept
     - decoded and kept
   * - 300
     - **message rejected**
     - decoded and kept
   * - −1
     - **message rejected**
     - **message rejected**

A negative value fails even with 4-byte enums: when an enum has no negative
values, nanopb decodes it as unsigned, and a negative varint does not fit 32
bits.

Adding a value above 255 also changes the size of the enum, and with it the
layout of every structure that contains it, which matters for data kept in
binary form between separately built images (retained RAM, bootloader and
application).

The ``enum_size`` parameter
***************************

nanopb_mcpp always gives an enum a fixed base type, so its size does not
depend on the compiler. The generator parameter ``enum_size`` chooses it for
all enums of a run (``ENUM_SIZE`` and ``NANOPB_MCPP_ENUM_SIZE`` in CMake,
``CONFIG_NANOPB_MCPP_ENUM_SIZE_*`` in Zephyr):

``nanopb`` (default)
   An enum with nanopb's ``enum_intsize`` option (``IS_8``, ``IS_16``,
   ``IS_32``, ``IS_64``, set per enum or inherited in the ``.options`` file)
   gets a base of that width; an enum without it the smallest base that
   holds its values, the size of nanopb's C enum with short enums. The base
   is signed when the enum has negative values. Values that do not fit the
   ``enum_intsize`` stop the generator. This takes the least RAM, and the C
   and C++ structures of an ARM firmware use the same enum sizes, so C and
   C++ receivers accept and reject the same values; a receiver rejects
   values that do not fit.

``int``
   Every enum has the base ``int``, as Google's generator declares it. It
   holds every value a newer revision may send, so ``ENUM_SIZE_KEPT`` does
   not concern C++ receivers. A repeated enum field takes 4 bytes per item.

A received value that fits the storage but has no name in the schema is
kept with either setting; ``nanopb::enum_is_defined()`` is ``false`` for it
and ``nanopb::enum_name()`` returns an empty view.

The Zephyr test suite ``mcpp_enum_size`` checks both: with ``int`` a
value of 300 is kept; with ``nanopb`` a 1-byte enum rejects it, and on ARM
the C and C++ enums have the same size.

Choosing
********

- If a receiver uses nanopb C on ARM, or C++ with ``enum_size=nanopb`` (the
  default), set ``enum_intsize: IS_32`` on every enum that may grow beyond
  255 values or its current range before the first release that peers
  depend on. The option costs 3 bytes per repeated item and nothing on the
  wire.
- If all receivers are C++ code generated with ``enum_size=int``, nothing
  more is needed.
- Never give an enum a negative value after it has shipped.

Schema rules
************

The rule checker (``nanopb-mcpp-check``) enforces the consequences:

``ENUM_NO_NEGATIVE`` (lint, error)
   No enum has a negative value: a receiver built before the value was added
   rejects every message that carries it.

``ENUM_INTSIZE_FITS`` (lint, error)
   The values of an enum fit its ``enum_intsize``.

``ENUM_SIZE_KEPT`` (breaking, error)
   The storage size of an existing enum is unchanged, under the configured
   target assumptions (short enums, ``enum_size``), so that an older peer can
   store every new value. The fix is a new enum type with
   ``enum_intsize: IS_32`` and a new field number.

``ENUM_INTSIZE_KEPT`` (breaking, error)
   The ``enum_intsize`` of an existing enum is unchanged.
