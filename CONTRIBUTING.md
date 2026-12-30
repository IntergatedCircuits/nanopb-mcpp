# Contributing to nanopb-mcpp

Thank you for helping. This page explains how to set up a development
environment, run the tests, update the golden files and submit a change.

nanopb-mcpp is an independent project. It is not part of nanopb; report
problems with nanopb-mcpp here, not to nanopb.

## Setup

You need Python 3.11 or newer, CMake 3.20 or newer, Ninja, a C++20 compiler
and `protoc` (or the `[protoc]` extra, which provides it as a Python module).

```sh
python3 -m venv .venv
.venv/bin/pip install -e ".[test,lint,protoc]"
.venv/bin/pip install pre-commit         # optional: run the linters on commit
.venv/bin/pre-commit install
```

## Tests

Generator and rule checker (pytest; the golden comparison is part of it):

```sh
.venv/bin/pytest -n auto
```

Against another nanopb version, install it from PyPI, or point the generator
at a checkout:

```sh
NANOPB_DIR=/path/to/nanopb .venv/bin/pytest -n auto
```

Runtime, generated code and interoperation with nanopb C (CMake and CTest):

```sh
cmake -S . -B build -G Ninja -DNANOPB_MCPP_BUILD_TESTS=ON \
    -DNANOPB_MCPP_PYTHON=$PWD/.venv/bin/python
cmake --build build -j 4
ctest --test-dir build --output-on-failure -j 4
```

Add `-DNANOPB_MCPP_SANITIZE=ON` for AddressSanitizer and
UndefinedBehaviorSanitizer, `-DNANOPB_MCPP_COVERAGE=ON` for coverage
and `-DNANOPB_MCPP_BUILD_FUZZERS=ON` with Clang for the fuzz targets.

The Zephyr module is tested with twister; see the Zephyr guide in
`docs/zephyr/index.rst`.

## Golden files

`tests/golden/` holds fixture protos and the code generated from them. Every
change of the generated code must show in the golden diff of the pull
request. After changing the generator, update the golden files and review
the diff:

```sh
.venv/bin/python tests/generator/update_golden.py
git diff tests/golden
```

Any change of the generated code needs an entry in `CHANGELOG.md`.

## Coding rules

- Python: formatted and linted with ruff, type-checked with mypy in strict
  mode (`ruff check . && ruff format --check . && mypy`).
- C++: formatted with clang-format and checked with clang-tidy using the
  configuration in the repository. The runtime uses no heap, no exceptions
  and no RTTI, and few standard headers: adding one needs a reason.
- CMake: formatted with gersemi (`.gersemirc`).
- Markdown: checked with markdownlint.
- Every source file starts with the SPDX header:

  ```text
  SPDX-License-Identifier: Zlib
  ```

  Documentation, data and tool configuration do not need it. No file names a
  copyright holder. Check with `python3 .github/scripts/check_spdx.py`.

`pre-commit run --all-files` runs all of these.

## Commits and pull requests

- One logical change per commit; explain the reason in the commit message
  body.
- Every commit must carry a `Signed-off-by` line matching its author, to
  certify the [Developer Certificate of Origin](https://developercertificate.org/)
  (DCO). Add it with `git commit -s`. A required check verifies it.
- Pull requests run the lint, DCO, generator, runtime, cross, compat
  (behaviour suite and cross-validation), fuzz, checker, Zephyr, docs, bench
  and CodeQL workflows. They must be green before merging.
- Update `CHANGELOG.md` (Keep a Changelog format) under `Unreleased`.

### Developer Certificate of Origin

By signing off a commit you certify the following (from
<https://developercertificate.org/>):

```text
Developer Certificate of Origin
Version 1.1

By making a contribution to this project, I certify that:

(a) The contribution was created in whole or in part by me and I
    have the right to submit it under the open source license
    indicated in the file; or

(b) The contribution is based upon previous work that, to the best
    of my knowledge, is covered under an appropriate open source
    license and I have the right under that license to submit that
    work with modifications, whether created in whole or in part
    by me, under the same open source license (unless I am
    permitted to submit under a different license), as indicated
    in the file; or

(c) The contribution was provided directly to me by some other
    person who certified (a), (b) or (c) and I have not modified
    it.

(d) I understand and agree that this project and the contribution
    are public and that a record of the contribution (including all
    personal information I submit with it, including my sign-off) is
    maintained indefinitely and may be redistributed consistent with
    this project or the open source license(s) involved.
```

## Releases

Releases follow Semantic Versioning. Before 1.0, a minor version may change
the generated API; from 1.0, a change of the generated API needs a new major
version. A maintainer releases by updating `CHANGELOG.md`, the version in
`generator/nanopb_mcpp/__init__.py`, `include/nanopb_mcpp/config.hpp`,
`CMakeLists.txt` and `cmake/nanopb_mcpp-config-version.cmake`, and
pushing a tag `v<version>`; the release workflow does the rest.
