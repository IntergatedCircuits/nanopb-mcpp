# SPDX-License-Identifier: Zlib
"""Split the plugin parameter into generator parameters and nanopb options."""

from __future__ import annotations

import pytest

from nanopb_mcpp import params
from nanopb_mcpp.errors import UserError


def test_defaults() -> None:
    p = params.parse("")
    assert (p.enum_size, p.order, p.nanopb_dir, p.nanopb_args) == ("nanopb", "declared", None, [])


def test_own_and_nanopb_options() -> None:
    p = params.parse("enum_size=nanopb,-I,proto,-f,x.options,order=declared,-smax_size:8")
    assert p.enum_size == "nanopb"
    assert p.order == "declared"
    assert p.nanopb_args == ["-I", "proto", "-f", "x.options", "-smax_size:8"]


def test_value_of_nanopb_option_is_not_a_parameter() -> None:
    # "max_size=8" is the value of -s, not a generator parameter
    p = params.parse("-s,max_size=8,enum_size=int")
    assert p.nanopb_args == ["-s", "max_size=8"]
    assert p.enum_size == "int"


def test_attached_values() -> None:
    p = params.parse("-Iproto,--options-file=a.options,order=aligned")
    assert p.nanopb_args == ["-Iproto", "--options-file=a.options"]


def test_space_separated_as_nanopb() -> None:
    p = params.parse("-I proto -f x.options")
    assert p.nanopb_args == ["-I", "proto", "-f", "x.options"]


def test_nanopb_dir() -> None:
    assert params.parse("nanopb_dir=/opt/nanopb").nanopb_dir == "/opt/nanopb"


@pytest.mark.parametrize(
    ("parameter", "message"),
    [
        ("enum_size=short", "enum_size=short: the value must be one of nanopb, int"),
        ("order=random", "order=random: the value must be one of declared, aligned"),
        (
            "colour=red",
            "unknown parameter 'colour'; the parameters are enum_size, order, nanopb_dir",
        ),
        ("bare", "parameter 'bare': expected key=value"),
        ("nanopb_dir=", "parameter nanopb_dir: the value must not be empty"),
        ("-I", "nanopb option '-I' needs a value"),
    ],
)
def test_errors(parameter: str, message: str) -> None:
    with pytest.raises(UserError) as e:
        params.parse(parameter)
    assert message in str(e.value)
