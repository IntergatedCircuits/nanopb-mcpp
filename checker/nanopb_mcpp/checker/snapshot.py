# SPDX-License-Identifier: Zlib
"""Load one revision of a schema: descriptors, nanopb model and source locations.

A revision comes from proto files (compiled in-process with ``grpc_tools``),
or from a ``FileDescriptorSet`` with source info, plus the nanopb options
files. A baseline revision may also come from a git reference or a
directory laid out like the working directory: relative paths of the
command line are then taken relative to that tree.
"""

from __future__ import annotations

import contextlib
import io
import os
import subprocess
import tarfile
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

from google.protobuf import descriptor_pb2

from nanopb_mcpp import model
from nanopb_mcpp.adapter import Nanopb
from nanopb_mcpp.errors import UserError, UserErrors

# descriptor.proto field numbers of the paths used for source locations
_FILE_MESSAGE, _FILE_ENUM, _FILE_PACKAGE, _FILE_SYNTAX = 4, 5, 2, 12
_MSG_FIELD, _MSG_NESTED, _MSG_ENUM, _MSG_ONEOF = 2, 3, 4, 8
_ENUM_VALUE = 2

_SKIP_DIRS = {"build", "node_modules", "__pycache__"}


class InputError(Exception):
    """Report inputs that cannot be read: a missing file, a protoc error, a bad reference."""


@dataclass
class Inputs:
    """Name the files of one revision, as given on the command line or in the config."""

    proto_paths: list[str] = field(default_factory=list)
    files: list[str] = field(default_factory=list)
    options_files: list[str] = field(default_factory=list)
    options_paths: list[str] = field(default_factory=list)
    nanopb_args: list[str] = field(default_factory=list)
    descriptor_set: str | None = None
    nanopb_dir: str | None = None


@dataclass
class Element:
    """Point at a message, enum or field descriptor of a file."""

    file: str
    path: tuple[int, ...]
    desc: Any


@contextlib.contextmanager
def _chdir(path: str) -> Iterator[None]:
    old = os.getcwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(old)


def _protoc_includes(nanopb: Nanopb) -> list[str]:
    out = []
    try:
        import grpc_tools

        out.append(os.path.join(os.path.dirname(grpc_tools.__file__), "_proto"))
    except ImportError:  # pragma: no cover - grpcio-tools is required for .proto input
        pass
    out.append(os.path.join(os.path.dirname(nanopb.npg.__file__), "proto"))
    return [d for d in out if os.path.isdir(d)]


def _compile(
    names: list[str], proto_paths: list[str], nanopb: Nanopb, workdir: str
) -> descriptor_pb2.FileDescriptorSet:
    try:
        from grpc_tools import protoc
    except ImportError as e:
        raise InputError(
            "compiling .proto files needs the Python package 'grpcio-tools' "
            "(pip install 'nanopb-mcpp[protoc]'), or give --descriptor-set"
        ) from e
    out = os.path.join(workdir, "schema.binpb")
    args = ["protoc"]
    args += [f"-I{p}" for p in proto_paths]
    args += [f"-I{p}" for p in _protoc_includes(nanopb)]
    args += ["--include_imports", "--include_source_info", f"--descriptor_set_out={out}", *names]
    rc = protoc.main(args)
    if rc != 0:
        raise InputError(f"protoc failed on {' '.join(names)} (see above)")
    with open(out, "rb") as fh:
        return descriptor_pb2.FileDescriptorSet.FromString(fh.read())


def proto_name(path: str, proto_paths: list[str]) -> str:
    """Return the name protoc gives `path`: relative to the first proto path holding it."""
    full = os.path.abspath(path)
    # The working directory has its symbolic links resolved, a proto path may
    # not; the file itself keeps its name when it is a link.
    real = os.path.join(os.path.realpath(os.path.dirname(full)), os.path.basename(full))
    for p in proto_paths:
        for file, directory in ((full, os.path.abspath(p)), (real, os.path.realpath(p))):
            rel = os.path.relpath(file, directory)
            if not rel.startswith(".."):
                return rel.replace(os.sep, "/")
    raise InputError(f"{path} is not inside any proto path ({', '.join(proto_paths)}); add -I")


