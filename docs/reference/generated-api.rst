Generated API reference
=======================

For each ``<path>/<name>.proto`` the generator writes ``<path>/<name>.pb.hpp``
and ``<path>/<name>.pb.cpp``. A message becomes a plain struct whose public
members have types that show their bounds; encoding and decoding are free
functions of the runtime (:doc:`/reference/runtime-api`). The API is native to
C++20 and does not follow the protobuf C++ API; :ref:`coming-from-protobuf`
maps one to the other.

The examples use the schema and the program of ``examples/cmake``, which CI
builds, so the code on this page compiles:

.. literalinclude:: ../../examples/cmake/proto/example/v1/sensor.proto
   :language: proto
   :lines: 2-

.. literalinclude:: ../../examples/cmake/proto/example/v1/sensor.options
   :language: text
   :lines: 2-

Files and namespaces
--------------------

- The package becomes the namespace: ``example.v1`` gives ``example::v1``.
  A file without a package declares its types in the global namespace.
- The header includes ``pb.h``, standard headers, ``<nanopb_mcpp/runtime.hpp>``
  and the headers of the files the ``.proto`` file imports. It holds the
  structs, the enums, the oneof classes, the maximum encoded sizes and field
  numbers, and the specializations that the runtime's free functions and
  enum helpers use.
- The source holds the nanopb descriptors and the layout checks. Compile it
  with the code that uses the header; ``nanopb_mcpp_generate()`` does that.
- Comments of the ``.proto`` file become Doxygen comments of the structs,
  members, enums, values and oneof accessors.

Messages
--------

A message becomes an aggregate struct with public members, named as in the
``.proto`` file. Nested messages and enums are nested types
(``Reading::Kind``, ``Outer::Middle::Inner``).

.. literalinclude:: ../../examples/cmake/main.cpp
   :language: cpp
   :start-after: // [build]
   :end-before: // [build]
   :dedent: 4

- **Empty start.** Every member starts empty, so ``Reading r;`` equals
  ``Reading{}``, and a global message is constant-initialized (``constinit``
  works) without a static constructor.
- **Struct operations.** ``r = {}`` clears a message, ``a = b`` copies it,
  ``std::swap(a, b)`` swaps it, ``a == b`` compares every member. Each costs
  ``sizeof`` the message, which holds all its bounded storage inline:
  ``sizeof(Reading)`` is visible and can be large.
- **Designated initializers** name the members in declaration order. With
  ``order=declared`` (default) that is the order of the ``.proto`` file, by
  field number as nanopb orders a C struct; with ``order=aligned`` it is the
  generated order, by descending alignment, which the header shows.
- **Constants.** ``Reading::max_encoded_size`` is nanopb's maximum encoded
  size, ``nanopb::buffer_for<Reading>`` a ``std::array`` of that many octets.
  When the size depends on a type of another file whose bounds were not
  known when this file was generated, it is an expression of that type's
  ``max_encoded_size``. ``Reading::field_number::unit`` is the field number
  of ``unit``.
- **Layout.** Messages and member types are trivially copyable and
  standard-layout; the generated source checks it with ``static_assert``.
  The layout is not that of nanopb C's struct (:doc:`/concepts/member-layout`).

When the messages of a file cannot be defined so that every member type is
complete where it is used (message ``A`` stores ``B.Inner`` and ``B`` stores
``A``), the generator defines the nested types of that file flat, in the
namespace ``nanopb_mcpp_detail`` of the package, and names them inside their
parent with an alias. Code uses ``B::Inner`` either way; only compiler
messages show the flat name.

Field types
-----------

