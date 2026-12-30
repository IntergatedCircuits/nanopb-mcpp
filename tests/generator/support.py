# SPDX-License-Identifier: Zlib
"""Compile .proto files and run the plugin in-process, for the generator tests."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from google.protobuf import descriptor_pb2
from google.protobuf.compiler import plugin_pb2

REPO = Path(__file__).resolve().parents[2]
GOLDEN = REPO / "tests" / "golden"
EXPECTED = GOLDEN / "expected"
SHIPPED_PROTO = REPO / "proto"


def wkt_include() -> str:
    """Return the directory with google/protobuf/*.proto: grpcio-tools', else protoc's."""
    try:
        import grpc_tools
    except ImportError:
        protoc = shutil.which("protoc")
        assert protoc, "neither grpcio-tools nor protoc is installed"
        return str(Path(protoc).resolve().parent.parent / "include")
    return str(Path(grpc_tools.__file__).parent / "_proto")


def nanopb_proto_dir() -> str:
    """Return the directory with nanopb.proto of the nanopb the tests use."""
    if os.environ.get("NANOPB_DIR"):
        return str(Path(os.environ["NANOPB_DIR"]) / "generator" / "proto")
    import nanopb

    return str(Path(nanopb.__file__).parent / "generator" / "proto")


def descriptor_set(
    files: Sequence[str], import_dirs: Sequence[str | Path]
) -> descriptor_pb2.FileDescriptorSet:
    """Compile `files` with grpcio-tools' protoc (else protoc) and return the descriptor set."""
    with tempfile.TemporaryDirectory(prefix="nanopb_mcpp-test-") as tmp:
        out = os.path.join(tmp, "set.pb")
        args = ["protoc"]
        args += [f"-I{d}" for d in import_dirs]
        args += [f"-I{nanopb_proto_dir()}", f"-I{wkt_include()}"]
        args += ["--include_imports", "--include_source_info", f"--descriptor_set_out={out}"]
        args += list(files)
        try:
            from grpc_tools import protoc

            rc = protoc.main(args)
        except ImportError:
            rc = subprocess.run(
                [shutil.which("protoc") or "protoc", *args[1:]], check=False
            ).returncode
        if rc != 0:
            raise RuntimeError(f"protoc failed ({rc}): {' '.join(args)}")
        return descriptor_pb2.FileDescriptorSet.FromString(Path(out).read_bytes())


def request(
    files: Sequence[str], import_dirs: Sequence[str | Path], parameter: str = ""
) -> plugin_pb2.CodeGeneratorRequest:
    fds = descriptor_set(files, import_dirs)
    req = plugin_pb2.CodeGeneratorRequest()
    req.file_to_generate.extend(files)
    req.parameter = parameter
    req.proto_file.extend(fds.file)
    return req


def generate(
    files: Sequence[str], import_dirs: Sequence[str | Path], parameter: str = ""
) -> plugin_pb2.CodeGeneratorResponse:
    """Run the plugin in-process and return its response."""
    from nanopb_mcpp import plugin

    return plugin.generate(request(files, import_dirs, parameter))


def outputs(resp: plugin_pb2.CodeGeneratorResponse) -> dict[str, str]:
    assert not resp.error, resp.error
    return {f.name: f.content for f in resp.file}


@dataclass
class Case:
    """One generation run of the golden corpus."""

    name: str
    root: Path
    files: list[str]
    params: list[str] = field(default_factory=list)
    options_dirs: list[Path] = field(default_factory=list)
    enum_sizes: tuple[str, ...] = ("int", "nanopb")
    #: nanopb options the case needs; it is skipped with releases that lack them
    needs_options: tuple[str, ...] = ()

    def supported(self) -> bool:
        from nanopb_mcpp.adapter import Nanopb

        nanopb = Nanopb(os.environ.get("NANOPB_DIR") or None)
        return all(nanopb.has_option(o) for o in self.needs_options)

    def parameter(self, enum_size: str) -> str:
        opts = [f"enum_size={enum_size}", *self.params]
        opts += [f"-I{self.root}"] + [f"-I{d}" for d in self.options_dirs]
        opts.append(f"-I{SHIPPED_PROTO}")
        return ",".join(opts)

    def run(self, enum_size: str) -> dict[str, str]:
        return outputs(generate(self.files, [self.root], self.parameter(enum_size)))


def _protos(root: Path) -> list[str]:
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*.proto"))


CASES = [
    Case(
        "naming",
        GOLDEN / "naming",
        ["bench/common/v1/common.proto", "bench/device/v1/device.proto"],
    ),
    Case("features", GOLDEN / "features", _protos(GOLDEN / "features")),
    Case(
        "intsize",
        GOLDEN / "intsize",
        ["fx/intsize/v1/intsize.proto"],
        needs_options=("enum_intsize",),
    ),
    Case(
        "aligned",
        GOLDEN / "features",
        ["fx/scalars/v1/scalars.proto", "fx/enums/v1/enums.proto"],
        params=["order=aligned"],
    ),
    # b.proto imports a.proto, whose options file is not on the options path
    # here: the sizes of a's messages are not known and max_encoded_size of b's
    # messages refers to them by name.
    Case("extsize_b", GOLDEN / "extsize", ["ext/b/v1/b.proto"]),
    Case(
        "extsize_a",
        GOLDEN / "extsize",
        ["ext/a/v1/a.proto"],
        options_dirs=[GOLDEN / "extsize" / "a_options"],
    ),
]
