# Benchmark

Flash, RAM, deepest stack and instruction counts of nanopb-mcpp against
nanopb C, on a Cortex-M33 in QEMU with deterministic instruction counting.
The method and the current results are in `docs/performance.rst`.

## Requirements

- Python with the package installed (`pip install -e ".[protoc]"`)
- A GCC for `arm-*-eabi` with picolibc, such as the Zephyr SDK's
  `arm-zephyr-eabi` toolchain
- `qemu-system-arm` with the `mps2-an505` machine
- A nanopb checkout; both generators and the C runtime use it

## Running

```sh
python bench/run_bench.py --build build/bench --nanopb /path/to/nanopb \
    --toolchain ~/zephyr-sdk-1.0.1/gnu/arm-zephyr-eabi/bin/arm-zephyr-eabi-
python bench/summarize.py build/bench/results
python bench/check_budgets.py build/bench/results
```

`--set telemetry` or `--set synthetic` selects one message set.
`--with-embeddedproto` also measures EmbeddedProto, which the script clones
into the build directory; it is under GPLv3 and is never committed here.
Its generator needs the Python packages `Jinja2` and `toposort`.
`--runtime-include` and `--runtime-source` build the nanopb-mcpp variants
with a changed runtime, for an A/B comparison.

## Files

| File | Content |
| ---- | ------- |
| `harness.cpp` | Round trip, stack and instruction measurement, the same for every library |
| `adapt_*.cpp` | One adapter per library; `adapt_null.cpp` is the image without a library |
| `proto/telemetry.*` | The 12-message device interface set |
| `gen_synthetic.py` | The 30-message synthetic set, from a fixed seed |
| `make_vectors.py` | Test vectors from Google's Python protobuf |
| `run_bench.py` | Generates, builds and runs everything, writes `<set>.json` |
| `summarize.py` | Markdown or reStructuredText tables |
| `check_budgets.py` | The performance budgets; exits 1 when one is exceeded |
| `semantic_diff.py` | Tells byte-order differences from content differences |
