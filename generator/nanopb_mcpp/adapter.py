# SPDX-License-Identifier: Zlib
"""Build the schema model from nanopb's generator.

This is the only module that uses nanopb's generator (``nanopb_generator``),
which has no public API. Every use is listed here and marked ``NANOPB-API``
where it occurs, so that a change in nanopb affects this module alone:

=================================  ==========================================
nanopb element                     Use
=================================  ==========================================
``nanopb_version``                 Version check at start
``optparser``                      Which command-line options take a value
``process_cmdline()``              Parse nanopb's options from the parameter
``parse_file()``                   Build a ``ProtoFile`` with the options
``get_nanopb_suboptions()``        Wrapped to record each element's options
``Globals.separate_options``,      Entries of the ``.options`` file and the
``Globals.matched_namemasks``      ones that matched an element
``strip_options_comments()``       Line numbers of ``.options`` entries
``ProtoFile.add_dependency()``     Resolve types and enum signedness across
                                   files, as ``process_file()`` does
``ProtoFile.messages``, ``enums``, Types nanopb generates, with their element
``manglenames``, ``optfilename``,  paths, the C names and the options file
``file_options``
``Message.fields``, ``name``,      Members in nanopb's order
``element_path``
``OneOf.fields``, ``name``         Members of a ``oneof``
``Field.tag``, ``rules``,          Storage of a field
``allocation``, ``pbtype``,
``ctype``, ``max_size``,
``max_count``, ``element_path``
``Field.encoded_size()``           Maximum size of a non-message field
``Enum.names``, ``options``,       Enum types
``element_path``
``nanopb_pb2.NanoPBOptions``       Defaults, to find options set explicitly
=================================  ==========================================

The maximum encoded size of a message is combined from the field sizes in
`nanopb_mcpp.sizes`, with the same rules as nanopb's
``Message.encoded_size()``.
"""

from __future__ import annotations

import contextlib
import os
import re
import sys
import tempfile
from collections.abc import Iterator, Sequence
from typing import Any

from google.protobuf import descriptor_pb2

from . import model, sizes
from .errors import UserError, UserErrors
from .model import Kind, Location, Rules

#: The nanopb releases the adapter supports: from (inclusive), to (exclusive).
SUPPORTED_NANOPB = ((0, 4, 8), (1, 1, 0))

_FD = descriptor_pb2.FieldDescriptorProto

_TYPE_NAMES = {value: name[len("TYPE_") :].lower() for name, value in _FD.Type.items()}

# Paths in a FileDescriptorProto (descriptor.proto field numbers).
_FILE_MESSAGE, _FILE_ENUM, _FILE_SYNTAX = 4, 5, 12
_MSG_FIELD, _MSG_NESTED, _MSG_ENUM, _MSG_ONEOF = 2, 3, 4, 8
_ENUM_VALUE = 2


def parse_version(text: str) -> tuple[int, ...]:
    """Return the numeric part of a nanopb version string as a tuple.

    ``nanopb-0.4.9.3`` gives ``(0, 4, 9, 3)``, ``nanopb-1.0.0-dev`` gives
    ``(1, 0, 0)``.
    """
    m = re.search(r"(\d+(?:\.\d+)*)", text)
    if not m:
        return ()
    return tuple(int(p) for p in m.group(1).split("."))


def version_supported(version: tuple[int, ...]) -> bool:
    low, high = SUPPORTED_NANOPB
    return low <= version < high


@contextlib.contextmanager
def _stdout_to_stderr() -> Iterator[None]:
    """Send what Python and C++ code write to stdout to stderr instead."""
    saved = os.dup(1)
    try:
        os.dup2(2, 1)
        with contextlib.redirect_stdout(sys.stderr):
            yield
    finally:
        os.dup2(saved, 1)
        os.close(saved)


def _import_nanopb(nanopb_dir: str | None) -> Any:
    # nanopb runs `protoc --version` when it has to build nanopb_pb2.py, and
    # stdout carries the response to protoc or the checker's report.
    with _stdout_to_stderr():
        return _import_nanopb_module(nanopb_dir)


