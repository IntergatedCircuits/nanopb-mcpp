Member layout
=============

nanopb reads and writes a message through offsets that the descriptor gives
for each field. Any standard-layout type works, if it keeps nanopb's rules
for the parts of a field:

- a presence flag (``bool``) directly before the value of a field with
  presence: ``nanopb::optional<T>`` is a ``bool`` before ``T``;
- a count (``pb_size_t``) directly before the items of a repeated or map
  field: ``nanopb::inplace_vector<T, N>`` is a count before ``T[N]``;
- a tag (``pb_size_t``) directly before the union of a ``oneof``: the
  generated oneof class holds the case and then the union;
- strings as ``char[N + 1]`` (``nanopb::inplace_string<N>``), bytes as
  ``{pb_size_t size; pb_byte_t bytes[N];}`` (``PB_BYTES_ARRAY_T``, which
  ``nanopb::inplace_bytes<N>``, an ``inplace_vector`` of octets, matches).

"Directly before" means within the few bits of offset that the descriptor
format holds for them. The flags, counts and tags are private members of the
member types, so the struct cannot become inconsistent through them.

Not nanopb C's layout
---------------------

Each member type is aligned as a unit. nanopb C stores ``bool has_x;`` and
``pb_size_t x_count;`` as members of their own, which can sit in the padding
after the member before them; a ``nanopb::optional<T>`` or
``nanopb::inplace_vector<T, N>`` cannot share padding with its neighbour. A
message is therefore not laid out as nanopb C's structure of the same
schema, and its size can differ by a few bytes. C and C++ code exchange
messages by encoding and decoding them (:doc:`/guides/mixed-projects`).

Member order
------------

Public members make the member order part of the API: designated
initializers must name the members in declaration order. The generator
parameter ``order`` chooses it:

``order=declared`` (default)
   The members are in the order of the ``.proto`` file, by field number as
   nanopb orders a C structure. Designated initializers read like the
   ``.proto`` file.

``order=aligned``
   The members are ordered by descending alignment, which saves the padding
   between them. Designated initializers must follow the generated order,
   which the header shows; a wrong order fails to compile.

nanopb does not depend on the order: the descriptor lists the fields by
number, wherever they are in memory, and the wire format is the same with
both. The evaluation that preceded the native API measured the 30 synthetic
message types of the benchmark, in declared order with nanopb's enum sizes,
at about 0.5 % above nanopb C's 5344 bytes; the benchmark is to confirm the
figure (:doc:`/performance`).

The layout is not a stable binary interface. Do not share message objects
in binary form between programs built with different versions or
parameters; share the encoded form.

Enum size
---------

With ``enum_size=nanopb`` (the default) an enum takes the size nanopb's
options give it, or the smallest integer type that holds its values, which
is the size nanopb's C enum has with the short enums of the ARM EABI. With
``enum_size=int`` every enum has the 4-byte base ``int``: it holds every
value a newer revision of the schema may send, and costs 3 bytes per item of
a repeated enum field. See :doc:`/guides/enum-size`.
