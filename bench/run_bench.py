#!/usr/bin/env python3
# SPDX-License-Identifier: Zlib
"""Generate, build and run the benchmark on a Cortex-M33 in QEMU.

Usage: bench/run_bench.py [--set telemetry --set synthetic] [--build DIR] ...

For each message set and library, the script builds Cortex-M33 images with
the first N messages of the set, splits their flash and RAM use by object
file from the linker map, and runs the image with all messages under QEMU
(``mps2-an505``, ``-icount shift=0``) for the round-trip check, the deepest
stack and the instruction counts. It writes ``<output>/<set>.json``, which
``summarize.py`` turns into tables and ``check_budgets.py`` checks.

Libraries: ``null`` (no library, the baseline that is subtracted),
``nanopb_c`` (the reference), ``mcpp`` (the defaults: ``enum_size=nanopb``,
``order=declared``), ``mcpp_int_enums`` (``enum_size=int``), ``mcpp_aligned``
(``order=aligned``), and with ``--with-embeddedproto`` EmbeddedProto,
fetched at run time into the build directory (it is GPLv3 and never part of
this repository).
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

CPU = ["-mcpu=cortex-m33", "-mthumb", "-mfloat-abi=hard", "-mfpu=fpv5-sp-d16"]
COMMON = [*CPU, "-Os", "-ffunction-sections", "-fdata-sections", "-Wall", "-Wno-unused-function"]
CFLAGS = [*COMMON, "-std=c11"]
CXXFLAGS = [
    *COMMON,
    "-std=c++20",
    "-fno-exceptions",
    "-fno-rtti",
    "-fno-threadsafe-statics",
    "-fno-use-cxa-atexit",
]

#: Message sets: proto stem, package, message names, image sizes (message counts).
SETS: dict[str, dict[str, Any]] = {
    "telemetry": {
        "stem": "telemetry",
        "package": "telemetry.v1",
        "messages": [
            "Battery",
            "Ack",
            "StateChange",
            "Measurement",
            "MeasurementBatch",
            "Version",
            "DeviceInfo",
            "Event",
            "EventLog",
            "Command",
            "Status",
            "Empty",
        ],
        "counts": [0, 1, 6, 12],
    },
    "synthetic": {
        "stem": "synthetic",
        "package": "synth.v1",
        "messages": [f"S{i:02d}" for i in range(30)],
        "counts": [0, 1, 10, 20, 30],
    },
}

#: The nanopb-mcpp variants and their generator parameters.
MCPP = {
    "mcpp": "enum_size=nanopb,order=declared",
    "mcpp_int_enums": "enum_size=int,order=declared",
    "mcpp_aligned": "enum_size=nanopb,order=aligned",
}

EMBEDDEDPROTO_GIT = "https://github.com/Embedded-AMS/EmbeddedProto.git"
EMBEDDEDPROTO_TAG = "4.0.0"


@dataclass
class Config:
    build: str
    output: str
    nanopb: str
    gcc: str
    qemu: str
    python: str
    jobs: int
    libs: list[str] = field(default_factory=list)
    embeddedproto: str = ""
    runtime_include: str = os.path.join(ROOT, "include")
    runtime_source: str = os.path.join(ROOT, "src", "runtime.cpp")


def run(cmd: list[str], env: dict[str, str] | None = None, cwd: str = ROOT) -> str:
    r = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, check=False)
    if r.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd)}\n{r.stdout}{r.stderr}")
    return r.stdout


def write_executable(path: str, text: str) -> None:
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    os.chmod(path, 0o755)


def plugins(cfg: Config) -> dict[str, str]:
    """Write the protoc plugin wrappers into the build directory."""
    d = os.path.join(cfg.build, "bin")
    os.makedirs(d, exist_ok=True)
    out = {
        "nanopb": os.path.join(d, "protoc-gen-nanopb"),
        "mcpp": os.path.join(d, "protoc-gen-nanopb_mcpp"),
    }
    write_executable(
        out["nanopb"],
        f"#!/bin/sh\nexec '{cfg.python}' '{cfg.nanopb}/generator/nanopb_generator.py' "
        '--protoc-plugin "$@"\n',
    )
    write_executable(
        out["mcpp"],
        f"#!/bin/sh\nPYTHONPATH='{ROOT}/generator' exec '{cfg.python}' "
        '-m nanopb_mcpp.plugin "$@"\n',
    )
    return out


def count_lines(path: str) -> int:
    with open(path, encoding="utf-8") as f:
        return sum(1 for _ in f)


def protoc(cfg: Config, args: list[str], proto_dir: str) -> None:
    env = dict(os.environ, NANOPB_PB2_TEMP_DIR=cfg.build)
    run([cfg.python, "-m", "grpc_tools.protoc", f"-I{proto_dir}", *args], env=env)


def options_to_embeddedproto(options: str, package: str) -> dict[str, Any]:
    """Convert nanopb bounds to EmbeddedProto's JSON options."""
    out: dict[str, Any] = {package: {}}
    with open(options, encoding="utf-8") as f:
        for raw in f:
            line = re.sub(r"#.*", "", raw).strip()
            if not line:
                continue
            name, _, rest = line.partition(" ")
            msg, fld = name[len(package) + 1 :].rsplit(".", 1)
            vals = {
                k: int(v)
                for k, v in re.findall(r"(max_length|max_size|max_count)\s*:\s*(\d+)", rest)
            }
            length = vals.get("max_length", vals.get("max_size"))
            opts: dict[str, int] = {}
            if "max_count" in vals:
                opts["maxLength"] = vals["max_count"]
                if length is not None:
                    opts["nestedMaxLength"] = length
            elif length is not None:
                opts["maxLength"] = length
            out[package].setdefault(msg, {})[fld] = opts
    return out


