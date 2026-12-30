# SPDX-License-Identifier: Zlib
"""Enum bases, member order, option resolution and sizes."""

from __future__ import annotations

import pytest
from support import GOLDEN, SHIPPED_PROTO, descriptor_set

from nanopb_mcpp import sizes
from nanopb_mcpp.adapter import Nanopb, parse_version, version_supported
from nanopb_mcpp.model import Kind, Oneof, Rules, Schema, SizeExpr, SizeTerm
from nanopb_mcpp.validate import enum_base, fits
from nanopb_mcpp.writer import FileWriter

ROOT = GOLDEN / "features"


def schema(files: list[str], *args: str) -> Schema:
    nanopb = Nanopb()
    options = nanopb.process_cmdline([f"-I{ROOT}", f"-I{SHIPPED_PROTO}", *args])
    fds = descriptor_set(files, [ROOT])
    return nanopb.build_schema(list(fds.file), options, files)


@pytest.fixture(scope="module")
def enums() -> Schema:
    return schema(["fx/enums/v1/enums.proto"])


@pytest.mark.parametrize(
    ("enum", "int_base", "nanopb_base"),
    [
        ("fx.enums.v1.Color", (32, True), (8, False)),
        ("fx.enums.v1.Signed", (32, True), (8, True)),
        ("fx.enums.v1.Wide", (32, True), (32, False)),
        ("fx.enums.v1.Big", (32, True), (32, False)),
    ],
)
def test_enum_base(
    enums: Schema, enum: str, int_base: tuple[int, bool], nanopb_base: tuple[int, bool]
) -> None:
    e = enums.enums[enum]
    assert enum_base(e, "int") == int_base
    assert enum_base(e, "nanopb") == nanopb_base


def test_fits() -> None:
    assert fits(0, 255, 8, False)
    assert not fits(0, 256, 8, False)
    assert fits(-128, 127, 8, True)
    assert not fits(-129, 0, 8, True)
    assert not fits(-1, 0, 8, False)


def test_option_resolution() -> None:
    s = schema(["fx/scalars/v1/scalars.proto"])
    rep = s.messages["fx.scalars.v1.RepeatedScalars"]
    assert all(f.max_count == 4 for f in rep.all_fields())  # wildcard
    ints = {f.name: f for f in s.messages["fx.scalars.v1.IntSizes"].all_fields()}
    assert ints["i8"].ctype == "int8_t"
    assert ints["u16"].ctype == "uint16_t"
    assert ints["r16"].ctype == "int16_t"
    assert ints["r16"].max_count == 3
    fixed = {f.name: f for f in s.messages["fx.scalars.v1.FixedArrays"].all_fields()}
    assert fixed["values"].rules is Rules.FIXARRAY
    assert ints["o8"].rules is Rules.OPTIONAL
    assert ints["o8"].options.explicit["int_size"] == "IS_8"


def test_setting_from_command_line() -> None:
    s = schema(["fx/text/v1/text.proto"], "-s", "max_length:3")
    f = {f.name: f for f in s.messages["fx.text.v1.Text"].all_fields()}
    # the options file is more specific than -s
    assert f["name"].max_size == 15


def test_kinds_and_rules() -> None:
    s = schema(["fx/text/v1/text.proto"])
    f = {f.name: f for f in s.messages["fx.text.v1.Text"].all_fields()}
    assert (f["name"].kind, f["name"].max_size) == (Kind.STRING, 15)
    assert (f["data"].kind, f["data"].max_size) == (Kind.BYTES, 16)
    assert f["key"].kind is Kind.FIXED_BYTES
    assert f["label"].rules is Rules.OPTIONAL
    assert f["choice_text"].rules is Rules.ONEOF
    assert f["choice_text"].oneof == "choice"


