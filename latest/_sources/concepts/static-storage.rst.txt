Static storage, and why there is no heap
========================================

A generated message holds all its fields in itself: strings as character
arrays, repeated fields as arrays with a count, submessages inline, a
``oneof`` as a union with a tag. The member types show it:
``nanopb::inplace_string<7>``, ``nanopb::inplace_vector<std::uint32_t, 8>``.
``sizeof`` of a message is its whole memory use, fixed at compile time and
visible to the code, and it can live wherever an object can: in static
storage, on the stack, in a memory pool, in a queue item.

Why not the heap
----------------

The protobuf C++ API grows strings and repeated fields on the heap. On a
small device that brings what such systems usually avoid:

- memory use that depends on the data received, and is known only at run
  time;
- fragmentation of a small heap over a long run time;
- allocation failures in the middle of decoding, which need exceptions or
  error paths in every setter;
- non-deterministic timing of ``malloc()``.

The evaluation that preceded the project measured a heap-based C++ layer
over nanopb at three to four times the flash of nanopb C, with heap use and
a deeper stack. With static storage, flash and RAM stay within a few percent
of nanopb C (see :doc:`/performance`).

No exceptions, no RTTI
----------------------

The runtime and the generated code compile with ``-fno-exceptions`` and
``-fno-rtti``. Every function is ``noexcept``. Operations that can fail on a
bound are named ``try_...`` and return ``bool`` or a pointer;
``nanopb::encode()`` and ``nanopb::decode()`` return a ``nanopb::status`` or
``nanopb::result`` with nanopb's error message. All of them are
``[[nodiscard]]``.

Properties of a message
-----------------------

- an aggregate struct with public members, without base class, virtual
  functions or user-declared constructors;
- standard-layout and trivially copyable (checked with ``static_assert`` in
  the generated source);
- every member starts empty, so ``Reading r;`` equals ``Reading{}``, and a
  message in static storage is constant-initialized (``constinit`` works)
  and needs no static constructor;
- ``Reading{}`` is a ``constexpr`` value; there is no default instance.

The zero value of every field is the protobuf default: proto3 has no custom
defaults.

What follows from it
--------------------

- Every variable-size field needs a bound (:doc:`bounds`).
- Large messages are large objects. A message with a ``max_count: 50``
  repeated field of 100-byte submessages takes 5 kB wherever it is, also on
  the stack: prefer static storage or a pool for large messages, and look at
  ``sizeof``.
- Copying, clearing, swapping and comparing are struct operations
  (``a = b``, ``r = {}``, ``std::swap(a, b)``, ``a == b``), and each costs
  ``sizeof`` the message, however little it holds. ``std::swap()`` needs a
  temporary of that size on the stack. Pass messages by reference.
- ``nanopb::decode()`` writes into a message the caller provides, rather
  than returning one by value on the stack.
- There is no ``std::string`` interface; strings read as
  ``std::string_view``, bytes as ``std::span<const std::uint8_t>``.
