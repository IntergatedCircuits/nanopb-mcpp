Migrating from Google's protobuf C++
====================================

nanopb-mcpp does not follow the protobuf C++ API, and there is no
compatibility layer: code written against the classes of the protobuf C++
generator does not compile against nanopb-mcpp's structs. The schema and the
wire format stay; the code that builds, reads, encodes and decodes messages
is rewritten. The API was made native on purpose: code that compiled against
both APIs did not behave the same, because the protobuf API assumes storage
that grows on the heap.

This page goes through a migration. The table :ref:`coming-from-protobuf`
maps each protobuf call to its replacement.

1. Restrict the schema
----------------------

- Only ``syntax = "proto3"`` is accepted, with ``optional``. Convert proto2
  files or keep them on the protobuf side.
- Recursive messages cannot be stored statically.
- Remove ``service`` definitions from what you generate, or ignore them:
  no RPC code is generated.

2. Add bounds
-------------

Run the generator; it names every string, bytes, repeated and map field
without a bound. Put the bounds into ``<name>.options`` files
(:doc:`/concepts/bounds`). Choose them from the data, not from the type: a
bound is the largest value the interface allows, and peers reject larger
ones. Look at ``sizeof`` of the messages afterwards: every message holds its
bounded storage inline, wherever it lives.

3. Change the build
-------------------

Replace ``protobuf_generate()`` or ``protoc --cpp_out`` with
``nanopb_mcpp_generate()`` (:doc:`/getting-started/cmake`), and the
include ``"foo.pb.h"`` with ``"foo.pb.hpp"``. Link ``nanopb_mcpp::runtime``
instead of ``protobuf::libprotobuf``. Namespaces stay: the package
``example.v1`` gives ``example::v1``, and nested messages and enums are
nested types (``Reading::Kind``).

4. Rewrite building messages
----------------------------

Setters become member assignments, designated initializers or ``try_...``
calls. A constant over its bound fails to compile; a run-time value can fail,
and the result says so:

.. list-table::
   :header-rows: 1
   :widths: 45 55

   * - Protobuf C++
     - nanopb-mcpp
   * - ``r.set_kind(Reading::KIND_TEMPERATURE);``
     - ``r.kind = Reading::Kind::TEMPERATURE;``
   * - ``r.set_unit("degC");``
     - ``r.unit = "degC";`` (checked at compile time)
   * - ``r.set_unit(s);``
     - ``if (!r.unit.try_assign(s)) { /* too long, or a NUL */ }``
   * - ``r.add_history(20);``
     - ``if (!r.history.try_push_back(20)) { /* full */ }``
   * - ``r.add_points()->set_x(1);``
     - ``if (auto* p = r.points.try_emplace_back()) p->x = 1;``
   * - ``r.set_offset(-3);``, ``r.clear_offset();``
     - ``r.offset = -3;``, ``r.offset.reset();``
   * - ``r.mutable_location()->set_x(1);``
     - ``r.location.emplace().x = 1;``
   * - ``r.set_sensor_id(17);``
     - ``r.source.emplace_sensor_id() = 17;``
   * - ``(*r.mutable_labels())["room"] = 4;``
     - ``if (auto* v = r.labels.try_emplace("room")) *v = 4;``
   * - ``r.Clear();``, ``a.CopyFrom(b);``, ``a.Swap(&b);``
     - ``r = {};``, ``a = b;``, ``std::swap(a, b);``

A whole message can be built in one expression:

.. literalinclude:: ../../examples/cmake/main.cpp
   :language: cpp
   :start-after: // [build]
   :end-before: // [build]
   :dedent: 4

Where a ``try_...`` call fails, decide what the code does: drop the value,
report an error, or raise the bound. The results are ``[[nodiscard]]``, so
the compiler lists every call to look at.

5. Rewrite reading messages
---------------------------

Getters become member reads. Strings read as ``std::string_view``, a view of
the message: code that stored a ``const std::string&`` copies the characters
or keeps the message alive.

