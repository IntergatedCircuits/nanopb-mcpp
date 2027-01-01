nanopb as the backend
=====================

`nanopb <https://jpa.kapsi.fi/nanopb/>`_ is a protobuf implementation in C for
small systems. It has two parts:

- A **generator** in Python that reads ``.proto`` and ``.options`` files and
  writes C structures with one member per field, plus a descriptor per
  structure.
- A **runtime** in C (``pb_encode.c``, ``pb_decode.c``, ``pb_common.c``) that
  encodes and decodes any structure by walking its descriptor.

nanopb-mcpp keeps the runtime unchanged and replaces the output of the
generator. It does not reimplement the generator either: it loads nanopb's
generator as a library and takes from it what must agree with nanopb C,

- which options apply to which field (``.options`` files with wildcards,
  inline ``(nanopb)`` options, ``-s`` settings),
- the bounds of each field and whether nanopb can store it statically,
- the C type of each scalar (``int_size``) and of each enum
  (``enum_intsize``),
- the maximum encoded size of each message.

Because both use the same model, a schema means the same for nanopb C and
for nanopb-mcpp: the same bounds, the same maximum sizes, the same wire
format. A device built with nanopb C and one built with nanopb-mcpp can
share one schema and its options files.

From the model nanopb-mcpp writes C++ instead of C:

- per message an aggregate struct in a namespace from the package, with a
  public member per field whose type shows its bound
  (``nanopb::inplace_string<N>``, ``nanopb::inplace_vector<T, N>``,
  ``nanopb::optional<T>``, a class per ``oneof``...) and stores its data as
  nanopb expects;
- per enum an ``enum class``, and a ``constexpr`` table of its values and
  ``.proto`` names for the runtime's enum helpers (``nanopb::enum_name()``,
  ``nanopb::enum_cast()``, ``nanopb::enum_is_defined()``,
  ``nanopb::enum_values``);
- per message a nanopb descriptor, computed at compile time from the struct
  layout with ``offsetof`` and ``sizeof``;
- per message ``max_encoded_size``, nanopb's maximum encoded size, and the
  ``field_number`` constants.

``nanopb::encode()``, ``nanopb::decode()`` and ``nanopb::encoded_size()`` are
inline templates over the message type that call shared functions of the
runtime library (``src/runtime.cpp``), which call ``pb_encode()`` (into a
sizing stream for ``encoded_size()``) and ``pb_decode()`` with the message's
descriptor.
A program holds one copy of the encoding code for all message types, as with
nanopb C.

The parts of nanopb's generator that the project uses are internal to
nanopb, without a promise of stability. All uses are in one module of the
generator, ``nanopb_mcpp/adapter.py``, and are tested against every
supported nanopb release and nightly against nanopb's development branch.