.. list-table::
   :header-rows: 1
   :widths: 22 30 48

   * - Field
     - Member type
     - Operations
   * - scalar
     - ``std::int32_t``, ``float``, ...; with ``int_size`` the narrow type
     - plain member; assigning a wider value warns with ``-Wconversion``
   * - enum
     - ``enum class E`` (:ref:`enums`)
     - plain member
   * - ``string``
     - ``nanopb::inplace_string<N>`` (``char[N + 1]``)
     - ``view()`` and conversion to ``std::string_view``, ``c_str()``,
       ``size()``, ``capacity()``, ``[[nodiscard]] bool try_assign(sv)``,
       ``try_append(sv)``, the range members below, ``clear()``,
       ``data()``
   * - ``bytes``
     - ``nanopb::inplace_bytes<N>``, an ``inplace_vector`` of octets
       (``PB_BYTES_ARRAY_T(N)``)
     - as ``repeated T``; converts to ``std::span<const std::uint8_t>``
   * - ``bytes`` with ``fixed_length``
     - ``std::array<std::uint8_t, N>``
     - as ``std::array``
   * - ``repeated T``
     - ``nanopb::inplace_vector<T, N>``
     - the ``std::inplace_vector`` interface without exceptions:
       ``size()``, ``capacity()``, iterators, ``operator[]``, ``front()``,
       ``back()``, ``data()``, ``[[nodiscard]] T* try_push_back(v)``,
       ``try_emplace_back(args...)``, ``[[nodiscard]] bool
       try_assign_range(r)``, ``try_assign(first, last)``,
       ``try_assign(n, v)``, ``try_assign({...})``, ``try_resize(n)``,
       ``try_resize(n, v)``, ``pop_back()``, ``erase()``, ``clear()``;
       converts to ``std::span<T>``
   * - ``repeated T`` with ``fixed_count``
     - ``std::array<T, N>``
     - as ``std::array``
   * - ``map<K, V>``
     - ``nanopb::inplace_map<K, V, N>``
     - ``find(key)`` returning ``V*`` or ``nullptr``, ``contains()``,
       ``[[nodiscard]] V* try_emplace(key)``,
       ``[[nodiscard]] bool try_insert_or_assign(key, value)``,
       ``erase(key)``, ``erase(it)``, ``size()``, ``capacity()``,
       ``clear()``, iteration over entries
   * - message, ``optional`` scalar
     - ``nanopb::optional<T>``
     - the ``std::optional`` interface: ``has_value()``,
       ``explicit operator bool``, ``*``, ``->``, ``value_or()``,
       ``emplace()``, ``reset()``, assignment from ``T`` and
       ``std::nullopt``; no ``value()``
   * - ``oneof``
     - a generated class (:ref:`oneofs`)
     - ``which()``, a pointer accessor and ``emplace_x()`` per member,
       ``reset()``

Every operation that can fail on a bound is named ``try_...`` and is
``[[nodiscard]]``: it either does what it says or returns ``false`` or
``nullptr`` and leaves the object unchanged. Nothing is cut or dropped
silently.

Constants are checked at compile time
   A string literal initializes an ``inplace_string`` with a ``consteval``
   constructor; a literal longer than the bound, or one holding a NUL
   character, does not compile. A brace-enclosed list of constants
   initializes an ``inplace_bytes``, an ``inplace_vector``, an
   ``inplace_map`` (``{{"room", 4}}``) or a ``std::array``; more items than
   the bound, or a map key given twice, do not compile. These initializers
   take constants only: run-time values go through ``try_assign()``,
   ``try_assign_range()``, ``try_push_back()`` and ``try_emplace()``.

   MSVC does not accept ``consteval`` constructors in the initializer of a
   local message, so they are ``constexpr`` there. A string literal over the
   bound still does not compile; the other checks fail the build for a
   ``constexpr`` or ``constinit`` object and call ``std::abort()`` otherwise.

Unchecked access is asserted
   ``operator[]``, ``front()`` and ``back()`` of an ``inplace_vector``,
   ``pop_back()`` on an empty one, ``erase()`` with an iterator outside the
   container, and ``*`` and ``->`` of an empty ``optional`` are unchecked, as
   in the standard library, and call ``NANOPB_MCPP_ASSERT()``
   (:doc:`/reference/runtime-api`). ``pop_back()`` on an empty container and
   ``erase()`` outside it do nothing when the check is off.

Strings
   A string holds at most ``N`` characters and never a NUL character:
   ``try_assign()`` and ``try_append()`` refuse values that are too long or
   hold one, so a value is never cut at a NUL. ``size()`` counts up to the
   terminator, at most ``N``. ``view()`` and the conversion to
   ``std::string_view`` are views of the member; they show later changes
   and must not outlive the message (Clang's ``lifetimebound`` warns about a
   view of a temporary). Writes through ``data()`` must keep a terminator
   within the ``N + 1`` characters; a string without one fails to encode.
   The range members of ``std::string`` are there as ``try_...`` members
   (see below); like ``try_assign()`` they refuse a NUL character, so
   ``try_resize(n, ch)`` grows the string only with a ``ch`` other than NUL,
   and ``try_resize(n)`` only shortens it.