def _import_nanopb_module(nanopb_dir: str | None) -> Any:
    # nanopb builds nanopb_pb2.py from nanopb.proto when the copy next to
    # it is missing or out of date, and would store it in its own
    # installation. NANOPB_PB2_TEMP_DIR makes it use a temporary directory.
    if not os.environ.get("NANOPB_PB2_TEMP_DIR"):
        os.environ["NANOPB_PB2_TEMP_DIR"] = tempfile.gettempdir()
    if nanopb_dir:
        gen_dir = os.path.join(nanopb_dir, "generator")
        if not os.path.isfile(os.path.join(gen_dir, "nanopb_generator.py")):
            raise UserError(
                f"nanopb_dir={nanopb_dir}: no generator/nanopb_generator.py; "
                "it must name a nanopb checkout"
            )
        if gen_dir not in sys.path:
            sys.path.insert(0, gen_dir)
        import nanopb_generator  # NANOPB-API: module from a checkout

        if os.path.realpath(os.path.dirname(nanopb_generator.__file__)) != os.path.realpath(
            gen_dir
        ):
            raise UserError(
                f"nanopb_dir={nanopb_dir}: another nanopb_generator was imported "
                f"before, from {os.path.dirname(nanopb_generator.__file__)}"
            )
        return nanopb_generator
    try:
        from nanopb.generator import nanopb_generator as npg  # NANOPB-API: pip distribution
    except ImportError as e:
        raise UserError(
            "the nanopb Python package is not installed: install it with "
            "'pip install nanopb', or name a nanopb checkout with NANOPB_DIR "
            f"or the parameter nanopb_dir ({e})"
        ) from e
    return npg