def find_protos(proto_paths: list[str]) -> list[str]:
    """Return every .proto file below the proto paths, skipping hidden and build directories."""
    out: list[str] = []
    for p in proto_paths:
        for dirpath, dirnames, filenames in os.walk(p):
            dirnames[:] = sorted(
                d for d in dirnames if not d.startswith(".") and d not in _SKIP_DIRS
            )
            out += [os.path.join(dirpath, f) for f in sorted(filenames) if f.endswith(".proto")]
    return out


class Snapshot:
    """Hold one revision: its descriptors, the nanopb model and the files to check."""

    def __init__(
        self,
        root: str,
        fds: descriptor_pb2.FileDescriptorSet,
        schema: model.Schema,
        inputs: list[str],
        proto_paths: list[str],
    ) -> None:
        self.root = os.path.abspath(root)
        self.fdescs = {f.name: f for f in fds.file}
        self.schema = schema
        self.inputs = inputs
        self.proto_paths = proto_paths
        self.messages: dict[str, Element] = {}
        self.enums: dict[str, Element] = {}
        self._locations: dict[str, dict[tuple[int, ...], tuple[int, int]]] = {}
        for f in fds.file:
            self._index(f)

    # --- index ---------------------------------------------------------------

    def _index(self, f: descriptor_pb2.FileDescriptorProto) -> None:
        self._locations[f.name] = {
            tuple(loc.path): (loc.span[0] + 1, loc.span[1] + 1)
            for loc in f.source_code_info.location
            if len(loc.span) >= 2
        }
        prefix = f.package + "." if f.package else ""
        for i, e in enumerate(f.enum_type):
            self.enums[prefix + e.name] = Element(f.name, (_FILE_ENUM, i), e)
        for i, m in enumerate(f.message_type):
            self._index_message(f.name, prefix + m.name, (_FILE_MESSAGE, i), m)

    def _index_message(
        self, file: str, full: str, path: tuple[int, ...], m: descriptor_pb2.DescriptorProto
    ) -> None:
        self.messages[full] = Element(file, path, m)
        for i, e in enumerate(m.enum_type):
            self.enums[f"{full}.{e.name}"] = Element(file, (*path, _MSG_ENUM, i), e)
        for i, n in enumerate(m.nested_type):
            self._index_message(file, f"{full}.{n.name}", (*path, _MSG_NESTED, i), n)

    # --- locations -----------------------------------------------------------

    def location(self, file: str, path: tuple[int, ...] = ()) -> model.Location:
        """Return the location of the element at `path` of `file`, or of the file."""
        line, col = self._locations.get(file, {}).get(path, (0, 0))
        return model.Location(file, line, col)

    def field_location(self, message: str, number: int) -> model.Location:
        el = self.messages.get(message)
        if el is None:
            return model.Location("")
        for i, f in enumerate(el.desc.field):
            if f.number == number:
                return self.location(el.file, (*el.path, _MSG_FIELD, i))
        return self.location(el.file, el.path)

    def value_location(self, enum: str, name: str) -> model.Location:
        el = self.enums.get(enum)
        if el is None:
            return model.Location("")
        for i, v in enumerate(el.desc.value):
            if v.name == name:
                return self.location(el.file, (*el.path, _ENUM_VALUE, i))
        return self.location(el.file, el.path)

    def element_location(self, full_name: str) -> model.Location:
        el = self.messages.get(full_name) or self.enums.get(full_name)
        if el is None:
            return model.Location("")
        return self.location(el.file, el.path)

    def file_location(self, name: str) -> model.Location:
        loc = self.location(name, (_FILE_SYNTAX,))
        if not loc.line:
            loc = self.location(name, (_FILE_PACKAGE,))
        return loc if loc.line else model.Location(name, 1)

    def display(self, file: str) -> str:
        """Return the path of `file` (a proto name or an options file) as the user knows it."""
        if not file:
            return file
        candidates = [file] if os.path.isabs(file) else []
        if file.endswith(".proto"):
            candidates += [os.path.join(self.root, p, file) for p in self.proto_paths]
        candidates.append(os.path.join(self.root, file))
        for c in candidates:
            if os.path.isfile(c):
                rel = os.path.relpath(c)
                path = c if rel.startswith("..") else rel
                return path.replace(os.sep, "/")
        return file.replace(os.sep, "/")

    # --- model helpers -------------------------------------------------------

    def input_files(self) -> list[model.File]:
        return [self.schema.files[n] for n in self.inputs if n in self.schema.files]

    def input_messages(self) -> list[model.Message]:
        return [m for f in self.input_files() for m in f.messages]

    def input_enums(self) -> list[model.EnumType]:
        return [e for f in self.input_files() for e in f.enums]


