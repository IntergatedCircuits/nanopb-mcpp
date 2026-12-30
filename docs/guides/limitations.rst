Limitations and FAQ
===================

Limitations
-----------

proto3 only
   proto2 files and protobuf editions are rejected with an error naming the
   file. proto3 ``optional`` is supported.

Every variable-size field needs a bound
   Fields that nanopb C would turn into callbacks or heap pointers are not
   supported (:doc:`/concepts/bounds`).

Unknown fields are dropped
   nanopb skips fields it does not know while decoding. A message from a
   newer peer, decoded and encoded again, loses the new fields. Forward
   such messages in their encoded form if they must stay complete.

Map lookup is linear
   ``nanopb::inplace_map`` stores entries in an array, as nanopb does, and
   searches it from the start. The bound keeps maps small; for maps with
   hundreds of entries, consider a repeated message with a key field and
   your own index. The entries keep the order of insertion.

No reflection
   There are no run-time descriptors of the schema, no ``DebugString()``,
   no text format and no JSON. ``nanopb::enum_name()`` and
   ``nanopb::enum_cast()`` work on enum value names, from ``constexpr``
   tables in the generated header.

No source compatibility with Google's protobuf
   The generated API is native to C++20 and does not follow the protobuf
   C++ API; there is no compatibility layer
   (:doc:`migrating-from-protobuf`).

No shared objects with nanopb C
   A message has the layout of its member types, not that of nanopb C's
   structure (:doc:`/concepts/member-layout`). C and C++ code exchange
   messages by encoding them (:doc:`mixed-projects`).

No RPC code
   ``service`` definitions are ignored.

Fixed storage
   A message takes its maximum size in memory, whatever it holds, and a
   copy copies all of it.

nanopb's behaviour
   The encoder and decoder are nanopb's, and some of their behaviour differs
   from Google's protobuf: input over a bound rejects the whole message,
   ``fixed_length`` fields are always encoded, varints too wide for their
   type are rejected. :ref:`nanopb-behaviour` lists every difference.

Interoperation with nanopb C peers
----------------------------------

The wire format is the same, and both sides use nanopb's decoder, so the
rules for peers are nanopb's:

- Keep the bounds of existing fields: a decoder rejects a field longer than
  its own bound.
- Keep the storage size of enums: nanopb stores a received enum value in a
  field of the enum's size and rejects a value that does not fit. A nanopb C
  peer on ARM uses 1-byte enums for small value ranges (short enums); adding
  a value of 256 to such an enum makes old peers reject messages carrying
  it. See :doc:`enum-size`.
- Do not use negative enum values: nanopb decodes an enum without negative
  values as unsigned, so a receiver built before a negative value was added
  rejects every message that carries it.
- Size receive buffers with ``max_encoded_size`` (``nanopb::buffer_for``)
  of the newest revision.

The rule checker ``nanopb-mcpp-check`` finds violations of these rules
between two revisions of a schema (:doc:`/checker/index`).

FAQ
---

Is nanopb-mcpp part of nanopb?
   No. It is an independent project that uses nanopb. Report problems with
   the generated C++ code to nanopb-mcpp.

Can I use it with nanopb C in one program?
   Yes, also for the same schema; the names never collide
   (:doc:`mixed-projects`).

Why does ``try_assign()`` return ``bool``?
   Because the value may exceed the bound. The result is ``[[nodiscard]]``:
   code that ignores it warns.

Why ``std::string_view`` and not ``const std::string&``?
   A ``std::string`` would need the heap. An ``inplace_string`` converts to a
   ``std::string_view`` of its characters, which shows later changes and
   must not outlive the message.

What do ``operator[]`` and ``*`` check?
   Nothing by default, as in the standard library. They call
   ``NANOPB_MCPP_ASSERT()``, which a build can define to trap
   (:doc:`/reference/runtime-api`); Zephyr maps it to ``__ASSERT_NO_MSG``.

Does the generated code throw?
   No. It and the runtime compile with ``-fno-exceptions -fno-rtti``, and
   every function is ``noexcept``.

Can a message be used before ``main()``?
   Yes. A message in static storage is constant-initialized, and the
   descriptors are constants.

Is the runtime thread-safe?
   It has no state. Different messages can be encoded and decoded in
   different threads at the same time; one message needs the usual
   synchronization.

Which licence applies to the generated code?
   Yours. The licence of nanopb-mcpp does not extend to the code it
   generates. The generated code includes nanopb's headers and links to
   nanopb-mcpp's runtime, both under the zlib licence.
