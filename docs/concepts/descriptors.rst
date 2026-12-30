Descriptors
===========

nanopb's runtime knows nothing about the message types. For each type it
reads a descriptor, ``pb_msgdesc_t``:

- ``field_info``: an array of 32-bit words with, per field, the field
  number, the type (allocation, cardinality, wire type), the offset of the
  data, the offset of the count or presence flag relative to the data, the
  size of one item and the number of items. Each field takes one, two, four
  or eight words, depending on how large its numbers are;
- ``submsg_info``: the descriptors of the submessage types, in field order;
- the number of fields and the largest field number.

nanopb's C generator writes these as macros that the C compiler expands.
nanopb-mcpp writes, per message, a table of the fields with ``offsetof``
and ``sizeof`` expressions, and a ``constexpr`` function of the runtime
(``nanopb_mcpp/descriptor.hpp``) adds the offsets of the flag, count or tag
inside each member type and packs the table into ``field_info`` words, choosing the narrowest format for each field. Everything happens at
compile time: the descriptor is a ``constinit`` constant in flash, as in
nanopb C, and no code runs to build it.

Where descriptors live
----------------------

The descriptor of a message is a private static member of its struct,
defined in the generated source ``<name>.pb.cpp``. The header does not include the packing
code, so translation units that only use messages compile quickly. A
descriptor refers to the descriptors of submessages of other files through
``nanopb::MessageDescriptor<T>::fields()``, an address constant, so there
is no initialization order between files.

``nanopb::MessageDescriptor<T>`` is the template that nanopb's own
``--cpp-descriptors`` option specializes for C structures; nanopb-mcpp
specializes it for its structs, so code that looks up a descriptor by type
works with both. With it, nanopb's C functions can be used on a message
directly:

.. code-block:: cpp

   pb_ostream_t stream = pb_ostream_from_buffer(buf, sizeof(buf));
   pb_encode(&stream, nanopb::MessageDescriptor<example::v1::Reading>::fields(), &reading);

which is what ``nanopb::encode(reading, stream)`` does, with a
``nanopb::status`` in place of the ``bool`` and ``PB_GET_ERROR()``. Use the
runtime's functions where possible: ``nanopb::decode()`` also leaves an empty
message after a failure and keeps one entry per map key, which a plain
``pb_decode()`` does not.

Checks
------

- The tests compare, for the same schema, the descriptors of nanopb
  C and of nanopb-mcpp field by field with nanopb's own field iterator:
  numbers, types, sizes and counts. The offsets differ, as the layouts do
  (:doc:`member-layout`).
- ``pb_msgdesc_t`` is initialized with designated initializers, so a change
  of its members in a new nanopb release fails to compile instead of
  misbehaving.
- The runtime checks ``PB_PROTO_HEADER_VERSION`` at compile time.
- The name of the descriptor member contains the nanopb configuration,
  so that code built with another configuration fails to link.