def load(inputs: Inputs, root: str | None = None) -> Snapshot:
    """Load a revision; relative paths are relative to `root`, by default the working directory."""
    root = os.path.abspath(root or os.getcwd())
    proto_paths = inputs.proto_paths or ["."]
    with _chdir(root), tempfile.TemporaryDirectory(prefix="nanopb-mcpp-check-") as tmp:
        for p in proto_paths:
            if not os.path.isdir(p):
                raise InputError(f"proto path {p} is not a directory (in {root})")
        try:
            nanopb = Nanopb(inputs.nanopb_dir or os.environ.get("NANOPB_DIR") or None)
        except UserError as e:
            raise InputError(str(e)) from e
        if inputs.descriptor_set:
            try:
                with open(inputs.descriptor_set, "rb") as fh:
                    fds = descriptor_pb2.FileDescriptorSet.FromString(fh.read())
            except OSError as e:
                raise InputError(f"cannot read descriptor set: {e}") from e
            known = {f.name for f in fds.file}
            if inputs.files:
                names = [f if f in known else proto_name(f, proto_paths) for f in inputs.files]
            else:
                names = [
                    f.name
                    for f in fds.file
                    if not f.name.startswith("google/protobuf/") and f.name != "nanopb.proto"
                ]
        else:
            files = inputs.files or find_protos(proto_paths)
            if not files:
                raise InputError(f"no .proto files found below {', '.join(proto_paths)}")
            for f in files:
                if not os.path.isfile(f):
                    raise InputError(f"{f}: no such file (in {root})")
            names = [proto_name(f, proto_paths) for f in files]
            fds = _compile(names, proto_paths, nanopb, tmp)
        args = [f"-I{p}" for p in [*proto_paths, *inputs.options_paths]]
        args += [f"-f{f}" for f in inputs.options_files]
        args += inputs.nanopb_args
        try:
            options = nanopb.process_cmdline(args)
            schema = nanopb.build_schema(list(fds.file), options, names)
        except UserErrors as e:
            raise InputError("\n".join(str(x) for x in e.errors)) from e
        except UserError as e:
            raise InputError(str(e)) from e
    return Snapshot(root, fds, schema, names, proto_paths)


# --- baselines -----------------------------------------------------------------


def _git(args: list[str], cwd: str | None = None) -> bytes:
    try:
        res = subprocess.run(["git", *args], cwd=cwd, capture_output=True, check=False)
    except OSError as e:
        raise InputError(f"git is not available: {e}") from e
    if res.returncode != 0:
        raise InputError(f"git {' '.join(args)}: {res.stderr.decode(errors='replace').strip()}")
    return res.stdout


def is_git_ref(ref: str) -> bool:
    try:
        _git(["rev-parse", "--verify", "--quiet", f"{ref}^{{tree}}"])
    except InputError:
        return False
    return True