def setup_embeddedproto(cfg: Config) -> str:
    """Fetch EmbeddedProto into the build directory; return the protoc plugin."""
    missing = [m for m in ("jinja2", "toposort") if importlib.util.find_spec(m) is None]
    if missing:
        raise RuntimeError(
            f"EmbeddedProto's generator needs the Python packages {', '.join(missing)}: "
            f"{cfg.python} -m pip install Jinja2 toposort"
        )
    src = os.path.join(cfg.build, "EmbeddedProto")
    if not os.path.isdir(src):
        run(["git", "clone", "--depth", "1", "--branch", EMBEDDEDPROTO_TAG, EMBEDDEDPROTO_GIT, src])
    pkg = os.path.join(cfg.build, "eams-pkg")
    if not os.path.isdir(os.path.join(pkg, "EmbeddedProto")):
        shutil.copytree(os.path.join(src, "EmbeddedProto"), os.path.join(pkg, "EmbeddedProto"))
        run(
            [
                cfg.python,
                "-m",
                "grpc_tools.protoc",
                f"-I{pkg}/EmbeddedProto",
                f"--python_out={pkg}/EmbeddedProto",
                "embedded_proto_options.proto",
            ]
        )
    plugin = os.path.join(cfg.build, "bin", "protoc-gen-eams")
    write_executable(
        plugin,
        f"#!/bin/sh\nPYTHONPATH='{pkg}' exec '{cfg.python}' -c "
        "'from EmbeddedProto.main import main_plugin; main_plugin()'\n",
    )
    cfg.embeddedproto = src
    return plugin


