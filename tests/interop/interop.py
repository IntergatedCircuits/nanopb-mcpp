#!/usr/bin/env python3
# SPDX-License-Identifier: Zlib
"""Generate and check the interoperation test with nanopb C and Google's protobuf.

``interop.py generate`` fills one message of each fixture type with Google's
Python protobuf, within the bounds nanopb_mcpp's model reports, encodes it,
and writes a C++ program that

- compares the descriptor of each type with nanopb C's, field by field,
- asserts that ``max_encoded_size`` equals nanopb C's ``_size``,
- decodes each vector with nanopb C and with nanopb-mcpp, encodes it again with
  both, and compares the octets in both directions,
- prints nanopb_mcpp's encoding of each vector.

``interop.py check`` runs the program and parses each printed encoding with
Google's protobuf; it must equal the message the vector was made from.
Field order and map order are compared by content, not by octets.

The program includes nanopb C's headers, generated with ``--cpp-descriptors``,
and nanopb_mcpp's headers in one translation unit.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from google.protobuf import descriptor_pb2, descriptor_pool, message_factory
from google.protobuf.descriptor import FieldDescriptor

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "generator"))

from nanopb_mcpp.adapter import Nanopb  # noqa: E402
from nanopb_mcpp.model import Kind, Message, Rules, Schema  # noqa: E402
from nanopb_mcpp.naming import CppNames  # noqa: E402

INT_RANGES = {
    "int8_t": (-(2**7), 2**7 - 1),
    "uint8_t": (0, 2**8 - 1),
    "int16_t": (-(2**15), 2**15 - 1),
    "uint16_t": (0, 2**16 - 1),
    "int32_t": (-(2**31), 2**31 - 1),
    "uint32_t": (0, 2**32 - 1),
    "int64_t": (-(2**63), 2**63 - 1),
    "uint64_t": (0, 2**64 - 1),
}


def descriptor_set(
    root: Path, files: list[str], include: list[str]
) -> descriptor_pb2.FileDescriptorSet:
    import grpc_tools
    from grpc_tools import protoc

    wkt = Path(grpc_tools.__file__).parent / "_proto"
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "set.pb")
        args = ["protoc", f"-I{root}", *[f"-I{d}" for d in include], f"-I{wkt}"]
        args += [
            "--include_imports",
            "--include_source_info",
            f"--descriptor_set_out={out}",
            *files,
        ]
        if protoc.main(args) != 0:
            raise SystemExit("protoc failed")
        return descriptor_pb2.FileDescriptorSet.FromString(Path(out).read_bytes())


def load(
    root: Path, files: list[str], include: list[str]
) -> tuple[Schema, Any, descriptor_pb2.FileDescriptorSet]:
    nanopb = Nanopb(os.environ.get("NANOPB_DIR") or None)
    # parsed after nanopb is loaded, so that the (nanopb) options are resolved
    fds = descriptor_set(root, files, include)
    options = nanopb.process_cmdline([f"-I{root}", f"-I{REPO / 'proto'}"])
    schema = nanopb.build_schema(list(fds.file), options, files)
    pool = descriptor_pool.DescriptorPool()
    for f in fds.file:
        pool.Add(f)

    class Classes:
        def __getitem__(self, name: str) -> Any:
            return message_factory.GetMessageClass(pool.FindMessageTypeByName(name))

    return schema, Classes(), fds


class Filler:
    """Fill a Python message with random values within nanopb_mcpp's bounds."""

    def __init__(self, schema: Schema, seed: int) -> None:
        self.schema = schema
        self.rng = random.Random(seed)

    def scalar(self, fd: Any, ctype: str) -> Any:
        r = self.rng
        t = fd.type
        if t == FieldDescriptor.TYPE_BOOL:
            return True
        if t == FieldDescriptor.TYPE_ENUM:
            values = [v.number for v in fd.enum_type.values if v.number != 0]
            return r.choice(values or [0])
        if t == FieldDescriptor.TYPE_FLOAT:
            return r.choice([12.5, -3.25, 1013.0])
        if t == FieldDescriptor.TYPE_DOUBLE:
            return r.choice([1.0e300, -2.5, 0.125])
        lo, hi = INT_RANGES[ctype]
        while True:
            v = r.choice([r.randint(lo, hi), r.randint(max(lo, -300), min(hi, 300))])
            if v != 0:
                return v

    def text(self, fd: Any, size: int, fixed: bool) -> Any:
        r = self.rng
        n = size if fixed else r.randint(1, max(1, size))
        if fd.type == FieldDescriptor.TYPE_STRING:
            return "".join(r.choice("abcdefghijklmnopqrstuvwxyz.-0123456789") for _ in range(n))
        return bytes(r.randrange(1, 256) for _ in range(n))

    def fill(self, msg: Any, model: Message, depth: int = 0) -> Any:
        fields = {f.name: f for f in model.all_fields()}
        chosen = {o.name: self.rng.choice(o.fields).name for o in model.oneofs()}
        for fd in msg.DESCRIPTOR.fields:
            f = fields.get(fd.name)
            if f is None:
                continue
            if f.oneof is not None and chosen[f.oneof] != f.name:
                continue
            sub = self.schema.messages.get(f.type_name) if f.kind is Kind.MESSAGE else None
            if sub is not None and sub.map_entry:
                self.fill_map(getattr(msg, fd.name), fd, sub, f.max_count or 1)
                continue
            if f.rules in (Rules.REPEATED, Rules.FIXARRAY):
                cap = f.max_count or 1
                n = cap if f.rules is Rules.FIXARRAY else self.rng.randint(1, min(cap, 64))
                target = getattr(msg, fd.name)
                for _ in range(n):
                    if sub is not None:
                        self.fill(target.add(), sub, depth + 1)
                    elif f.kind in (Kind.STRING, Kind.BYTES, Kind.FIXED_BYTES):
                        target.append(self.text(fd, f.max_size or 0, f.kind is Kind.FIXED_BYTES))
                    else:
                        target.append(self.scalar(fd, f.ctype))
                continue
            if sub is not None:
                child = getattr(msg, fd.name)
                child.SetInParent()
                self.fill(child, sub, depth + 1)
            elif f.kind in (Kind.STRING, Kind.BYTES, Kind.FIXED_BYTES):
                if f.max_size:
                    setattr(msg, fd.name, self.text(fd, f.max_size, f.kind is Kind.FIXED_BYTES))
            else:
                setattr(msg, fd.name, self.scalar(fd, f.ctype))
        return msg

    def fill_map(self, target: Any, fd: Any, entry: Message, cap: int) -> None:
        kf = next(f for f in entry.all_fields() if f.number == 1)
        vf = next(f for f in entry.all_fields() if f.number == 2)
        kd = fd.message_type.fields_by_name["key"]
        vd = fd.message_type.fields_by_name["value"]
        for _ in range(self.rng.randint(1, cap)):
            if kf.kind is Kind.STRING:
                key: Any = self.text(kd, kf.max_size or 1, False)
            else:
                key = self.scalar(kd, kf.ctype)
            if key in target:
                continue
            if vf.kind is Kind.MESSAGE:
                self.fill(target[key], self.schema.messages[vf.type_name])
            elif vf.kind in (Kind.STRING, Kind.BYTES):
                target[key] = self.text(vd, vf.max_size or 1, False)
            else:
                target[key] = self.scalar(vd, vf.ctype)


