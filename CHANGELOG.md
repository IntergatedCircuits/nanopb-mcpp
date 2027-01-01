# Changelog

All notable changes of nanopb-mcpp are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project
uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html): before 1.0 a
minor version may change the generated API, from 1.0 only a major version
may.

Every change of the generated code needs an entry, under **Generated code**.

## [Unreleased]

## [0.1.0rc1] - 2027-01-01

### Added

- Code generator `protoc-gen-nanopb_mcpp`: C++20 structs over nanopb's static
  storage, from proto3 files and nanopb's `.options` files. Parameters
  `enum_size` (default `nanopb`), `order` (default `declared`) and
  `nanopb_dir`.
- Runtime library `nanopb_mcpp::runtime`, in the inline namespace
  `nanopb::mcpp_v1` and used as `nanopb::...`: the member types
  `nanopb::inplace_string`, `nanopb::inplace_vector` with its alias
  `nanopb::inplace_bytes` for octets, `nanopb::inplace_map` and
  `nanopb::optional` (the vector and the string have `[[nodiscard]]`
  `try_assign_range()`, `try_assign()` and `try_resize()`, which assign a
  whole range and leave the object unchanged when it does not fit); the
  free functions
  `nanopb::encode()` (to a `std::span<std::uint8_t>`, a sink callable or a
  `pb_ostream_t`), `nanopb::decode()` (from a span or a `pb_istream_t`) and
  `nanopb::encoded_size()`, returning `[[nodiscard]]` `nanopb::status` and
  `nanopb::result<T>` with nanopb's error message; `nanopb::buffer_for<M>`,
  the `nanopb::message` concept; the `constexpr` enum helpers
  `nanopb::enum_name()`, `nanopb::enum_cast<E>()`, `nanopb::enum_is_defined()`
  and `nanopb::enum_values<E>`; descriptor packing.
- Assertion hook `NANOPB_MCPP_ASSERT()` for the unchecked operations
  (`operator[]`, `front()`, `back()`, `pop_back()`, `*` and `->` of an empty
  optional, `erase()` outside the container), empty by default, mapped to
  `__ASSERT_NO_MSG` on Zephyr; `NANOPB_MCPP_CONFIG_HEADER` names a header that
  every source using the runtime includes first, to define it.
- CMake package with `nanopb_mcpp_generate()`, the well-known types target
  and install rules; `python -m nanopb_mcpp --cmake-dir`.
- Zephyr module with `CONFIG_NANOPB_MCPP` and
  `zephyr_nanopb_mcpp_sources()`.
- Rule checker `nanopb-mcpp-check` with lint and breaking rules, text, JSON,
  SARIF and GitHub outputs, a GitHub Action and a pre-commit hook.
- Default bounds for the well-known types `Any`, `FieldMask`, `StringValue`
  and `BytesValue`.

### Generated code

- A struct per message, an aggregate with public members named as in the
  `.proto` file; nested messages and enums are nested types. Members are in
  the order of the `.proto` file (`order=declared`), so designated
  initializers follow it; `order=aligned` orders them by alignment. Members
  start empty: a message declared without initializer equals `T{}`.
- Member types by field: `inplace_string<N>`, `inplace_bytes<N>` (an
  `inplace_vector` of octets with a tag type of its own, so it differs from
  a repeated field of 8-bit integers),
  `std::array<std::uint8_t, N>` for `fixed_length` bytes,
  `inplace_vector<T, N>`, `std::array<T, N>` for `fixed_count`,
  `inplace_map<K, V, N>`, `optional<T>` for submessages and proto3
  `optional`, and a class per oneof with `which()`, a pointer accessor and
  `emplace_<member>()` per member, and `reset()`.
- An `enum class` per enum; with `enum_size=nanopb` (default) the base is the
  smallest that holds the values or the width of `enum_intsize`. Value names
  drop the enum's prefix (`KIND_TEMPERATURE` becomes `Kind::TEMPERATURE`)
  when every value has it.
- Names that are C++ keywords or common macros get a trailing `_`
  (`class_`, `ERROR_`, `min_`).
- `max_encoded_size`, `field_number::<field>` constants and `operator==`.
- No protobuf-style accessors, `SerializeToArray()`/`ParseFromArray()`,
  `kXFieldNumber`, `default_instance()`, `Clear()`, `CopyFrom()` or `Swap()`:
  encoding and decoding are free functions of the runtime, and a message is
  cleared, copied and swapped as a struct.
- A failed decode leaves the message equal to `T{}`; a decoded map keeps the
  last value of a key that occurs more than once on the wire.
- The descriptor of a `bytes` field that is not repeated gives nanopb the
  size of the octets without the padding after them, so the decoder rejects
  more octets than `max_size` also for an odd bound or with
  `PB_FIELD_32BIT`. A repeated `bytes` field keeps the item size, padding
  included, as the distance between its items, so nanopb checks its items
  against that size; when a bound leaves padding, the generated
  `normalize()` that `nanopb::decode()` runs after nanopb checks each item
  against its bound, and the decoding fails with "bytes overflow".
- The layout follows the repository's `.clang-format`, except that long lines
  are not wrapped.
- Files `<name>.pb.hpp` and `<name>.pb.cpp`. The header uses `#pragma once`,
  not an include guard macro built from its path, which could be the same
  for two paths (`a/b_c.proto` and `a_b/c.proto`).