def extract_git_tree(ref: str, dest: str) -> tuple[str, str]:
    """Extract the tree of `ref` into `dest`.

    Return the directory of the working directory in `dest`, and the top
    level of the repository it was extracted from.
    """
    top = _git(["rev-parse", "--show-toplevel"]).decode().strip()
    prefix = _git(["rev-parse", "--show-prefix"]).decode().strip()
    data = _git(["archive", "--format=tar", ref], cwd=top)
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        if hasattr(tarfile, "data_filter"):
            tar.extractall(dest, filter="data")
        else:  # pragma: no cover - Python without extraction filters
            tar.extractall(dest)
    return os.path.join(dest, prefix), top


def load_baseline(against: str, inputs: Inputs) -> Snapshot:
    """Load the baseline named by `against`: a directory, a descriptor set or a git reference.

    Only files that exist in the baseline are loaded; files listed on the
    command line that the baseline lacks are new and have nothing to compare.
    """
    if os.path.isdir(against):
        # the directory is laid out like the working directory
        return _load_tree(os.path.abspath(against), inputs, os.getcwd(), os.path.abspath(against))
    if os.path.isfile(against):
        base = Inputs(
            proto_paths=inputs.proto_paths,
            files=[],
            options_files=inputs.options_files,
            options_paths=inputs.options_paths,
            nanopb_args=inputs.nanopb_args,
            descriptor_set=os.path.abspath(against),
            nanopb_dir=inputs.nanopb_dir,
        )
        return load(base)
    if not is_git_ref(against):
        raise InputError(f"--against {against}: not a directory, a file or a git reference")
    with tempfile.TemporaryDirectory(prefix="nanopb-mcpp-baseline-") as tmp:
        root, top = extract_git_tree(against, tmp)
        return _load_tree(root, inputs, top, tmp)


def _rebase(path: str, src: str, dest: str) -> str | None:
    """Move the absolute `path` from below `src` to below `dest`; None if outside `src`.

    A relative `path` is kept: it is taken relative to the baseline tree anyway.
    """
    if not os.path.isabs(path):
        return path
    real = os.path.realpath(path)
    src = os.path.realpath(src)
    if os.path.commonpath([real, src]) != src:
        return None
    return os.path.normpath(os.path.join(dest, os.path.relpath(real, src)))


def _load_tree(root: str, inputs: Inputs, src: str, dest: str) -> Snapshot:
    """Load the baseline tree at `root`, a copy of the tree `src` (the repository or directory).

    Absolute paths below `src` are moved to the same place below `dest`, so
    that they name the baseline's files and not the working copy's. Include
    directories outside `src` (system or third-party paths, not versioned
    with the schema) are kept as they are; a proto or options file to check
    outside `src` has no baseline copy and is an error.
    """

    def include_dirs(paths: list[str]) -> list[str]:
        return [_rebase(p, src, dest) or p for p in paths]

    def baseline_files(paths: list[str], what: str) -> list[str]:
        out = []
        for p in paths:
            rebased = _rebase(p, src, dest)
            if rebased is None:
                raise InputError(
                    f"{what} {p} is outside the compared tree {src}, "
                    "so the baseline has no copy of it"
                )
            out.append(rebased)
        return out

    proto_paths_in = include_dirs(inputs.proto_paths or ["."])
    files_in = baseline_files(inputs.files, "proto file")
    options_files_in = baseline_files(inputs.options_files, "options file")
    with _chdir(root):
        proto_paths = [p for p in proto_paths_in if os.path.isdir(p)]
        if files_in:
            files = [f for f in files_in if os.path.isfile(f)]
        else:
            files = find_protos(proto_paths)
        options_files = [f for f in options_files_in if os.path.isfile(f)]
    if not files:
        raise InputError(f"the baseline in {root} has none of the proto files")
    base = Inputs(
        proto_paths=proto_paths,
        files=files,
        options_files=options_files,
        options_paths=include_dirs(inputs.options_paths),
        nanopb_args=inputs.nanopb_args,
        nanopb_dir=inputs.nanopb_dir,
    )
    return load(base, root)