@pytest.mark.parametrize("order", ["aligned", "declared"])
def test_member_order(order: str) -> None:
    """Declared order by default, else by descending alignment."""
    s = schema(["fx/scalars/v1/scalars.proto"])
    w = FileWriter(s, s.files["fx/scalars/v1/scalars.proto"], order=order)
    members = w.members(s.messages["fx.scalars.v1.Scalars"])
    names = [m.name for m in members]
    if order == "aligned":
        aligns = [w.member(m)[1] for m in members if not isinstance(m, Oneof)]
        assert aligns == sorted(aligns, reverse=True)
        assert names[-1] == "f_bool"
    else:
        assert names[:2] == ["f_double", "f_float"]
        assert names == [f.name for f in s.messages["fx.scalars.v1.Scalars"].all_fields()]


def test_default_order_is_declared() -> None:
    s = schema(["fx/scalars/v1/scalars.proto"])
    w = FileWriter(s, s.files["fx/scalars/v1/scalars.proto"])
    assert (w.order, w.enum_size) == ("declared", "nanopb")


def test_nested_definition_order() -> None:
    """A type nested in a later message is defined first; a cycle falls back to flat types."""
    s = schema(["fx/order/v1/order.proto", "fx/order/v1/cycle.proto"])
    order = FileWriter(s, s.files["fx/order/v1/order.proto"])
    assert not order.flat
    assert [n.full_name for n in order._ordered] == ["fx.order.v1.Provider", "fx.order.v1.User"]
    cycle = FileWriter(s, s.files["fx/order/v1/cycle.proto"])
    assert cycle.flat
    assert cycle.q("fx.order.v1.Right.Inner") == "::fx::order::v1::nanopb_mcpp_detail::Right_Inner"
    assert order.q("fx.order.v1.Provider.Part") == "::fx::order::v1::Provider::Part"


def test_size_constant() -> None:
    s = schema(["fx/user/v1/user.proto"])
    point = s.messages["fx.base.v1.Point"]
    assert point.max_encoded_size == SizeExpr(12)  # 2 * (tag + sint32 varint 5)
    shape = s.messages["fx.user.v1.Shape"]
    assert shape.max_encoded_size is not None and shape.max_encoded_size.is_constant


def test_size_symbolic_when_options_are_missing() -> None:
    root = GOLDEN / "extsize"
    nanopb = Nanopb()
    options = nanopb.process_cmdline([f"-I{root}"])
    files = ["ext/b/v1/b.proto"]
    s = nanopb.build_schema(list(descriptor_set(files, [root]).file), options, files)
    size = s.messages["ext.b.v1.User"].max_encoded_size
    assert size is not None
    assert SizeTerm(1, "ext.a.v1.Small") in size.terms
    assert SizeTerm(3, "ext.a.v1.Small") in size.terms
    assert len(size.maxes) == 1
    assert size.upper_bound({"ext.a.v1.Small": 12, "ext.a.v1.Other": 30}) == 24 + 12 + 36 + 36


def test_size_helpers() -> None:
    assert sizes.varint_max_size(0) == 1
    assert sizes.varint_max_size(127) == 1
    assert sizes.varint_max_size(128) == 2
    assert sizes.varint_max_size(-1) == 10
    a = SizeExpr(1, (SizeTerm(1, "x"),), ((SizeExpr(2), SizeExpr(3)),))
    assert sizes.multiply(a, 2) == SizeExpr(2, (SizeTerm(2, "x"),), ((SizeExpr(4), SizeExpr(6)),))
    assert sizes.add(a, SizeExpr(5)).value == 6


@pytest.mark.parametrize(
    ("text", "supported"),
    [
        ("nanopb-0.4.5", False),
        ("nanopb-0.4.7", False),
        ("nanopb-0.4.8", True),
        ("nanopb-0.4.9.1", True),
        ("nanopb-1.0.0-dev", True),
        ("nanopb-1.0.3", True),
        ("nanopb-1.1.0", False),
    ],
)
def test_version_range(text: str, supported: bool) -> None:
    assert version_supported(parse_version(text)) is supported