def generate(cfg: Config, name: str, sset: dict[str, Any], proto_dir: str) -> dict[str, Any]:
    stem = sset["stem"]
    gen = os.path.join(cfg.build, "gen", name)
    tools = plugins(cfg)
    sizes: dict[str, Any] = {}
    proto = os.path.join(proto_dir, f"{stem}.proto")
    options = os.path.join(proto_dir, f"{stem}.options")

    def timed(lib: str, args: list[str], files: list[str]) -> None:
        os.makedirs(os.path.join(gen, lib), exist_ok=True)
        t0 = time.time()
        protoc(cfg, args, proto_dir)
        paths = [os.path.join(gen, lib, f) for f in files]
        sizes[lib] = {
            "bytes": sum(os.path.getsize(p) for p in paths),
            "lines": sum(count_lines(p) for p in paths),
            "generate_s": round(time.time() - t0, 2),
        }

    timed(
        "nanopb_c",
        [
            f"--plugin=protoc-gen-nanopb={tools['nanopb']}",
            f"--nanopb_out={gen}/nanopb_c",
            f"--nanopb_opt=-f,{options}",
            proto,
        ],
        [f"{stem}.pb.h", f"{stem}.pb.c"],
    )
    for lib, params in MCPP.items():
        if lib not in cfg.libs:
            continue
        timed(
            lib,
            [
                f"--plugin=protoc-gen-nanopb_mcpp={tools['mcpp']}",
                f"--nanopb_mcpp_out={gen}/{lib}",
                f"--nanopb_mcpp_opt={params},nanopb_dir={cfg.nanopb},-f,{options}",
                proto,
            ],
            [f"{stem}.pb.hpp", f"{stem}.pb.cpp"],
        )
    if "embeddedproto" in cfg.libs:
        plugin = setup_embeddedproto(cfg)
        eams_json = os.path.join(gen, f"{stem}.eams.json")
        os.makedirs(gen, exist_ok=True)
        with open(eams_json, "w", encoding="utf-8") as f:
            json.dump(options_to_embeddedproto(options, sset["package"]), f, indent=1)
        timed(
            "embeddedproto",
            [
                f"-I{cfg.embeddedproto}/EmbeddedProto",
                f"--plugin=protoc-gen-eams={plugin}",
                f"--eams_out=options_file={eams_json}:{gen}/embeddedproto",
                proto,
            ],
            [f"{stem}.h"],
        )
    os.makedirs(os.path.join(gen, "py"), exist_ok=True)
    protoc(cfg, [f"--python_out={gen}/py", proto], proto_dir)
    run(
        [
            cfg.python,
            os.path.join(HERE, "make_vectors.py"),
            os.path.join(gen, "py"),
            f"{stem}_pb2",
            options,
            os.path.join(gen, "vectors.h"),
            *sset["messages"],
        ]
    )
    return sizes


def parse_map(path: str) -> dict[str, dict[str, int]]:
    """Return {object: {"flash": n, "ram": n}} for the sections kept in the image."""
    usage: dict[str, dict[str, int]] = {}
    started = False
    out_sec: str | None = None
    line_re = re.compile(r"^\s+(0x[0-9a-f]+)\s+(0x[0-9a-f]+)\s+(\S.*)$")
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.startswith("Linker script and memory map"):
                started = True
                continue
            if not started:
                continue
            m = re.match(r"^(\.[\w.]+)\s", line) or re.match(r"^(\.[\w.]+)$", line.rstrip())
            if m and not line.startswith(" "):
                out_sec = m.group(1)
                continue
            m = line_re.match(line)
            if not m or out_sec is None:
                continue
            addr, size, obj = int(m.group(1), 16), int(m.group(2), 16), m.group(3).strip()
            if size == 0 or obj.startswith("*fill*") or "=" in obj:
                continue
            if not (".o" in obj or ".a(" in obj):
                continue
            base = os.path.basename(obj)
            if ".a(" in obj:
                base = os.path.basename(obj.split("(")[0]) + ":" + obj.split("(")[-1].rstrip(")")
            u = usage.setdefault(base, {"flash": 0, "ram": 0})
            if out_sec.startswith((".bss", ".tbss", ".noinit")):
                u["ram"] += size
            elif out_sec.startswith((".data", ".tdata")):
                u["ram"] += size
                u["flash"] += size
            elif addr < 0x38000000:
                u["flash"] += size
    return usage


def categorize(usage: dict[str, dict[str, int]], stem: str) -> dict[str, int]:
    cat = {
        "runtime": 0,
        "generated": 0,
        "adapter": 0,
        "harness": 0,
        "libc_other": 0,
        "libstdcxx": 0,
    }
    for obj, u in usage.items():
        if obj in ("pb_common.o", "pb_encode.o", "pb_decode.o", "runtime.o"):
            cat["runtime"] += u["flash"]
        elif obj in (f"{stem}.pb.o", f"{stem}.mcpp.o"):
            cat["generated"] += u["flash"]
        elif obj.startswith("adapt"):
            cat["adapter"] += u["flash"]
        elif obj.startswith(("libstdc++", "libsupc++")):
            cat["libstdcxx"] += u["flash"]
        elif obj == "harness.o":
            cat["harness"] += u["flash"]
        else:
            cat["libc_other"] += u["flash"]
    cat["library_total"] = cat["runtime"] + cat["generated"] + cat["adapter"]
    return cat