Bytes
   A ``bytes`` field is an ``inplace_bytes<N>``, which is
   ``inplace_vector<std::uint8_t, N, nanopb::bytes_tag>``: it has the
   members of a repeated field and converts to
   ``std::span<const std::uint8_t>`` as any contiguous range does. The tag
   makes it a type of its own, so a repeated field of 8-bit integers
   (``int_size: IS_8``), an ``inplace_vector<std::uint8_t, N>``, is another
   type, and overloads tell the two apart. Set the octets with
   ``try_assign_range()``, or write them through ``data()`` and set the
   size with ``try_resize(n)``, which zero-fills the octets it adds.
   ``nanopb::decode()`` fails with "bytes overflow" when a ``bytes`` field,
   or an item of a repeated one, has more octets than ``max_size``.

Repeated fields
   ``try_push_back()`` and ``try_emplace_back()`` return the new item or
   ``nullptr`` when the field is full; ``try_emplace_back()`` without
   arguments appends a zero item. ``capacity()`` is the bound; there is no
   ``reserve()``. ``erase()`` keeps the order of the other items.

Assigning ranges
   The members that assign a whole sequence in ``std::inplace_vector``
   (``assign_range()``, ``assign()``, ``resize()``), and in
   ``std::string`` for an ``inplace_string``, are ``[[nodiscard]]``
   ``try_...`` members that return ``bool``:

   .. code-block:: cpp

      std::array<std::uint32_t, 3> samples{20, 21, 22};
      if (!r.history.try_assign_range(samples)) { /* more than the bound */ }
      if (!r.history.try_assign_range(readings | std::views::take(8))) { /* ... */ }

      std::vector<std::uint8_t> id = read_serial();
      if (!m.serial.try_assign_range(id)) { /* longer than max_size */ }

      if (!r.history.try_resize(4)) { /* ... */ }  // new items are zero

   ``try_assign_range(r)`` takes a ``nanopb::compatible_range<T>``: a range
   whose elements convert to ``T`` and whose length is known before
   anything is written, a sized or a forward range. The length is checked
   against the bound first; when it fits the items are written and the
   count set, else nothing changes. A single-pass input range of unknown
   length, such as ``std::views::istream``, does not compile: it could not
   be counted without consuming it. ``try_assign(first, last)`` takes
   forward iterators, ``try_assign(n, v)`` ``n`` copies of ``v``,
   ``try_assign({a, b})`` a list of variables (a list of constants is
   checked at compile time by the brace initializer instead), and
   ``try_resize(n)`` adds value-initialized (zero) items or removes items
   from the end; ``try_resize(n, v)`` adds copies of ``v``. There are no
   ``try_append_range()``, ``try_insert()`` or ``try_insert_range()`` yet,
   and no range members of ``inplace_map``.

Maps
   A map holds one entry per key. A string key is looked up as
   ``std::string_view``. ``try_emplace(key)`` returns the value of the key,
   inserting the key with a zero value if it is absent, as
   ``std::map::try_emplace()`` does; it returns ``nullptr`` if the map is
   full or the key exceeds its bound, so there is no ``end()`` to write
   through. ``try_insert_or_assign()`` sets a value, a string value with
   its ``try_assign()`` and a bytes value with its ``try_assign_range()``. Entries are ``nanopb::map_entry`` objects with
   ``key()`` and ``value()``; a structured binding ``auto& [key, value]``
   gives a constant key, so keys cannot be changed through iteration. The
   entries keep the order of insertion; ``erase()`` keeps the order of the
   others. Lookup is linear in the number of entries. There is no ``at()``.

.. _oneofs:

Oneofs
------

A ``oneof`` becomes a class named after it in PascalCase, and a member named
as the ``oneof``:

.. code-block:: cpp

   class Reading::Source
   {
     public:
       enum class Case : pb_size_t
       {
           none = 0,
           sensor_id = 9,
           remote = 10,
       };
       Case which() const;
       std::uint32_t* sensor_id();           // nullptr unless set
       nanopb::inplace_string<15>* remote(); // and the const overloads
       std::uint32_t& emplace_sensor_id();   // select the member, zero
       nanopb::inplace_string<15>& emplace_remote();
       void reset(); // select no member
   };
   Source source;

.. literalinclude:: ../../examples/cmake/main.cpp
   :language: cpp
   :start-after: // [read]
   :end-before: // [read]
   :dedent: 4

.. _enums:

Enums
-----

