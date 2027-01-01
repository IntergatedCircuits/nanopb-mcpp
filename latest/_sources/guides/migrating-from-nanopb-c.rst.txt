Migrating from nanopb C
=======================

nanopb-mcpp reads the same ``.proto`` and ``.options`` files as nanopb's
C generator and uses the same runtime, so a migration changes the generated
code and the code using it, not the schema or the wire format.

What stays
----------

- Options files and inline options, with the meaning nanopb gives them.
  Options that only affect C output are accepted and ignored; options that
  nanopb-mcpp cannot honour, such as callbacks (``type:FT_CALLBACK``) or
  ``no_unions``, stop the generator (:doc:`/reference/options`).
- Bounds and maximum encoded sizes: ``pkg::Msg::max_encoded_size`` equals
  nanopb's ``pkg_Msg_size``.
- The runtime: ``pb_encode.c``, ``pb_decode.c``, ``pb_common.c`` and their
  configuration macros.
- The wire format: a nanopb C peer and a nanopb-mcpp peer exchange
  messages of one schema.

What changes
------------

A message is still a struct with a member per field, but the flags, counts
and tags move into the member types, which check the bounds:

.. list-table::
   :header-rows: 1

   * - nanopb C
     - nanopb-mcpp
   * - ``pkg_Msg msg = pkg_Msg_init_zero;``
     - ``pkg::Msg msg;`` (every member starts empty), or ``pkg::Msg msg{.foo = 5};``
   * - ``pkg_Msg_init_default``
     - ``pkg::Msg{}``: proto3 has no custom defaults
   * - ``msg.has_foo = true; msg.foo = 5;``
     - ``msg.foo = 5;`` (``foo`` is a ``nanopb::optional<T>``)
   * - ``if (msg.has_foo)``, ``msg.foo``
     - ``if (msg.foo)``, ``*msg.foo``
   * - ``msg.items_count``, ``msg.items[i]``
     - ``msg.items.size()``, ``msg.items[i]``
   * - ``msg.items[msg.items_count++] = v;``
     - ``if (!msg.items.try_push_back(v)) { /* full */ }``
   * - ``strcpy(msg.name, "x")``
     - ``msg.name = "x";`` (checked at compile time) or
       ``msg.name.try_assign(s)`` (checked at run time)
   * - ``msg.data.size``, ``msg.data.bytes``
     - ``msg.data.size()``, ``msg.data.data()`` or ``std::span`` of
       ``msg.data``, ``msg.data.try_assign_range(span)``
   * - ``msg.which_state == pkg_Msg_idle_tag``, ``msg.state.idle``
     - ``msg.state.which() == pkg::Msg::State::Case::idle``,
       ``*msg.state.idle()``
   * - ``msg.which_state = pkg_Msg_idle_tag; msg.state.idle = x;``
     - ``msg.state.emplace_idle() = x;``
   * - ``pkg_Kind_KIND_IDLE``
     - ``pkg::Kind::IDLE`` (the prefix ``KIND_`` is dropped)
   * - ``pkg_Kind_name(k)`` (``enum_to_string``)
     - ``nanopb::enum_name(k)``
   * - ``memcpy(&a, &b, sizeof(a))``, ``memset(&m, 0, sizeof(m))``
     - ``a = b;``, ``m = {};``
   * - ``pb_encode(&s, pkg_Msg_fields, &msg)``
     - ``nanopb::encode(msg, buf)`` into a ``std::span<std::uint8_t>``,
       returning the encoded octets; ``nanopb::encode(msg, s)`` on your
       ``pb_ostream_t``
   * - ``pb_decode(&s, pkg_Msg_fields, &msg)``
     - ``nanopb::decode(in, msg)`` from a ``std::span<const std::uint8_t>``;
       ``nanopb::decode(s, msg)`` on your ``pb_istream_t``. After a failure
       ``msg`` is empty.
   * - ``pkg_Msg_size``
     - ``pkg::Msg::max_encoded_size``; ``nanopb::buffer_for<pkg::Msg>`` is a
       buffer of that size
   * - ``pb_get_encoded_size(&n, pkg_Msg_fields, &msg)``
     - ``nanopb::encoded_size(msg)``
   * - ``PB_GET_ERROR(&s)``
     - ``st.error().message()`` of the returned ``nanopb::status`` or
       ``nanopb::result``
   * - ``pkg_Msg_fields``
     - ``nanopb::MessageDescriptor<pkg::Msg>::fields()``

The full list of member types is in :doc:`/reference/generated-api`.

Migrating step by step
----------------------

Both kinds of generated code can live in one program, also for the same
schema: nanopb C's types are flattened C names (``pkg_Msg``), nanopb-mcpp's
are classes in namespaces (``pkg::Msg``), and the two never declare the same
name. Move one module at a time; between modules, exchange encoded messages.
See :doc:`mixed-projects`.

Memory
------

nanopb-mcpp's structs hold the same data as nanopb's structures, but each
member type is aligned as a unit, so a presence flag or a count cannot use
the padding before it (:doc:`/concepts/member-layout`). With the defaults,
``order=declared`` and ``enum_size=nanopb``, the evaluation measured about
0.5 % more RAM than nanopb C. ``order=aligned`` orders the members by
alignment and saves padding; ``enum_size=int`` makes every enum 4 bytes
(:doc:`enum-size`).

The layouts differ, so a C structure and a C++ struct cannot be converted by
copying memory: exchange messages by encoding them.
