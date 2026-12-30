# Third-party components

nanopb-mcpp contains no third-party code. It contains one third-party
text:

| File | Source | Licence |
| ---- | ------ | ------- |
| `CODE_OF_CONDUCT.md` | [Contributor Covenant 2.1](https://www.contributor-covenant.org/version/2/1/code_of_conduct/) | CC-BY-4.0 |

The following components are used as dependencies, fetched at build or
test time, or only in tools. None is vendored in this repository.

| Component | Licence | How it is used |
| --------- | ------- | -------------- |
| [nanopb](https://github.com/nanopb/nanopb) | Zlib | Dependency: its C runtime (`pb_common.c`, `pb_encode.c`, `pb_decode.c`) is linked with the runtime; its Python generator builds the schema model. Installed from PyPI, found with CMake, fetched with FetchContent or taken from the Zephyr module |
| [protobuf](https://github.com/protocolbuffers/protobuf) (Python package `protobuf`, `protoc`) | BSD-3-Clause | Dependency of the generator; `protoc` and the well-known type `.proto` files are used at build time. Google's C++ library is used by the conformance runner only |
| [grpcio-tools](https://github.com/grpc/grpc) | Apache-2.0 | Optional (`[protoc]` extra): provides `protoc` as a Python module |
| [PyYAML](https://github.com/yaml/pyyaml) | MIT | Dependency of the rule checker |
| [boost-ext/ut](https://github.com/boost-ext/ut) | BSL-1.0 | Host unit tests; fetched by CMake at a pinned release |
| [libFuzzer](https://llvm.org/docs/LibFuzzer.html) | Apache-2.0 WITH LLVM-exception | Fuzz targets; part of the Clang toolchain |
| [Zephyr](https://github.com/zephyrproject-rtos/zephyr) | Apache-2.0 | Zephyr module, samples and tests; fetched by west |
| [EmbeddedProto](https://github.com/Embedded-AMS/EmbeddedProto) | GPL-3.0-only | Benchmark comparison only; fetched at run time by the benchmark scripts, never committed or redistributed |
| pytest, ruff, mypy, Sphinx, Breathe and other development tools | Various permissive | Development and documentation only |

Generated code is not covered by the licence of nanopb-mcpp; it links
against nanopb (Zlib) and the nanopb-mcpp runtime (Zlib).