def linker_script(cfg: Config) -> str:
    """Write picolibc's linker script with .ARM.extab/.ARM.exidx kept, as in Zephyr."""
    sysroot = run([cfg.gcc + "gcc", "-print-sysroot"]).strip()
    candidates = [
        os.path.join(sysroot, "lib", "picolibc.ld"),
        os.path.join(os.path.dirname(cfg.gcc), "..", "arm-zephyr-eabi", "lib", "picolibc.ld"),
    ]
    src = next((c for c in candidates if os.path.isfile(c)), None)
    if src is None:
        raise RuntimeError(f"picolibc.ld not found in {candidates}")
    with open(src, encoding="utf-8") as f:
        text = f.read()
    text = text.replace("\t\t*(.ARM.extab* .gnu.linkonce.armextab.*)\n\t\t*(.ARM.exidx*)\n", "")
    keep = (
        "\t/* Kept, as Zephyr's ARM linker script does, for the C++ library unwinder. */\n"
        "\t.ARM.extab : { *(.ARM.extab* .gnu.linkonce.armextab.*) } >flash AT>flash :text\n"
        "\t.ARM.exidx : {\n\t\tPROVIDE(__exidx_start = .);\n\t\t*(.ARM.exidx*)\n"
        "\t\tPROVIDE(__exidx_end = .);\n\t} >flash AT>flash :text\n\n"
    )
    anchor = text.find("\t.data :")
    if anchor < 0:
        anchor = text.find(".data :")
    text = text[:anchor] + keep + text[anchor:]
    out = os.path.join(cfg.build, "picolibc-exidx.ld")
    with open(out, "w", encoding="utf-8") as f:
        f.write(text)
    return out