def types(schema: Schema, files: list[str]) -> list[Message]:
    return [m for name in files for m in schema.files[name].messages if not m.map_entry]


def cmd_generate(args: argparse.Namespace) -> int:
    root = Path(args.root)
    schema, classes, _ = load(root, args.files, args.include)
    names = CppNames(schema)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    filler = Filler(schema, 4711)
    vectors = {}
    for m in types(schema, args.files):
        msg = filler.fill(classes[m.full_name](), m)
        vectors[m.full_name] = msg.SerializeToString().hex()
    (out / "vectors.json").write_text(json.dumps(vectors, indent=1, sort_keys=True))

    lines = [
        "// Generated by tests/interop/interop.py. Do not edit.",
        "#include <cstddef>",
        "#include <cstdint>",
        "#include <cstdio>",
        "#include <cstring>",
        "#include <pb_decode.h>",
        "#include <pb_encode.h>",
        "#include <nanopb_mcpp/runtime.hpp>",
    ]
    for name in args.files:
        lines.append(f'#include "{name[:-6]}.pb.h"')
    lines.append("NANOPB_MCPP_SUPPRESS_DEPRECATED_BEGIN")
    for name in args.files:
        lines.append(f'#include "{name[:-6]}.pb.hpp"')
    lines.append('#include "interop_check.hpp"')
    lines.append("")
    for m in types(schema, args.files):
        q, c = names.qualified(m.full_name), m.c_name
        lines.append(
            f'static_assert({q}::max_encoded_size == {c}_size, "{m.full_name}: max_encoded_size");'
        )
    lines.append("")
    lines.append("int main() {")
    lines.append("  int failures = 0;")
    for m in types(schema, args.files):
        q, c = names.qualified(m.full_name), m.c_name
        data = bytes.fromhex(vectors[m.full_name])
        body = ", ".join(f"0x{b:02x}" for b in data) or "0"
        lines.append("  {")
        lines.append(f"    static const std::uint8_t vec[] = {{{body}}};")
        lines.append(
            f'    failures += npbm::compare_descriptors("{m.full_name}", &{c}_msg, '
            f"::nanopb::MessageDescriptor<{q}>::fields(), {str(args.enum_size == 'int').lower()});"
        )
        lines.append(
            f'    failures += npbm::round_trip<{q}, {c}>("{m.full_name}", &{c}_msg, '
            f"vec, {len(data)});"
        )
        lines.append("  }")
    lines.append('  std::printf("FAILURES %d\\n", failures);')
    lines.append("  return failures != 0;")
    lines.append("}")
    lines.append("NANOPB_MCPP_SUPPRESS_DEPRECATED_END")
    (out / "interop_main.cpp").write_text("\n".join(lines) + "\n")
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    root = Path(args.root)
    _, classes, _ = load(root, args.files, args.include)
    vectors = json.loads(Path(args.vectors).read_text())
    proc = subprocess.run([args.binary], capture_output=True, text=True, check=False)
    sys.stdout.write(proc.stdout)
    sys.stderr.write(proc.stderr)
    bad = 0 if proc.returncode == 0 else 1
    seen = set()
    for line in proc.stdout.splitlines():
        if not line.startswith("MSG "):
            continue
        _, name, hexdata = [*line.split(" ", 2), ""][:3]
        seen.add(name)
        want = classes[name]()
        want.ParseFromString(bytes.fromhex(vectors[name]))
        got = classes[name]()
        got.ParseFromString(bytes.fromhex(hexdata.strip()))
        if got != want:
            bad += 1
            print(f"{name}: content differs\n  got  {got}\n  want {want}")
    missing = set(vectors) - seen
    if missing:
        bad += 1
        print(f"no output for {sorted(missing)}")
    print("interop check:", "FAILED" if bad else f"{len(seen)} types identical")
    return 1 if bad else 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("generate", "check"):
        s = sub.add_parser(name)
        s.add_argument("--root", required=True)
        s.add_argument("--include", action="append", default=[])
        s.add_argument("--files", nargs="+", required=True)
    g = sub.choices["generate"]
    g.add_argument("--out", required=True)
    g.add_argument("--enum-size", default="int")
    c = sub.choices["check"]
    c.add_argument("--binary", required=True)
    c.add_argument("--vectors", required=True)
    args = p.parse_args()
    return cmd_generate(args) if args.cmd == "generate" else cmd_check(args)


if __name__ == "__main__":
    sys.exit(main())