class Nanopb:
    """Load nanopb's generator and build the schema model with it."""

    def __init__(self, nanopb_dir: str | None = None) -> None:
        self.npg: Any = _import_nanopb(nanopb_dir)
        self.version_text: str = self.npg.nanopb_version  # NANOPB-API
        self.version = parse_version(self.version_text)
        if not version_supported(self.version):
            low, high = SUPPORTED_NANOPB
            raise UserError(
                f"{self.version_text} at {os.path.dirname(str(self.npg.__file__))} is not "
                f"supported; nanopb-mcpp needs nanopb {'.'.join(map(str, low))} or "
                f"newer, before {'.'.join(map(str, high))}"
            )
        self.pb2: Any = self.npg.nanopb_pb2  # NANOPB-API
        self._recorded: dict[tuple[str, str], Any] = {}
        self._wrap_suboptions()

    # --- command line ---------------------------------------------------------

    def value_options(self) -> set[str]:
        """Return nanopb's command-line options that take a value."""
        out: set[str] = set()
        for opt in self.npg.optparser.option_list:  # NANOPB-API: optparse parser
            if opt.takes_value():
                out.update(opt._short_opts)
                out.update(opt._long_opts)
        return out

    def has_option(self, name: str) -> bool:
        """Return whether this nanopb release knows the option `name` (enum_intsize: 0.4.9)."""
        return name in self.pb2.NanoPBOptions.DESCRIPTOR.fields_by_name

    def known_options(self) -> set[str]:
        out: set[str] = set()
        for opt in self.npg.optparser.option_list:  # NANOPB-API
            out.update(opt._short_opts)
            out.update(opt._long_opts)
        return out

    def process_cmdline(self, args: list[str]) -> Any:
        """Parse nanopb's options as its plugin does."""
        # optparse shares list defaults between calls; give each call fresh
        # lists so that options do not pile up when one process parses twice.
        parser = self.npg.optparser  # NANOPB-API
        for key, value in list(parser.defaults.items()):
            if isinstance(value, list):
                parser.defaults[key] = []
        try:
            options, _ = self.npg.process_cmdline(args, is_plugin=True)  # NANOPB-API
        except SystemExit as e:
            raise UserError(f"invalid nanopb option in {' '.join(args)}") from e
        return options

    # --- options recording ----------------------------------------------------

    def _wrap_suboptions(self) -> None:
        npg = self.npg
        original = getattr(npg, "_nanopb_mcpp_original_suboptions", None)
        if original is None:
            original = npg.get_nanopb_suboptions  # NANOPB-API
            npg._nanopb_mcpp_original_suboptions = original
        recorded = self._recorded
        pb2 = self.pb2

        def recording(subdesc: Any, options: Any, name: Any) -> Any:
            result = original(subdesc, options, name)
            copy = pb2.NanoPBOptions()
            copy.CopyFrom(result)
            recorded[(type(subdesc).__name__, ".".join(name.parts))] = copy
            return result

        npg.get_nanopb_suboptions = recording  # NANOPB-API: module-level hook

    def _options(self, kind: str, names: Any) -> model.EffectiveOptions:
        opts = self._recorded.get((kind, ".".join(names.parts)))
        if opts is None:
            return model.EffectiveOptions()
        known = opts.DESCRIPTOR.fields_by_name  # nanopb 0.4.8 lacks enum_intsize

        def get(name: str, default: Any = 0) -> Any:
            return getattr(opts, name) if name in known else default

        out = model.EffectiveOptions(
            max_size=opts.max_size if opts.HasField("max_size") else None,
            max_length=opts.max_length if opts.HasField("max_length") else None,
            max_count=opts.max_count if opts.HasField("max_count") else None,
            int_size=int(get("int_size")),
            enum_intsize=int(get("enum_intsize")),
            fixed_length=bool(get("fixed_length", False)),
            fixed_count=bool(get("fixed_count", False)),
        )
        for fd, value in opts.ListFields():
            if fd.name == "proto3":
                continue
            if fd.enum_type is not None:
                text = fd.enum_type.values_by_number[value].name
            elif isinstance(value, (bool, int, float, str, bytes)):
                text = str(value).lower() if isinstance(value, bool) else str(value)
            else:  # repeated
                text = ",".join(str(v) for v in value)
            out.explicit[fd.name] = text
        return out

    # --- schema ---------------------------------------------------------------

    def build_schema(
        self,
        fdescs: Sequence[descriptor_pb2.FileDescriptorProto],
        options: Any,
        generate: Sequence[str] = (),
    ) -> model.Schema:
        """Parse every file with nanopb and return the model of all of them.

        `generate` lists the files whose problems are errors; the problems of
        other files are reported when those files are generated themselves.
        """
        npg = self.npg
        # nanopb's plugin adds the directory of the first file to the
        # options path; do the same so that .options files are found alike.
        if generate:
            options.options_path.append(os.path.dirname(generate[0]))
        parsed: dict[str, Any] = {}
        entries: dict[str, list[model.OptionsEntry]] = {}
        for fdesc in fdescs:
            try:
                pf = npg.parse_file(fdesc.name, fdesc, options)  # NANOPB-API
            except SystemExit as e:
                raise UserError(
                    "nanopb could not read the options for this file (see above)",
                    Location(fdesc.name),
                ) from e
            except Exception as e:  # nanopb reports option errors as Exception
                raise _nanopb_error(e, fdesc) from e
            parsed[fdesc.name] = pf
            entries[fdesc.name] = self._options_entries(pf)
        for pf in parsed.values():
            deps = list(pf.fdesc.dependency)
            seen: set[str] = set()
            while deps:  # as process_file() does
                dep = deps.pop(0)
                if dep in parsed and dep not in seen:
                    seen.add(dep)
                    pf.add_dependency(parsed[dep])  # NANOPB-API
                    deps += list(parsed[dep].fdesc.dependency)

        files: dict[str, model.File] = {}
        errors: list[UserError] = []
        for fdesc in fdescs:
            pf = parsed[fdesc.name]
            builder = _FileBuilder(self, pf, fdesc)
            try:
                files[fdesc.name] = builder.build()
            except UserError as e:
                if fdesc.name in generate:
                    errors.append(e)
                continue
            f = files[fdesc.name]
            f.options_file = pf.optfilename if entries[fdesc.name] else None  # NANOPB-API
            f.options_entries = entries[fdesc.name]
            f.options = self._options("FileDescriptorProto", npg.Names([fdesc.name]))
            exclude = list(pf.file_options.exclude)  # NANOPB-API
            f.dependencies = [d for d in f.dependencies if d not in exclude]
        if errors:
            raise UserErrors(errors)
        schema = model.Schema(files=files)
        schema.index()
        sizes.compute(schema)
        return schema

    def _options_entries(self, pf: Any) -> list[model.OptionsEntry]:
        npg = self.npg
        separate = list(npg.Globals.separate_options)  # NANOPB-API
        matched = set(npg.Globals.matched_namemasks)  # NANOPB-API
        if not separate:
            return []
        path = pf.optfilename  # NANOPB-API
        lines: dict[str, tuple[int, str]] = {}
        try:
            with open(path, encoding="utf-8") as fh:
                data = fh.read()
            strip = getattr(npg, "strip_options_comments", None)  # NANOPB-API
            data = strip(data) if strip else _strip_options_comments(data)
            for i, line in enumerate(data.split("\n")):
                parts = line.strip().split(None, 1)
                if len(parts) == 2:
                    lines.setdefault(parts[0], (i + 1, parts[1]))
        except OSError:
            pass
        out = []
        for mask, _opts in separate:
            line, text = lines.get(mask, (0, ""))
            out.append(
                model.OptionsEntry(
                    mask=mask, text=text, location=Location(path, line), matched=mask in matched
                )
            )
        return out