An enum becomes an ``enum class``. Value names drop the enum's name in upper
snake case as a prefix (``KIND_TEMPERATURE`` of ``Kind`` becomes
``Kind::TEMPERATURE``), when every value has the prefix and every stripped
name is a valid C++ name that differs from the others; otherwise every value
of that enum keeps its name. The rule checker's ``CPP_NAME_CONFLICT`` reports
an enum that keeps its prefix.

The base of an enum depends on the generator parameter ``enum_size``
(:doc:`/reference/options`, :doc:`/guides/enum-size`): with ``nanopb``
(default) the width of its ``enum_intsize``, or the smallest integer that
holds its values, signed when it has negative values, as nanopb C stores it
with short enums; with ``int`` the base ``int``.

The runtime's ``constexpr`` helpers use the names of the ``.proto`` file,
which other tools and peers see:

.. code-block:: cpp

   std::string_view n = nanopb::enum_name(Reading::Kind::TEMPERATURE);  // "KIND_TEMPERATURE"
   std::optional<Reading::Kind> k = nanopb::enum_cast<Reading::Kind>("KIND_HUMIDITY");
   std::optional<Reading::Kind> v = nanopb::enum_cast<Reading::Kind>(2);  // from a number
   bool known = nanopb::enum_is_defined(r.kind);
   for (Reading::Kind e : nanopb::enum_values<Reading::Kind>) { /* distinct values */ }

``enum_name()`` returns an empty view for a value without a name, and the
first name of a value with several (``allow_alias``).

Names
-----

