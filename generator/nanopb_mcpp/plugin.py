# SPDX-License-Identifier: Zlib
"""Run as the protoc plugin ``protoc-gen-nanopb_mcpp``.

Use it as ``protoc --nanopb_mcpp_out=<dir> --nanopb_mcpp_opt=<param>``.
The parameter holds the generator's parameters as ``key=value`` and nanopb's
command-line options (``-I<dir>``, ``-f<file>``, ``-s<option>``...), separated
by commas.
"""

from __future__ import annotations

import os
import sys
import traceback
from collections.abc import Sequence

from google.protobuf import descriptor_pb2
from google.protobuf.compiler import plugin_pb2

from . import __version__, params, validate
from .adapter import Nanopb
from .errors import UserError, UserErrors
from .model import Location
from .writer import FileWriter, output_stem

ISSUES_URL = "https://github.com/IntergatedCircuits/nanopb-mcpp/issues"


def check_syntax(
    request: plugin_pb2.CodeGeneratorRequest,
) -> list[UserError]:
    """Return an error for each file to generate that is not proto3."""
    errors = []
    by_name = {f.name: f for f in request.proto_file}
    for name in request.file_to_generate:
        fdesc = by_name[name]
        syntax = fdesc.syntax or "proto2"
        if syntax == "proto3":
            continue
        loc = Location(name)
        for sl in fdesc.source_code_info.location:
            if list(sl.path) in ([12], [14]) and len(sl.span) >= 2:
                loc = Location(name, sl.span[0] + 1, sl.span[1] + 1)
                break
        errors.append(
            UserError(f"syntax {syntax} is not supported; nanopb-mcpp accepts proto3 only", loc)
        )
    return errors


def generate(request: plugin_pb2.CodeGeneratorRequest) -> plugin_pb2.CodeGeneratorResponse:
    """Return the response to `request`; user errors go into its `error` field."""
    response = plugin_pb2.CodeGeneratorResponse()
    response.supported_features = plugin_pb2.CodeGeneratorResponse.FEATURE_PROTO3_OPTIONAL
    try:
        _generate(request, response)
    except UserErrors as e:
        response.error = "\n".join(str(x) for x in e.errors)
        response.ClearField("file")
    except UserError as e:
        response.error = str(e)
        response.ClearField("file")
    return response


def _generate(
    request: plugin_pb2.CodeGeneratorRequest, response: plugin_pb2.CodeGeneratorResponse
) -> None:
    p = params.parse(request.parameter)
    errors = check_syntax(request)
    if errors:
        raise UserErrors(errors)
    nanopb = Nanopb(p.nanopb_dir or os.environ.get("NANOPB_DIR") or None)
    # The (nanopb) options in the descriptors are extensions that the protobuf
    # library resolves only when nanopb_pb2 is loaded before parsing; parse the
    # request again now that it is.
    request = plugin_pb2.CodeGeneratorRequest.FromString(request.SerializeToString())
    value_options = nanopb.value_options()
    p = params.parse(request.parameter, takes_value=lambda opt: opt in value_options)
    known = nanopb.known_options()
    for arg in p.nanopb_args:
        name = arg.split("=", 1)[0]
        if arg.startswith("-") and name not in known and name[:2] not in known:
            raise UserError(f"unknown nanopb option '{arg}'")
    options = nanopb.process_cmdline(p.nanopb_args)
    to_generate: Sequence[str] = list(request.file_to_generate)
    schema = nanopb.build_schema(list(request.proto_file), options, to_generate)

    problems: list[UserError] = []
    for name in to_generate:
        problems += [x.error() for x in validate.problems(schema, schema.files[name], p.enum_size)]
    problems += _unmatched_options(schema, to_generate, options)
    if problems:
        raise UserErrors(problems)

    exclude = tuple(getattr(options, "exclude", []) or [])
    for name in to_generate:
        header, source = FileWriter(
            schema, schema.files[name], enum_size=p.enum_size, order=p.order, exclude=exclude
        ).generate()
        stem = output_stem(name)
        out = response.file.add()
        out.name = stem + ".pb.hpp"
        out.content = header
        out = response.file.add()
        out.name = stem + ".pb.cpp"
        out.content = source


def _unmatched_options(schema, to_generate: Sequence[str], options) -> list[UserError]:  # type: ignore[no-untyped-def]
    """Report `.options` lines that matched nothing, as nanopb does."""
    out: list[UserError] = []
    reported: set[tuple[str, str]] = set()
    for name in to_generate:
        f = schema.files[name]
        unmatched = [e for e in f.options_entries if not e.matched]
        for e in unmatched:
            key = (e.location.file, e.mask)
            if key in reported:
                continue
            reported.add(key)
            if getattr(options, "error_on_unmatched", False):
                out.append(UserError(f"pattern '{e.mask}' does not match any element", e.location))
            elif not getattr(options, "quiet", False):
                sys.stderr.write(
                    f"{e.location}: warning: pattern '{e.mask}' does not match any element\n"
                )
    return out


def versions() -> str:
    """Return the versions of the generator and its dependencies, for bug reports."""
    import google.protobuf

    parts = [f"nanopb-mcpp {__version__}", f"protobuf {google.protobuf.__version__}"]
    for mod in ("nanopb_generator", "nanopb.generator.nanopb_generator"):
        m = sys.modules.get(mod)
        if m is not None:
            parts.append(
                f"{getattr(m, 'nanopb_version', '?')} ({os.path.dirname(m.__file__ or '')})"
            )
    parts.append(f"Python {sys.version.split()[0]} on {sys.platform}")
    return ", ".join(parts)


def main(argv: list[str] | None = None) -> int:
    """Read a `CodeGeneratorRequest` from stdin and write the response to stdout."""
    if argv is None:
        argv = sys.argv[1:]
    if argv and argv[0] in ("--version", "-V"):
        print(f"protoc-gen-nanopb_mcpp {__version__}")
        return 0
    if sys.platform == "win32":  # pragma: no cover
        import msvcrt

        msvcrt.setmode(sys.stdin.fileno(), os.O_BINARY)
        msvcrt.setmode(sys.stdout.fileno(), os.O_BINARY)
    data = sys.stdin.buffer.read()
    try:
        request = plugin_pb2.CodeGeneratorRequest.FromString(data)
        response = generate(request)
    except Exception:
        traceback.print_exc()
        sys.stderr.write(
            "\nprotoc-gen-nanopb_mcpp: internal error. Please report it at "
            f"{ISSUES_URL} with the output above and these versions:\n  {versions()}\n"
        )
        return 2
    sys.stdout.buffer.write(response.SerializeToString())
    sys.stdout.buffer.flush()
    return 0


def descriptor_set_request(
    fds: descriptor_pb2.FileDescriptorSet, files: Sequence[str], parameter: str = ""
) -> plugin_pb2.CodeGeneratorRequest:
    """Build a plugin request from a descriptor set, for tests and the checker."""
    req = plugin_pb2.CodeGeneratorRequest()
    req.file_to_generate.extend(files)
    req.parameter = parameter
    req.proto_file.extend(fds.file)
    return req


def entry_point() -> None:
    sys.exit(main())


if __name__ == "__main__":
    entry_point()