def _strip_options_comments(data: str) -> str:
    data = re.sub(r"/\*.*?\*/", lambda m: re.sub(r"[^\n]", "", m.group(0)), data, flags=re.S)
    return re.sub(r"(//|#)[^\n]*", "", data)


def _nanopb_error(e: Exception, fdesc: descriptor_pb2.FileDescriptorProto) -> UserError:
    """Turn an exception nanopb raised for an option into a user error."""
    text = str(e)
    m = re.search(r"Field '([^']+)'", text)
    loc = Location(fdesc.name)
    if m:
        hits = list(_find_fields(fdesc, m.group(1)))
        if len(hits) == 1:
            loc = _location(fdesc, hits[0])
    return UserError(f"nanopb: {text}", loc)


def _find_fields(fdesc: descriptor_pb2.FileDescriptorProto, name: str) -> Iterator[tuple[int, ...]]:
    def walk(
        msgs: Sequence[descriptor_pb2.DescriptorProto], path: tuple[int, ...]
    ) -> Iterator[tuple[int, ...]]:
        for i, m in enumerate(msgs):
            for j, f in enumerate(m.field):
                if f.name == name:
                    yield (*path, i, _MSG_FIELD, j)
            yield from walk(m.nested_type, (*path, i, _MSG_NESTED))

    yield from walk(fdesc.message_type, (_FILE_MESSAGE,))


def _location(fdesc: descriptor_pb2.FileDescriptorProto, path: tuple[int, ...]) -> Location:
    for loc in fdesc.source_code_info.location:
        if tuple(loc.path) == path and len(loc.span) >= 2:
            return Location(fdesc.name, loc.span[0] + 1, loc.span[1] + 1)
    return Location(fdesc.name)


