# Conformance testee

`testee.cpp` lets protobuf's `conformance_test_runner` check nanopb-mcpp
against the proto3 binary conformance tests. It decodes each payload
into `protobuf_test_messages.proto3.TestAllTypesProto3` and encodes it again;
JSON, text format, proto2 and editions tests are answered with "skipped".

The nightly workflow builds the runner from a protobuf release and runs:

```sh
cmake -S <protobuf> -B build/protobuf-build -G Ninja -Dprotobuf_BUILD_CONFORMANCE=ON \
    -Dprotobuf_BUILD_TESTS=OFF -Dprotobuf_ABSL_PROVIDER=module -Dprotobuf_JSONCPP_PROVIDER=module
cmake --build build/protobuf-build --target conformance_test_runner protoc
cmake -S tests/conformance -B build/conformance -G Ninja -DPROTOBUF_SOURCE_DIR=<protobuf> \
    -Dnanopb_mcpp_DIR=$PWD/cmake
cmake --build build/conformance
tests/conformance/run.sh build/protobuf-build/conformance_test_runner \
    build/conformance/conformance_testee
```

`failure_list_proto3.txt` lists the tests that fail on purpose, grouped by
reason. With protobuf v37.0 the run gives 635 successes and 79 expected
failures:

- unknown fields: nanopb drops them, so a message does not encode them again;
- fields left out with `type:FT_IGNORE` (see `options/`): the recursive
  message fields and the `google.protobuf.Struct` family;
- nanopb behaviour: it rejects varints that do not fit the field's type
  (protobuf truncates them), accepts an overlong varint tag, does not check
  UTF-8 unless built with `PB_VALIDATE_UTF8`, and encodes repeated scalars
  packed only.

When a change makes a listed test pass, the run fails: remove the test from
the list.