.. list-table::
   :header-rows: 1
   :widths: 45 55

   * - Protobuf C++
     - nanopb-mcpp
   * - ``const std::string& u = r.unit();``
     - ``std::string_view u = r.unit;``
   * - ``r.history_size()``, ``r.history(i)``
     - ``r.history.size()``, ``r.history[i]`` (asserted)
   * - ``for (auto h : r.history())``
     - ``for (auto h : r.history)``
   * - ``r.has_offset()``, ``r.offset()``
     - ``r.offset.has_value()``, ``*r.offset`` (asserted),
       ``r.offset.value_or(0)``
   * - ``r.has_location()``, ``r.location().x()``
     - ``if (r.location)``, ``r.location->x``
   * - ``switch (r.source_case())``, ``r.sensor_id()``
     - ``switch (r.source.which())``, ``*r.source.sensor_id()``
   * - ``r.labels().at("room")``
     - ``if (auto* v = r.labels.find("room"))``; there is no ``at()``
   * - ``Reading::Kind_Name(k)``, ``Reading::Kind_Parse(s, &k)``
     - ``nanopb::enum_name(k)``, ``nanopb::enum_cast<Reading::Kind>(s)``
   * - ``Reading::Kind_IsValid(n)``
     - ``nanopb::enum_cast<Reading::Kind>(n).has_value()``
   * - ``Reading::kUnitFieldNumber``
     - ``Reading::field_number::unit``

``operator[]``, ``*`` and ``->`` are unchecked, as in the standard library.
Define ``NANOPB_MCPP_ASSERT()`` in debug builds to catch an index out of
range or an empty optional (:doc:`/reference/runtime-api`).

6. Rewrite encoding and decoding
--------------------------------

``SerializeToArray()``, ``ParseFromArray()`` and their relatives become the
free functions ``nanopb::encode()`` and ``nanopb::decode()``, which return
the encoded octets or nanopb's error message:

.. literalinclude:: ../../examples/cmake/main.cpp
   :language: cpp
   :start-after: // [encode]
   :end-before: // [encode]
   :dedent: 4

.. literalinclude:: ../../examples/cmake/main.cpp
   :language: cpp
   :start-after: // [decode]
   :end-before: // [decode]
   :dedent: 4

- ``SerializeToString()`` has no counterpart: encode into a
  ``nanopb::buffer_for<M>``, which holds ``M::max_encoded_size`` octets, or
  into a ``std::span<std::uint8_t>`` of your own.
- ``ByteSizeLong()`` becomes ``nanopb::encoded_size(r)``, a
  ``nanopb::result<std::size_t>``.
- ``SerializeToZeroCopyStream()`` becomes ``nanopb::encode(r, sink)``, with
  any callable taking a ``std::span<const std::uint8_t>`` and returning
  ``bool``, or ``nanopb::encode(r, stream)`` with a ``pb_ostream_t``.
- ``ParseFromString()`` has no counterpart: ``nanopb::decode()`` takes the
  octets as ``std::span<const std::uint8_t>``. Keep received data in
  ``std::uint8_t`` buffers, or ``reinterpret_cast`` the pointer of ``char``
  data.
- A failed decode leaves the message equal to ``M{}``, never half filled.

7. What has no counterpart
--------------------------

- ``DebugString()``, ``ShortDebugString()``, the text format and JSON.
- Reflection, descriptors, ``GetMetadata()``, arenas, ``default_instance()``
  (use ``M{}``, which is ``constexpr``).
- Unknown fields: they are dropped while decoding, so a relay loses them.
- Messages over a bound: the decoder rejects the whole message instead of
  growing.

The remaining differences come from nanopb's encoder and decoder and are
listed in :ref:`nanopb-behaviour`.

8. Check
--------

Test the migrated code with data from your existing peers: decode their
messages, encode yours and let them decode it. The repository's interop
tests do the same between nanopb-mcpp, nanopb C and Google's protobuf for its
test schemas. Pay attention to data near the bounds and to enum values a
newer peer may send (:doc:`enum-size`).