class _FileBuilder:
    """Build the model of one file from nanopb's `ProtoFile`."""

    def __init__(self, nanopb: Nanopb, pf: Any, fdesc: descriptor_pb2.FileDescriptorProto):
        self.nanopb = nanopb
        self.pf = pf
        self.fdesc = fdesc
        self.package = tuple(fdesc.package.split(".")) if fdesc.package else ()
        self.locations: dict[tuple[int, ...], descriptor_pb2.SourceCodeInfo.Location] = {
            tuple(loc.path): loc for loc in fdesc.source_code_info.location
        }

    def loc(self, path: tuple[int, ...]) -> Location:
        loc = self.locations.get(path)
        if loc is None or len(loc.span) < 2:
            return Location(self.fdesc.name)
        return Location(self.fdesc.name, loc.span[0] + 1, loc.span[1] + 1)

    def comment(self, path: tuple[int, ...]) -> model.Comment:
        loc = self.locations.get(path)
        if loc is None:
            return model.Comment()
        return model.Comment(loc.leading_comments, loc.trailing_comments)

    def resolve(self, path: tuple[int, ...]) -> tuple[Any, tuple[str, ...]]:
        """Return the descriptor at a message or enum `path` and its local name."""
        node: Any = self.fdesc
        local: list[str] = []
        i = 0
        while i < len(path):
            kind, index = path[i], path[i + 1]
            if node is self.fdesc:
                node = (node.message_type if kind == _FILE_MESSAGE else node.enum_type)[index]
            else:
                node = (node.nested_type if kind == _MSG_NESTED else node.enum_type)[index]
            local.append(node.name)
            i += 2
        return node, tuple(local)

    def build(self) -> model.File:
        fdesc = self.fdesc
        enums = [self.enum(e) for e in self.pf.enums]  # NANOPB-API: ProtoFile.enums
        messages = [self.message(m) for m in self.pf.messages]  # NANOPB-API
        return model.File(
            name=fdesc.name,
            package=fdesc.package,
            syntax=fdesc.syntax or "proto2",
            dependencies=list(fdesc.dependency),
            public_dependencies=[fdesc.dependency[i] for i in fdesc.public_dependency],
            messages=messages,
            enums=enums,
            location=self.loc((_FILE_SYNTAX,)),
        )

    def enum(self, e: Any) -> model.EnumType:
        path = tuple(e.element_path)  # NANOPB-API: Enum.element_path
        desc, local = self.resolve(path)
        values = [
            model.EnumValue(
                name=v.name,
                number=v.number,
                location=self.loc((*path, _ENUM_VALUE, i)),
                comment=self.comment((*path, _ENUM_VALUE, i)),
                deprecated=v.options.deprecated,
            )
            for i, v in enumerate(desc.value)
        ]
        opts = self.nanopb._options("EnumDescriptorProto", e.names)  # NANOPB-API: Enum.names
        return model.EnumType(
            full_name=".".join(self.package + local),
            package=self.package,
            local=local,
            file=self.fdesc.name,
            values=values,
            options=opts,
            location=self.loc(path),
            c_name=str(e.names),
            comment=self.comment(path),
            deprecated=desc.options.deprecated,
        )

    def message(self, m: Any) -> model.Message:
        npg = self.nanopb.npg
        path = tuple(m.element_path)  # NANOPB-API: Message.element_path
        desc, local = self.resolve(path)
        full = ".".join(self.package + local)
        members: list[model.Member] = []
        for f in m.fields:  # NANOPB-API: Message.fields, in nanopb's order
            if isinstance(f, npg.OneOf):  # NANOPB-API
                index = next(i for i, o in enumerate(desc.oneof_decl) if o.name == f.name)
                opath = (*path, _MSG_ONEOF, index)
                fields = [self.field(x, desc, path, full, f.name) for x in f.fields]
                members.append(
                    model.Oneof(
                        name=f.name,
                        fields=fields,
                        location=self.loc(opath),
                        comment=self.comment(opath),
                    )
                )
            elif isinstance(f, npg.ExtensionRange):  # NANOPB-API
                continue  # proto3 has no extension ranges of its own
            else:
                members.append(self.field(f, desc, path, full, None))
        return model.Message(
            full_name=full,
            package=self.package,
            local=local,
            file=self.fdesc.name,
            members=members,
            location=self.loc(path),
            c_name=str(m.name),  # NANOPB-API: Message.name
            map_entry=desc.options.map_entry,
            comment=self.comment(path),
            deprecated=desc.options.deprecated,
            options=self.nanopb._options("DescriptorProto", m.name),
            oneof_options={
                o.name: (
                    self.nanopb._options("DescriptorProto", m.name + o.name),
                    self.loc((*path, _MSG_ONEOF, i)),
                )
                for i, o in enumerate(desc.oneof_decl)
            },
        )

    def field(
        self, f: Any, desc: Any, mpath: tuple[int, ...], message: str, oneof: str | None
    ) -> model.Field:
        index = next(i for i, x in enumerate(desc.field) if x.number == f.tag)  # NANOPB-API
        fd = desc.field[index]
        path = (*mpath, _MSG_FIELD, index)
        pbtype = f.pbtype  # NANOPB-API: Field.pbtype
        if pbtype in ("ENUM", "UENUM"):
            kind = Kind.ENUM
        elif pbtype == "STRING":
            kind = Kind.STRING
        elif pbtype == "BYTES":
            kind = Kind.BYTES
        elif pbtype == "FIXED_LENGTH_BYTES":
            kind = Kind.FIXED_BYTES
        elif pbtype in ("MESSAGE", "MSG_W_CB"):
            kind = Kind.MESSAGE
        else:
            kind = Kind.SCALAR
        static = f.allocation == "STATIC"  # NANOPB-API: Field.allocation
        max_size = f.max_size if static else None  # NANOPB-API: Field.max_size
        if max_size is not None and kind is Kind.STRING:
            max_size -= 1  # nanopb counts the terminator
        try:
            rules = Rules(f.rules)  # NANOPB-API: Field.rules
        except ValueError:
            rules = Rules.SINGULAR
        enc: model.SizeExpr | None = None
        if kind is not Kind.MESSAGE:
            size = f.encoded_size(self.pf.dependencies)  # NANOPB-API
            if isinstance(size, int):
                enc = model.SizeExpr(size)
            elif size is not None and not size.symbols:
                enc = model.SizeExpr(int(size.value))
        opts = self.nanopb._options(
            "FieldDescriptorProto",
            f.struct_name + f.name,  # NANOPB-API: Field.struct_name
        )
        return model.Field(
            name=fd.name,
            number=fd.number,
            message=message,
            proto_type=_TYPE_NAMES.get(fd.type, "unknown"),
            kind=kind,
            rules=rules,
            pbtype=pbtype,
            ctype=f.ctype if kind is Kind.SCALAR else "",  # NANOPB-API: Field.ctype
            allocation=f.allocation,
            options=opts,
            location=self.loc(path),
            type_name=fd.type_name.lstrip("."),
            max_size=max_size,
            max_count=f.max_count if static else None,  # NANOPB-API: Field.max_count
            oneof=oneof,
            proto3_optional=fd.proto3_optional,
            encoded_size=enc,
            comment=self.comment(path),
            deprecated=fd.options.deprecated,
        )
