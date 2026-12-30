# SPDX-License-Identifier: Zlib
"""Compute maximum encoded sizes as nanopb's generator does.

The adapter takes the size of each non-message field from nanopb. This
module adds the message fields and the messages, following nanopb's
``Field.encoded_size()``, ``OneOf.encoded_size()`` and
``Message.encoded_size()``: a submessage of another file whose size depends
on yet other files is referred to by name (in C its ``_size`` macro, here its
``max_encoded_size``) with a conservative 5-octet length prefix.
"""

from __future__ import annotations

from .model import Field, Kind, Message, Oneof, Rules, Schema, SizeExpr, SizeTerm


def varint_max_size(value: int) -> int:
    """Return the number of octets a varint of `value` takes at most."""
    if value < 0:
        value = 2**64 - value
    for i in range(1, 11):
        if (value >> (i * 7)) == 0:
            return i
    raise ValueError(f"value too large for a varint: {value}")


def add(a: SizeExpr, b: SizeExpr) -> SizeExpr:
    return SizeExpr(a.value + b.value, a.terms + b.terms, a.maxes + b.maxes)


def multiply(a: SizeExpr, n: int) -> SizeExpr:
    return SizeExpr(
        a.value * n,
        tuple(SizeTerm(t.multiplier * n, t.message) for t in a.terms),
        tuple(tuple(multiply(x, n) for x in group) for group in a.maxes),
    )


class _Calculator:
    def __init__(self, schema: Schema) -> None:
        self.schema = schema
        self.done: dict[str, SizeExpr | None] = {}
        self.active: set[str] = set()

    def message(self, msg: Message) -> SizeExpr | None:
        if msg.full_name in self.done:
            return self.done[msg.full_name]
        if msg.full_name in self.active:
            return None  # recursion: not statically bounded
        self.active.add(msg.full_name)
        total: SizeExpr | None = SizeExpr(0)
        for member in msg.members:
            size = self.oneof(member, msg) if isinstance(member, Oneof) else self.field(member, msg)
            if size is None or total is None:
                total = None
                continue
            total = add(total, size)
        self.active.discard(msg.full_name)
        self.done[msg.full_name] = total
        msg.max_encoded_size = total
        return total

    def oneof(self, oneof: Oneof, msg: Message) -> SizeExpr | None:
        largest = 0
        dynamic: list[SizeExpr] = []
        for f in oneof.fields:
            size = self.field(f, msg)
            if size is None:
                return None
            if size.is_constant:
                largest = max(largest, size.value)
            else:
                dynamic.append(size)
        if not dynamic:
            return SizeExpr(largest)
        if largest > 0:
            dynamic.insert(0, SizeExpr(largest))
        if len(dynamic) == 1:
            return dynamic[0]
        return SizeExpr(0, (), (tuple(dynamic),))

    def field(self, f: Field, msg: Message) -> SizeExpr | None:
        if f.allocation != "STATIC":
            return None
        if f.kind is not Kind.MESSAGE:
            if f.encoded_size is None:
                return None
            return f.encoded_size  # includes the tag and the count
        sub = self.schema.messages.get(f.type_name)
        enc: SizeExpr | None = None
        external = sub is None or sub.file != msg.file
        if sub is not None:
            enc = self.message(sub)
            if enc is not None and not enc.is_constant and external:
                enc = None  # refer to the other file's size by name
            if enc is not None:
                prefix = varint_max_size(enc.value) if enc.is_constant else 5
                enc = add(enc, SizeExpr(prefix))
            elif not external:
                return None
        if enc is None:
            enc = SizeExpr(5, (SizeTerm(1, f.type_name),))
        enc = add(enc, SizeExpr(varint_max_size(f.number << 3)))
        if f.rules in (Rules.REPEATED, Rules.FIXARRAY):
            assert f.max_count is not None
            enc = multiply(enc, f.max_count)
            if f.max_count == 1:
                enc = add(enc, SizeExpr(1))
        f.encoded_size = enc
        return enc


def compute(schema: Schema) -> None:
    """Set `max_encoded_size` of every message, and the size of message fields."""
    calc = _Calculator(schema)
    for msg in schema.messages.values():
        calc.message(msg)
