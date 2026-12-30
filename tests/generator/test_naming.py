# SPDX-License-Identifier: Zlib
"""Name the C++ entities of the generated code."""

from __future__ import annotations

import pytest

from nanopb_mcpp.model import EnumType, EnumValue, Location
from nanopb_mcpp.naming import (
    camel,
    enum_prefix,
    enum_value_names,
    ident,
    oneof_class,
    upper_snake,
)


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("foo", "Foo"),
        ("foo_bar", "FooBar"),
        ("lastValue", "LastValue"),
        ("since_s", "SinceS"),
        ("name_with_123_digits", "NameWith123Digits"),
        ("a1b", "A1B"),
        ("_leading", "Leading"),
        ("trailing_", "Trailing"),
    ],
)
def test_camel(name: str, expected: str) -> None:
    assert camel(name) == expected


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("class", "class_"),
        ("NULL", "NULL_"),
        ("requires", "requires_"),
        ("concept", "concept_"),
        ("lastValue", "lastValue"),
        ("plain", "plain"),
        ("ERROR", "ERROR_"),
        ("min", "min_"),
        ("Device", "Device"),
    ],
)
def test_ident(name: str, expected: str) -> None:
    assert ident(name) == expected


def test_oneof_class() -> None:
    assert oneof_class("source") == "Source"
    assert oneof_class("power_state") == "PowerState"


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Kind", "KIND"),
        ("GlobalKind", "GLOBAL_KIND"),
        ("HTTPStatus", "HTTP_STATUS"),
        ("Ipv4Mode", "IPV4_MODE"),
    ],
)
def test_upper_snake(name: str, expected: str) -> None:
    assert upper_snake(name) == expected


def _enum(name: str, *values: str) -> EnumType:
    loc = Location("x.proto")
    return EnumType(
        full_name=f"p.{name}",
        package=("p",),
        local=(name,),
        file="x.proto",
        values=[EnumValue(v, i, loc) for i, v in enumerate(values)],
        options=None,  # type: ignore[arg-type]
        location=loc,
    )


@pytest.mark.parametrize(
    ("enum", "expected"),
    [
        (
            _enum("Kind", "KIND_UNSPECIFIED", "KIND_TEMPERATURE"),
            ["UNSPECIFIED", "TEMPERATURE"],
        ),
        # a stripped name that is a common macro or keyword gets a trailing _
        (_enum("Severity", "SEVERITY_INFO", "SEVERITY_ERROR"), ["INFO", "ERROR_"]),
        (_enum("Op", "OP_and", "OP_or"), ["and_", "or_"]),
        # one value without the prefix: every value keeps its name
        (_enum("Kind", "KIND_A", "OTHER"), ["KIND_A", "OTHER"]),
        # a stripped name that is not an identifier: every value keeps its name
        (_enum("Level", "LEVEL_0", "LEVEL_1"), ["LEVEL_0", "LEVEL_1"]),
        (_enum("Kind", "KIND__A", "KIND_B"), ["KIND__A", "KIND_B"]),
        # stripped names that collide after renaming: the prefix stays
        (_enum("Kind", "KIND_ERROR", "KIND_ERROR_"), ["KIND_ERROR", "KIND_ERROR_"]),
        # unstripped names are renamed as well
        (_enum("Status", "OK", "ERROR"), ["OK", "ERROR_"]),
        (_enum("GlobalKind", "GLOBAL_KIND_A"), ["A"]),
    ],
)
def test_enum_value_names(enum: EnumType, expected: list[str]) -> None:
    assert enum_value_names(enum) == expected


def test_enum_prefix() -> None:
    assert enum_prefix(_enum("HTTPStatus", "X")) == "HTTP_STATUS_"