Names that are C++ keywords or common macros (``EOF``, ``NULL``, ``DEBUG``,
``ERROR``, ``TRUE``, ``min``, ``max``, Zephyr's ``BIT``; the list of the rule
checker's ``CPP_NAME_CONFLICT``) get a trailing underscore: a field ``class``
is the member ``class_``, an enum value ``SEVERITY_ERROR`` is
``Severity::ERROR_``, a package ``fx.inline.v1`` the namespace
``fx::inline_::v1``. Field names keep their case (``lastValue``). Names that
two elements would both declare in one struct or oneof class stop the
generator with an error naming both: a field ``field_number`` or
``max_encoded_size``, a oneof ``source`` beside a nested message ``Source``,
a oneof member ``which``, ``reset`` or ``none``, a nested type with the name
of its parent, or two types with the same C++ name.

Deprecated elements
-------------------

Fields, oneof members, messages, enums and enum values marked
``deprecated`` carry ``[[deprecated]]``, so that code using them warns. The
generated code itself does not warn.

.. _coming-from-protobuf:

Coming from protobuf
--------------------

The same tasks with Google's generated C++ code and with nanopb-mcpp:

.. list-table::
   :header-rows: 1
   :widths: 22 34 44

   * - Task
     - protobuf C++
     - nanopb-mcpp
   * - Create with values
     - setters one by one
     - ``Reading r{.kind = ..., .unit = "degC"};``
   * - Set a string
     - ``r.set_unit(s);``
     - ``"degC"`` checked at compile time; ``if (!r.unit.try_assign(s))``
   * - Read a string
     - ``const std::string& u = r.unit();``
     - ``std::string_view u = r.unit;`` or ``r.unit.c_str()``; a view of ``r``
   * - Embedded NUL
     - kept
     - ``try_assign()`` refuses it
   * - Append to a repeated field
     - ``r.add_history(20);``
     - ``if (!r.history.try_push_back(20))``
   * - Append a message item
     - ``r.add_points()->set_x(1);``
     - ``if (auto* p = r.points.try_emplace_back()) p->x = 1;``
   * - Index a repeated field
     - ``r.history(i)``
     - ``r.history[i]``, asserted
   * - Size, capacity
     - ``r.history_size()``
     - ``r.history.size()``, ``r.history.capacity()``
   * - Optional scalar
     - ``has_offset()``, ``offset()``, ``set_offset()``, ``clear_offset()``
     - ``r.offset.has_value()``, ``*r.offset``, ``r.offset = -3``,
       ``r.offset.reset()``
   * - Submessage
     - ``r.mutable_location()->set_x(1);``, ``r.has_location()``
     - ``r.location.emplace().x = 1;``, ``if (r.location)``
   * - Oneof
     - ``r.set_sensor_id(17);``, ``switch (r.source_case())``
     - ``r.source.emplace_sensor_id() = 17;``, ``switch (r.source.which())``
   * - Insert into a map
     - ``(*r.mutable_labels())["room"] = 4;``
     - ``if (auto* v = r.labels.try_emplace("room")) *v = 4;``
   * - Look up a map key
     - ``auto it = m.find("room");``
     - ``if (auto* v = r.labels.find("room"))``
   * - Map key absent with ``at()``
     - aborts
     - no ``at()``; ``find()`` returns ``nullptr``
   * - Enum value
     - ``Reading::KIND_TEMPERATURE``
     - ``Reading::Kind::TEMPERATURE``
   * - Enum name, parse
     - ``Reading::Kind_Name(k)``, ``Reading::Kind_Parse(s, &k)``
     - ``nanopb::enum_name(k)``, ``nanopb::enum_cast<Reading::Kind>(s)``
   * - ``fixed_length`` bytes
     - —
     - ``std::array<std::uint8_t, 6> serial;``
   * - ``fixed_count`` repeated
     - —
     - ``std::array<T, N>``
   * - ``int_size`` field
     - 32- or 64-bit accessors
     - the narrow member type; assignment warns with ``-Wconversion``
   * - Encode
     - ``r.SerializeToArray(p, n);``
     - ``auto out = nanopb::encode(r, buf);``: the encoded span or the error
   * - Buffer size
     - ``r.ByteSizeLong()``
     - ``nanopb::buffer_for<Reading>``, ``nanopb::encoded_size(r)``
   * - Decode
     - ``d.ParseFromArray(p, n);``
     - ``auto st = nanopb::decode(in, d);``; ``d`` is ``Reading{}`` after a
       failure
   * - Error reason
     - —
     - ``st.error().message()``
   * - Stream
     - ``SerializeToZeroCopyStream()``
     - ``nanopb::encode(r, sink)`` with any callable, or ``pb_ostream_t&``
   * - Clear, copy, swap
     - ``Clear()``, ``CopyFrom()``, ``Swap()``
     - ``r = {};``, ``a = b;``, ``std::swap(a, b);``: a struct copy
   * - Default instance
     - ``Reading::default_instance()``
     - ``Reading{}``, ``constexpr``
   * - Field number
     - ``Reading::kUnitFieldNumber``
     - ``Reading::field_number::unit``

Every result of the fallible operations and of ``encode()`` and ``decode()``
is ``[[nodiscard]]``: code that ignores one warns.

.. _nanopb-behaviour:

Behaviour of nanopb that differs from protobuf
----------------------------------------------

The API does not hide what nanopb's encoder and decoder do. These
differences from Google's protobuf remain; the behaviour suite
(``tests/behaviour``) pins each of them.

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - Situation
     - nanopb-mcpp
   * - Input over a bound
     - The whole message is rejected, not truncated: a string, bytes,
       repeated or map field over its bound, an integer too wide for
       ``int_size``, an enum value that does not fit the enum's storage, a
       ``fixed_length`` or ``fixed_count`` field of another size. ``decode()``
       returns an error naming the bound (``"string overflow"``, ``"array
       overflow"``) and leaves the message empty.
   * - A map key twice on the wire
     - The last value is kept and the map holds one entry for the key, but
       every occurrence counts against ``max_count`` while decoding.
   * - Unknown enum values
     - A value that fits the enum's storage is kept
       (``nanopb::enum_is_defined()`` is ``false`` for it); one that does not
       fit rejects the message (``enum_size=nanopb``). An enum without
       negative values decodes as unsigned: a negative value rejects the
       message.
   * - ``max_encoded_size``
     - nanopb's maximum, computed from the declared enum values: an enum
       field holding another value (kept from the wire or set by a cast) can
       encode longer, and ``encode()`` into a ``buffer_for`` then reports
       ``"stream full"``.
   * - ``fixed_length`` bytes, ``fixed_count`` fields
     - Always encoded with all ``N`` octets or items, zeros when unset; a
       protobuf peer receives them.
   * - A NUL character on the wire
     - Decoded into the string, which then ends at the NUL; encoding it
       again sends the characters before it.
   * - UTF-8 of strings
     - Not validated, unless nanopb is built with ``PB_VALIDATE_UTF8``.
   * - Unknown fields
     - Dropped, as are fields removed with ``FT_IGNORE``, ``skip_message`` or
       ``discard_deprecated``; a relay loses them.
   * - Varints too wide for ``uint32``, ``sint32``, ``bool``
     - The message is rejected, where protobuf truncates.
   * - Encoded octets
     - Repeated scalars are packed even with ``[packed = false]`` (both
       forms decode), map entries go in storage order, ``fixed_length``
       fields are always present.
