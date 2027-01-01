# SPDX-License-Identifier: Zlib
"""Report user errors as file:line: message, without a traceback."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from support import generate

DIAG = Path(__file__).resolve().parent / "diagnostics"


def errors(file: str, *params: str) -> list[str]:
    resp = generate([file], [DIAG], ",".join([f"-I{DIAG}", *params]))
    assert not resp.file, "no output on errors"
    assert resp.error, "expected an error"
    return resp.error.splitlines()


def test_proto2() -> None:
    assert errors("proto2.proto") == [
        "proto2.proto:2: syntax proto2 is not supported; nanopb-mcpp accepts proto3 only"
    ]


def test_missing_bounds() -> None:
    got = errors("unbounded.proto")
    expected = [
        "unbounded.proto:7: field diag.Unbounded.name (string) has no bound: set max_length "
        "in the .options file, for example 'diag.Unbounded.name max_length:16'",
        "unbounded.proto:8: field diag.Unbounded.data (bytes) has no bound: set max_size in "
        "the .options file, for example 'diag.Unbounded.data max_size:16'",
        "unbounded.proto:9: field diag.Unbounded.values (repeated uint32) has no bound: set "
        "max_count in the .options file, for example 'diag.Unbounded.values max_count:8'",
        "unbounded.proto:10: field diag.Unbounded.tags (repeated string) has no bound: set "
        "max_length and max_count in the .options file, for example "
        "'diag.Unbounded.tags max_length:16 max_count:8'",
        "unbounded.proto:11: field diag.Unbounded.counts (repeated map) has no bound: set "
        "max_count in the .options file, for example 'diag.Unbounded.counts max_count:8'",
        "unbounded.proto:11: field diag.Unbounded.CountsEntry.key (string) has no bound: set "
        "max_length in the .options file, for example "
        "'diag.Unbounded.CountsEntry.key max_length:16'",
    ]
    assert sorted(got) == sorted(expected)


def test_rejected_options() -> None:
    got = errors("rejected.proto")
    assert sorted(got) == sorted(
        [
            "rejected.proto:7: field diag.Pointer.name: option type:FT_POINTER is not "
            "supported: fields allocated on the heap are not supported",
            "rejected.proto:10: message diag.Packed: option packed_struct:true is not "
            "supported: packed structures cannot hold the C++ storage types",
            "rejected.proto:15: oneof diag.Unions.choice: option anonymous_oneof:true is not "
            "supported: a oneof is always stored as a named union",
            "rejected.proto:22: field diag.Callback.sub: option submsg_callback:true is not "
            "supported: fields with callbacks are not supported",
        ]
    )


def test_enum_intsize_overflow() -> None:
    from nanopb_mcpp.adapter import Nanopb

    if not Nanopb(os.environ.get("NANOPB_DIR") or None).has_option("enum_intsize"):
        pytest.skip("this nanopb lacks enum_intsize")
    assert errors("enum_overflow.proto", "enum_size=nanopb") == [
        "enum_overflow.proto:6: enum diag.Small: values 0..300 do not fit enum_intsize:IS_8"
    ]
    resp = generate(["enum_overflow.proto"], [DIAG], f"-I{DIAG},enum_size=int")
    assert not resp.error


def test_name_conflicts() -> None:
    """Names that collide in C++ stop the generator, naming both elements."""
    assert sorted(errors("conflict.proto")) == sorted(
        [
            "conflict.proto:10: message diag.Conflict: field field_number and the generated "
            "constant both need the C++ name 'field_number'; rename one of them",
            "conflict.proto:11: message diag.Conflict: oneof source (its class) and message "
            "Source both need the C++ name 'Source'; rename one of them",
            "conflict.proto:12: oneof diag.Conflict.source: field which and the generated "
            "member both need the C++ name 'which'; rename one of them",
            "conflict.proto:13: oneof diag.Conflict.source (enum Case): field none and the case "
            "of no member both need the C++ name 'none'; rename one of them",
            "conflict.proto:26: message diag.Same: nested message Same has the name of the "
            "message that contains it, which C++ does not allow; rename one of them",
            "conflict.proto:21: diag.class_ and diag.class both map to the C++ name ::diag::class_",
            "conflict.proto:32: message diag.Payload: the class Payload of oneof payload has "
            "the name of the message that contains it, which C++ does not allow; rename one "
            "of them",
            "conflict.proto:38: message diag.Echo: field Echo has the name of the message that "
            "contains it, which C++ does not allow; rename one of them",
            "conflict.proto:41: message diag.field_number: the message needs the C++ name "
            "'field_number', which its struct declares as a member; rename the message",
            "conflict.proto:46: oneof diag.Pick.case: the class of the oneof needs the C++ name "
            "'Case', which the class declares as a member; rename the oneof",
            "conflict.proto:50: oneof diag.Pick.pick_one: field PickOne has the name PickOne of "
            "the class of the oneof, which C++ does not allow; rename one of them",
            "conflict.proto:51: oneof diag.Pick.pick_one: field u_ and the generated member "
            "both need the C++ name 'u_'; rename one of them",
        ]
    )


def test_c_name_conflicts() -> None:
    """Messages that share a C name would share a descriptor in the generated source.

    A nested enum and a top-level message of one C name share no C++ scope,
    and neither do two messages of one C name in different files.
    """
    assert sorted(errors("cname.proto")) == sorted(
        [
            "cname.proto:13: diag.B.C and diag.B_C both map to the C name diag_B_C",
            "cname.proto:19: diag.B_CountsEntry and diag.B.CountsEntry both map to the C name "
            "diag_B_CountsEntry",
            "cname.proto:23: diag.B_CountsEntry_msg and diag.B.CountsEntry both map to the "
            "descriptor name npb_diag_B_CountsEntry_msg of the generated source",
        ]
    )


def test_flat_name_conflicts() -> None:
    """Nested types defined flat must not share the flat name in the detail namespace."""
    assert errors("flat.proto") == [
        "flat.proto:25: diag.B_class_.W and diag.B.class.W both map to the flat C++ name "
        "::diag::nanopb_mcpp_detail::B_class__W"
    ]


def test_recursion() -> None:
    assert errors("recursive.proto") == [
        "recursive.proto:8: field diag.Node.next cannot be stored statically: its message "
        "type diag.Node contains itself"
    ]


def test_unmatched_options(capfd: pytest.CaptureFixture[str]) -> None:
    resp = generate(["unmatched.proto"], [DIAG], f"-I{DIAG}")
    assert not resp.error
    err = capfd.readouterr().err
    assert (
        "unmatched.options:3: warning: pattern 'diag.Fine.nmae' does not match any element" in err
    )
    assert errors("unmatched.proto", "--error-on-unmatched") == [
        f"{DIAG / 'unmatched.options'}:3: pattern 'diag.Fine.nmae' does not match any element"
    ]


@pytest.mark.parametrize(
    ("parameter", "message"),
    [
        (
            "colour=red",
            "unknown parameter 'colour'; the parameters are enum_size, order, nanopb_dir",
        ),
        ("enum_size=8", "parameter enum_size=8: the value must be one of nanopb, int"),
        ("--bogus", "unknown nanopb option '--bogus'"),
    ],
)
def test_parameter_errors(parameter: str, message: str) -> None:
    assert errors("unmatched.proto", parameter) == [message]