def build_variant(  # noqa: PLR0917
    cfg: Config, name: str, sset: dict[str, Any], lib: str, n: int, ld: str
) -> dict[str, Any]:
    stem = sset["stem"]
    vdir = os.path.join(cfg.build, "variants", name, lib, f"n{n:02d}")
    os.makedirs(vdir, exist_ok=True)
    msgs = sset["messages"][:n]
    c_prefix = sset["package"].replace(".", "_") + "_"
    cpp_ns = "::" + sset["package"].replace(".", "::") + "::"
    with open(os.path.join(vdir, "bench_list.h"), "w", encoding="utf-8") as f:
        f.write("#pragma once\n")
        f.write(f"#define BENCH_MESSAGES(X) {' '.join(f'X({m})' for m in msgs)}\n")
        f.write(f"#define BENCH_C_TYPE(M) {c_prefix}##M\n")
        f.write(f"#define BENCH_C_FIELDS(M) {c_prefix}##M##_fields\n")
        f.write(f"#define BENCH_CPP_TYPE(M) {cpp_ns} M\n#define BENCH_EAMS_TYPE(M) {cpp_ns} M\n")
    gen = os.path.join(cfg.build, "gen", name)
    shutil.copy(os.path.join(gen, "vectors.h"), os.path.join(vdir, "vectors.h"))
    inc = [f"-I{vdir}", f"-I{cfg.nanopb}"]
    objs: list[str] = []
    compile_s = 0.0

    def cc(src: str, obj: str, flags: list[str]) -> None:
        nonlocal compile_s
        t0 = time.time()
        tool = "gcc" if src.endswith(".c") else "g++"
        run([cfg.gcc + tool, *flags, "-c", src, "-o", obj])
        compile_s += time.time() - t0
        objs.append(obj)

    cc(os.path.join(HERE, "harness.cpp"), os.path.join(vdir, "harness.o"), CXXFLAGS + inc)
    if lib == "nanopb_c" or lib in MCPP:
        for c in ("pb_common", "pb_encode", "pb_decode"):
            cc(os.path.join(cfg.nanopb, c + ".c"), os.path.join(vdir, c + ".o"), CFLAGS + inc)
    adapter_s = 0.0
    if lib == "nanopb_c":
        g = os.path.join(gen, "nanopb_c")
        cc(
            os.path.join(g, f"{stem}.pb.c"),
            os.path.join(vdir, f"{stem}.pb.o"),
            [*CFLAGS, *inc, f"-I{g}"],
        )
        before = compile_s
        cc(
            os.path.join(HERE, "adapt_nanopb_c.cpp"),
            os.path.join(vdir, "adapt.o"),
            [*CXXFLAGS, *inc, f"-I{g}", f'-DBENCH_C_HEADER="{stem}.pb.h"'],
        )
        adapter_s = compile_s - before
    elif lib in MCPP:
        g = os.path.join(gen, lib)
        flags = [*CXXFLAGS, *inc, f"-I{cfg.runtime_include}", f"-I{g}"]
        cc(os.path.join(g, f"{stem}.pb.cpp"), os.path.join(vdir, f"{stem}.mcpp.o"), flags)
        cc(cfg.runtime_source, os.path.join(vdir, "runtime.o"), flags)
        before = compile_s
        cc(
            os.path.join(HERE, "adapt_mcpp.cpp"),
            os.path.join(vdir, "adapt.o"),
            [*flags, f'-DBENCH_CPP_HEADER="{stem}.pb.hpp"'],
        )
        adapter_s = compile_s - before
    elif lib == "null":
        cc(os.path.join(HERE, "adapt_null.cpp"), os.path.join(vdir, "adapt.o"), CXXFLAGS + inc)
    elif lib == "embeddedproto":
        before = compile_s
        src = cfg.embeddedproto
        cc(
            os.path.join(HERE, "adapt_embeddedproto.cpp"),
            os.path.join(vdir, "adapt.o"),
            [
                *CXXFLAGS,
                *inc,
                f"-I{src}/src/EmbeddedProto",
                f"-I{src}/src",
                f"-I{gen}/embeddedproto",
                f'-DBENCH_EAMS_HEADER="{stem}.h"',
            ],
        )
        adapter_s = compile_s - before
    else:
        raise ValueError(lib)

    elf = os.path.join(vdir, "bench.elf")
    mapf = os.path.join(vdir, "bench.map")
    ldflags = [
        *CPU,
        "--specs=picolibc.specs",
        "--oslib=semihost",
        "-T",
        ld,
        "-Wl,--gc-sections",
        "-Wl,--defsym=__flash=0x10000000",
        "-Wl,--defsym=__flash_size=0x400000",
        "-Wl,--defsym=__ram=0x38000000",
        "-Wl,--defsym=__ram_size=0x200000",
        "-Wl,--defsym=__stack_size=0x4000",
    ]
    run([cfg.gcc + "g++", *objs, *ldflags, f"-Wl,-Map={mapf}", "-o", elf])
    usage = parse_map(mapf)
    result: dict[str, Any] = {
        "set": name,
        "lib": lib,
        "n": n,
        "categories": categorize(usage, stem),
        "objects": usage,
        "adapter_compile_s": round(adapter_s, 2),
        "flash_total": sum(u["flash"] for u in usage.values()),
        "ram_total": sum(u["ram"] for u in usage.values()),
    }
    if n == len(sset["messages"]) and lib != "null":
        result["run"] = run_qemu(cfg, elf, os.path.join(vdir, "qemu.log"))
        if any(not m["match"] and m["dec"] == 0 for m in result["run"]["messages"].values()):
            sem = run(
                [
                    cfg.python,
                    os.path.join(HERE, "semantic_diff.py"),
                    os.path.join(gen, "py"),
                    f"{stem}_pb2",
                    os.path.join(vdir, "qemu.log"),
                ]
            )
            for line in sem.splitlines():
                msg, _, verdict = line.partition(": ")
                if msg in result["run"]["messages"]:
                    result["run"]["messages"][msg]["semantic"] = verdict
    return result


def run_qemu(cfg: Config, elf: str, log: str) -> dict[str, Any]:
    cmd = [
        cfg.qemu,
        "-machine",
        "mps2-an505",
        "-cpu",
        "cortex-m33",
        "-nographic",
        "-monitor",
        "none",
        "-serial",
        "none",
        "-semihosting-config",
        "enable=on,target=native",
        "-icount",
        "shift=0",
        "-kernel",
        elf,
    ]
    with open(log, "w", encoding="utf-8") as logf:
        r = subprocess.run(
            cmd,
            stdout=logf,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            timeout=300,
            check=False,
        )
    with open(log, encoding="utf-8", errors="replace") as f:
        text = f.read()
    out: dict[str, Any] = {"exit": r.returncode, "messages": {}, "log": text[-4000:]}
    cal = re.search(r"CAL ticks=(\d+) insns=(\d+)", text)
    ipt = int(cal.group(2)) / int(cal.group(1)) if cal else None
    out["insns_per_tick"] = ipt
    for m in re.finditer(r"^MSG (\S+) (.*)$", text, re.M):
        kv = {k: int(v) for k, v in (x.split("=") for x in m.group(2).split())}
        if ipt:
            kv["dec_insns"] = round(kv["dec_ticks"] * ipt / kv["iters"])
            kv["enc_insns"] = round(kv["enc_ticks"] * ipt / kv["iters"])
        out["messages"][m.group(1)] = kv
    return out


