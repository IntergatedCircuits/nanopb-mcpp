# nanopb-mcpp

[![runtime][runtime-badge]][runtime-runs]
[![generator][generator-badge]][generator-runs]
[![checker][checker-badge]][checker-runs]
[![zephyr][zephyr-badge]][zephyr-runs]
[![cross][cross-badge]][cross-runs]
[![fuzz][fuzz-badge]][fuzz-runs]
[![lint][lint-badge]][lint-runs]
[![docs][docs-badge]][docs-runs]
[![codeql][codeql-badge]][codeql-runs]
[![OpenSSF Scorecard][scorecard-badge]][scorecard]
[![License: Zlib][license-badge]](LICENSE)

C++20 messages over the static storage of
[nanopb](https://github.com/nanopb/nanopb).

nanopb-mcpp generates C++20 code from proto3 files: a plain struct per
message, whose members have types that show their bounds
(`nanopb::inplace_string<7>`, `nanopb::inplace_vector<std::uint32_t, 8>`,
`nanopb::optional<T>`, ...), without heap, exceptions or RTTI. Every operation
that can fail on a bound is named `try_...` and is `[[nodiscard]]`; a string
literal over its bound does not compile. nanopb's runtime encodes and decodes
the structs directly, and nanopb's own generator reads the `.options` files,
so bounds and maximum sizes mean the same in C and C++, and a nanopb C peer
and a nanopb-mcpp peer can share one schema.

nanopb-mcpp is an independent project. It is not part of nanopb, and its
issues are tracked here, not in nanopb's tracker.

## Example

```proto
syntax = "proto3";
package example.v1;

message Reading {
  enum Kind { KIND_UNSPECIFIED = 0; KIND_TEMPERATURE = 1; }
  Kind kind = 1;
  float value = 2;
  string unit = 3;
  repeated uint32 history = 4;
  map<string, int32> labels = 7;
}
```

```text
# example/v1/sensor.options
example.v1.Reading.unit              max_length:7
example.v1.Reading.history           max_count:8
example.v1.Reading.labels            max_count:4
example.v1.Reading.LabelsEntry.key   max_length:11
```

```cpp
#include "example/v1/sensor.pb.hpp"

using example::v1::Reading;

Reading r{
    .kind = Reading::Kind::TEMPERATURE,  // KIND_TEMPERATURE, prefix dropped
    .value = 21.5F,
    .unit = "degC",                      // over 7 characters: does not compile
};
if (!r.history.try_push_back(20)) { /* full */ }
if (auto* room = r.labels.try_emplace("room")) { *room = 4; }

nanopb::buffer_for<Reading> buf;       // Reading::max_encoded_size octets
auto encoded = nanopb::encode(r, buf);  // the encoded span, or nanopb's error
if (!encoded) { log(encoded.error().message()); }

Reading d;
if (auto st = nanopb::decode(*encoded, d); !st) { /* d is Reading{} */ }
std::string_view unit = d.unit;
```

[`examples/cmake`](examples/cmake) builds the complete example.

## Quick start

### CMake

```cmake
include(FetchContent)
FetchContent_Declare(nanopb_mcpp
  GIT_REPOSITORY https://github.com/IntergatedCircuits/nanopb-mcpp.git
  GIT_TAG v0.1.0)
FetchContent_MakeAvailable(nanopb_mcpp)

add_executable(app main.cpp)
nanopb_mcpp_generate(app PROTOS proto/example/v1/sensor.proto IMPORT_DIRS proto)
```

The generator needs Python 3.11 or newer with `pip install nanopb-mcpp`,
and protoc (or `pip install "nanopb-mcpp[protoc]"`). `find_package(nanopb_mcpp
CONFIG)` works with an installed package or with
`-Dnanopb_mcpp_DIR=$(python -m nanopb_mcpp --cmake-dir)`.

### Zephyr

Add the module to your `west.yml`:

```yaml
manifest:
  projects:
    - name: nanopb-mcpp
      url: https://github.com/IntergatedCircuits/nanopb-mcpp
      revision: v0.1.0
      path: modules/lib/nanopb-mcpp
```

```kconfig
CONFIG_CPP=y
CONFIG_STD_CPP20=y
CONFIG_NANOPB=y
CONFIG_NANOPB_MCPP=y
```

```cmake
zephyr_nanopb_mcpp_sources(app proto/example/v1/sensor.proto)
```

### protoc

```sh
pip install nanopb-mcpp
protoc --nanopb_mcpp_out=gen --nanopb_mcpp_opt=-Iproto -Iproto proto/example/v1/sensor.proto
```

Compile `gen/example/v1/sensor.pb.cpp` with the runtime (`src/runtime.cpp`,
headers in `include/`) and nanopb's `pb_common.c`, `pb_encode.c` and
`pb_decode.c`.

## Rule checker

`nanopb-mcpp-check lint` checks a schema for problems that nanopb peers
meet: missing bounds, enum values that do not fit, names that clash in C or
C++. `nanopb-mcpp-check breaking --against main` compares a revision with a
baseline and reports changes that break peers built from the old schema, such
as a changed bound or an enum that grows beyond its storage size. It writes
text, JSON, SARIF and GitHub annotations, and comes with a GitHub Action and a
pre-commit hook.

## Status

| Feature | Status |
| ------- | ------ |
| proto3 scalars, strings, bytes, enums, messages, `optional`, `oneof`, repeated, maps | supported |
| nanopb options `max_size`, `max_length`, `max_count`, `fixed_length`, `fixed_count`, `int_size`, `enum_intsize` | supported |
| Well-known types `Empty`, `Timestamp`, `Duration`, wrappers, `FieldMask`, `Any` | supported, with shipped bounds |
| nanopb 0.4.8, 0.4.9, 1.0 | supported |
| proto2, editions, fields without a bound, callbacks, reflection, unknown fields | not supported |

## Differences from nanopb C

nanopb's runtime does the encoding and decoding, so both produce the same wire
format. The results differ where nanopb-mcpp adds a check or stores a field
differently:

| Situation | nanopb C | nanopb-mcpp |
| --------- | -------- | ----------- |
| **Decoding** | | |
| Decoding fails | the struct keeps what was decoded so far; the count of a repeated field can be one over `max_count` | the message is empty, equal to `M{}` |
| `fixed_count` field absent from the input | `pb_decode()` keeps the old items of a reused struct | the items are zero |
| `bytes` over a `max_size` that leaves padding in the struct, such as 5 | up to the padding (1 octet, or 3 with `PB_FIELD_32BIT`) is accepted over the bound | rejected with `bytes overflow` |
| Map key more than once in the input | every entry is kept | the last value is kept, in one entry; repeats still count against `max_count` |
| Enum value that needs more than the smallest storage, such as 300 for values 0 to 255 | depends on the compiler: rejected with short enums (bare-metal ARM), kept with 4-byte enums (x86, Linux) | the same on every target: rejected by default, kept with `enum_size=int` or `enum_intsize:IS_32` |
| Callbacks, delimited messages, merging into a struct (`pb_decode_ex()` flags) | supported | not supported |
| **Encoding** | | |
| `optional` or message field assigned | left out, without an error, unless `has_<field>` is also set | encoded; assigning sets the presence |
| Map with a key stored twice | both entries are encoded | cannot occur; the map holds one entry per key |
| Value over its bound | found by `pb_encode()` (`array max size exceeded`, `unterminated string`), if the write has not already overrun the array | refused when it is set: `try_...` fails, a constant does not compile; writes through `data()` are only checked by `encode()` |

Everything else is nanopb's behaviour in both: input over a bound rejects the
whole message, unknown fields are dropped, `fixed_length` and `fixed_count`
fields are always encoded, repeated scalars are packed, and UTF-8 is checked
only with `PB_VALIDATE_UTF8`. See the
[generated API](docs/reference/generated-api.rst) for how this differs from
Google's protobuf.

## Performance

On a Cortex-M33 (GCC of the Zephyr SDK 1.0.1, `-Os`, 30 message types),
against nanopb C:

| | Flash | RAM | Instructions |
| - | ----: | --: | -----------: |
| nanopb C | 9554 | 5344 | 100 % |
| nanopb-mcpp, defaults (`enum_size=nanopb`, `order=declared`) | 9547 | 5384 | +0.1 % |
| nanopb-mcpp, `enum_size=int` | 9555 | 5680 | +0.1 % |
| nanopb-mcpp, `order=aligned` | 9567 | 5068 | +0.1 % |

See the [performance page](docs/performance.rst) for the method and more
results.

## Documentation

- [Documentation site](https://intergatedcircuits.github.io/nanopb-mcpp/)
- [Generated API](docs/reference/generated-api.rst), with a table that maps
  the protobuf C++ API to it, and
  [migrating from protobuf](docs/guides/migrating-from-protobuf.rst)
- [Options](docs/reference/options.rst), [CMake](docs/reference/cmake.rst),
  [Zephyr](docs/zephyr/index.rst), [rule checker](docs/checker/index.rst)
- [Contributing](CONTRIBUTING.md), [changelog](CHANGELOG.md),
  [security](SECURITY.md)

## Licence

zlib, as nanopb; see [LICENSE](LICENSE). The licence does not extend to the
code nanopb-mcpp generates from your `.proto` files.

[runtime-badge]: https://github.com/IntergatedCircuits/nanopb-mcpp/actions/workflows/runtime.yml/badge.svg?branch=main
[runtime-runs]: https://github.com/IntergatedCircuits/nanopb-mcpp/actions/workflows/runtime.yml?query=branch%3Amain
[generator-badge]: https://github.com/IntergatedCircuits/nanopb-mcpp/actions/workflows/generator.yml/badge.svg?branch=main
[generator-runs]: https://github.com/IntergatedCircuits/nanopb-mcpp/actions/workflows/generator.yml?query=branch%3Amain
[checker-badge]: https://github.com/IntergatedCircuits/nanopb-mcpp/actions/workflows/checker.yml/badge.svg?branch=main
[checker-runs]: https://github.com/IntergatedCircuits/nanopb-mcpp/actions/workflows/checker.yml?query=branch%3Amain
[zephyr-badge]: https://github.com/IntergatedCircuits/nanopb-mcpp/actions/workflows/zephyr.yml/badge.svg?branch=main
[zephyr-runs]: https://github.com/IntergatedCircuits/nanopb-mcpp/actions/workflows/zephyr.yml?query=branch%3Amain
[cross-badge]: https://github.com/IntergatedCircuits/nanopb-mcpp/actions/workflows/cross.yml/badge.svg?branch=main
[cross-runs]: https://github.com/IntergatedCircuits/nanopb-mcpp/actions/workflows/cross.yml?query=branch%3Amain
[fuzz-badge]: https://github.com/IntergatedCircuits/nanopb-mcpp/actions/workflows/fuzz.yml/badge.svg?branch=main
[fuzz-runs]: https://github.com/IntergatedCircuits/nanopb-mcpp/actions/workflows/fuzz.yml?query=branch%3Amain
[lint-badge]: https://github.com/IntergatedCircuits/nanopb-mcpp/actions/workflows/lint.yml/badge.svg?branch=main
[lint-runs]: https://github.com/IntergatedCircuits/nanopb-mcpp/actions/workflows/lint.yml?query=branch%3Amain
[docs-badge]: https://github.com/IntergatedCircuits/nanopb-mcpp/actions/workflows/docs.yml/badge.svg?branch=main
[docs-runs]: https://github.com/IntergatedCircuits/nanopb-mcpp/actions/workflows/docs.yml?query=branch%3Amain
[codeql-badge]: https://github.com/IntergatedCircuits/nanopb-mcpp/actions/workflows/codeql.yml/badge.svg?branch=main
[codeql-runs]: https://github.com/IntergatedCircuits/nanopb-mcpp/actions/workflows/codeql.yml?query=branch%3Amain
[scorecard-badge]: https://api.scorecard.dev/projects/github.com/IntergatedCircuits/nanopb-mcpp/badge
[scorecard]: https://scorecard.dev/viewer/?uri=github.com/IntergatedCircuits/nanopb-mcpp
[license-badge]: https://img.shields.io/badge/license-Zlib-blue.svg