def main(argv: list[str] | None = None) -> int:
    ws = os.path.dirname(ROOT)
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument(
        "--set", dest="sets", action="append", choices=list(SETS), help="message set (repeatable)"
    )
    p.add_argument("--build", default=os.path.join(ROOT, "build", "bench"), help="build directory")
    p.add_argument("--output", help="results directory (default: <build>/results)")
    p.add_argument(
        "--nanopb",
        default=os.environ.get("NANOPB_DIR", os.path.join(ws, "modules", "lib", "nanopb")),
        help="nanopb checkout: C runtime and generator of both nanopb C and nanopb-mcpp",
    )
    p.add_argument(
        "--toolchain",
        default=os.environ.get(
            "BENCH_TOOLCHAIN",
            os.path.expanduser("~/zephyr-sdk-1.0.1/gnu/arm-zephyr-eabi/bin/arm-zephyr-eabi-"),
        ),
        help="GCC prefix of a toolchain with picolibc",
    )
    p.add_argument("--qemu", default="qemu-system-arm")
    p.add_argument(
        "--runtime-include",
        default=os.path.join(ROOT, "include"),
        help="runtime include directory, to compare a changed runtime (A/B)",
    )
    p.add_argument(
        "--runtime-source",
        default=os.path.join(ROOT, "src", "runtime.cpp"),
        help="runtime source file, to compare a changed runtime (A/B)",
    )
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument(
        "--with-embeddedproto",
        action="store_true",
        help="also measure EmbeddedProto (GPLv3, fetched)",
    )
    args = p.parse_args(argv)
    build = os.path.abspath(args.build)
    libs = ["null", "nanopb_c", *MCPP]
    if args.with_embeddedproto:
        libs.append("embeddedproto")
    cfg = Config(
        build=build,
        output=os.path.abspath(args.output or os.path.join(build, "results")),
        nanopb=os.path.abspath(args.nanopb),
        gcc=args.toolchain,
        qemu=args.qemu,
        python=sys.executable,
        jobs=args.jobs,
        libs=libs,
        runtime_include=os.path.abspath(args.runtime_include),
        runtime_source=os.path.abspath(args.runtime_source),
    )
    os.makedirs(cfg.output, exist_ok=True)
    ld = linker_script(cfg)
    for name in args.sets or list(SETS):
        sset = SETS[name]
        if name == "synthetic":
            proto_dir = os.path.join(build, "proto")
            os.makedirs(proto_dir, exist_ok=True)
            run(
                [
                    cfg.python,
                    os.path.join(HERE, "gen_synthetic.py"),
                    proto_dir,
                    str(len(sset["messages"])),
                ]
            )
        else:
            proto_dir = os.path.join(HERE, "proto")
        gen_sizes = generate(cfg, name, sset, proto_dir)
        jobs = [(lib, n) for lib in libs for n in sset["counts"]]
        results: list[dict[str, Any]] = []
        with cf.ThreadPoolExecutor(cfg.jobs) as ex:
            futs = {
                ex.submit(build_variant, cfg, name, sset, lib, n, ld): (lib, n) for lib, n in jobs
            }
            for fut in cf.as_completed(futs):
                lib, n = futs[fut]
                try:
                    results.append(fut.result())
                    print(f"built {name} {lib} n={n}", file=sys.stderr)
                except Exception as e:  # report and continue with the other variants
                    print(f"FAILED {name} {lib} n={n}: {e}", file=sys.stderr)
                    results.append({"set": name, "lib": lib, "n": n, "error": str(e)[-3000:]})
        results.sort(key=lambda r: (libs.index(r["lib"]), r["n"]))
        out = os.path.join(cfg.output, f"{name}.json")
        with open(out, "w", encoding="utf-8") as f:
            json.dump({"generated": gen_sizes, "variants": results}, f, indent=1)
        print(f"wrote {out}", file=sys.stderr)
        if any("error" in r for r in results):
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
