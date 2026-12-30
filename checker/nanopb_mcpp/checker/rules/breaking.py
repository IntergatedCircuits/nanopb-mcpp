# SPDX-License-Identifier: Zlib
"""Compare a revision of a schema with a baseline."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from typing import Any

from google.protobuf import descriptor_pb2

from nanopb_mcpp import model

from ..findings import Category, Finding, Mode, Severity
from ..snapshot import Element, Snapshot
from .base import Context, Rule
from .util import enum_storage, resolved_sizes, scalar_bits, short

_FD = descriptor_pb2.FieldDescriptorProto
_TYPE = {v: k[len("TYPE_") :].lower() for k, v in _FD.Type.items()}

# Groups of field types that protobuf documents as wire compatible.
_COMPATIBLE = [
    {"int32", "uint32", "int64", "uint64", "bool"},
    {"int32", "uint32", "int64", "uint64", "enum"},
    {"sint32", "sint64"},
    {"fixed32", "sfixed32"},
    {"fixed64", "sfixed64"},
    {"string", "bytes"},
    {"bytes", "message"},
]


def _pairs(ctx: Context, index: str) -> Iterator[tuple[str, Element, Element]]:
    """Yield the messages or enums of the baseline's files that the candidate also has."""
    base = ctx.baseline
    assert base is not None
    cand = ctx.candidate
    files = set(base.inputs)
    b_index = base.messages if index == "messages" else base.enums
    c_index = cand.messages if index == "messages" else cand.enums
    for name, b in b_index.items():
        c = c_index.get(name)
        if b.file in files and c is not None:
            yield name, b, c


def _reserved_number(desc: Any, number: int, inclusive_end: bool) -> bool:
    for r in desc.reserved_range:
        end = r.end if inclusive_end else r.end - 1
        if r.start <= number <= end:
            return True
    return False


def _field_type(fd: _FD) -> str:
    return _TYPE.get(fd.type, "unknown")


def _cardinality(fd: _FD, desc: descriptor_pb2.DescriptorProto) -> str:
    if fd.label == _FD.LABEL_REPEATED:
        return "repeated"
    if fd.proto3_optional:
        return "optional"
    if fd.HasField("oneof_index"):
        return f"in oneof {desc.oneof_decl[fd.oneof_index].name}"
    return "singular"


def _loc_or_file(snap: Snapshot, full_name: str, file: str) -> model.Location:
    loc = snap.element_location(full_name)
    if loc.file:
        return loc
    if file in snap.fdescs:
        return snap.file_location(file)
    return model.Location(file)


class FieldNumberKept(Rule):
    id = "FIELD_NUMBER_KEPT"
    category = Category.WIRE
    default = Severity.ERROR
    mode = Mode.BREAKING
    summary = "A removed field's number and name are reserved; no number changes meaning."
    rationale = (
        "A peer built with the old schema decodes a field number with the old "
        "meaning. Reusing the number of a removed field, or giving an existing "
        "number to another field, makes old and new peers misread each other "
        "without any error."
    )
    fix = "Reserve the number and the name of removed fields; give new fields new numbers."

    def check(self, ctx: Context) -> Iterable[Finding]:
        cand = ctx.candidate
        for name, b, c in _pairs(ctx, "messages"):
            msg_short = name.rsplit(".", 1)[-1]
            c_fields = {f.number: f for f in c.desc.field}
            for bf in b.desc.field:
                cf = c_fields.get(bf.number)
                if cf is None:
                    num_ok = _reserved_number(c.desc, bf.number, inclusive_end=False)
                    name_ok = bf.name in c.desc.reserved_name
                    if num_ok and name_ok:
                        continue
                    missing = []
                    if not num_ok:
                        missing.append(f"reserved {bf.number};")
                    if not name_ok:
                        missing.append(f'reserved "{bf.name}";')
                    yield self.finding(
                        ctx,
                        cand.element_location(name),
                        f"{name}.{bf.name}",
                        f"field {name}.{bf.name} = {bf.number} was removed without reserving "
                        "its number and name; a later field may reuse them, and peers would "
                        "misread it",
                        f"Add {' '.join(repr_ for repr_ in missing)} to message {msg_short}.",
                    )
                elif cf.name != bf.name and (
                    _field_type(cf) != _field_type(bf) or cf.type_name != bf.type_name
                ):
                    yield self.finding(
                        ctx,
                        cand.field_location(name, cf.number),
                        f"{name}.{cf.name}",
                        f"field number {cf.number} of {name} now means {cf.name} "
                        f"({_field_type(cf)}) instead of {bf.name} ({_field_type(bf)}); "
                        "peers of the old schema misread it",
                        f'Give {cf.name} a new number, and reserve {bf.number} and "{bf.name}".',
                    )
            b_names = set(b.desc.reserved_name)
            for cf in c.desc.field:
                if cf.number in {f.number for f in b.desc.field}:
                    continue
                if _reserved_number(b.desc, cf.number, inclusive_end=False) or cf.name in b_names:
                    yield self.finding(
                        ctx,
                        cand.field_location(name, cf.number),
                        f"{name}.{cf.name}",
                        f"field {name}.{cf.name} = {cf.number} reuses a number or name the "
                        "baseline reserved",
                        "Give the field a number and a name that were never used.",
                    )


class FieldTypeKept(Rule):
    id = "FIELD_TYPE_KEPT"
    category = Category.WIRE
    default = Severity.ERROR
    mode = Mode.BREAKING
    summary = "Field types change only within the groups protobuf documents as compatible."
    rationale = (
        "Peers of different revisions must decode each other's encoding of a field. "
        "Protobuf documents which type changes keep the wire format (for example "
        "`int32` to `int64`, `sint32` to `sint64`, `string` to `bytes`); others make "
        "peers misread the value or reject the message. With `field_types.strict` "
        "every change is reported, since even compatible changes change the C and "
        "C++ types of the generated code."
    )
    fix = "Keep the field type, or add a new field with the new type and a new number."

    def check(self, ctx: Context) -> Iterable[Finding]:
        strict = ctx.config.strict_field_types
        cand = ctx.candidate
        for name, b, c in _pairs(ctx, "messages"):
            c_fields = {f.number: f for f in c.desc.field}
            for bf in b.desc.field:
                cf = c_fields.get(bf.number)
                if cf is None or cf.name != bf.name:
                    continue
                old, new = _field_type(bf), _field_type(cf)
                if old == new and cf.type_name == bf.type_name:
                    continue
                if old == new:
                    what = f"from {bf.type_name.lstrip('.')} to {cf.type_name.lstrip('.')}"
                    compatible = False
                else:
                    what = f"from {old} to {new}"
                    compatible = any({old, new} <= g for g in _COMPATIBLE)
                if compatible and not strict:
                    continue
                note = (
                    "; the wire format stays compatible, but the generated types change"
                    if compatible
                    else "; peers of the other revision misread the value or reject the message"
                )
                yield self.finding(
                    ctx,
                    cand.field_location(name, cf.number),
                    f"{name}.{cf.name}",
                    f"field {name}.{cf.name} changes type {what}{note}",
                )


class FieldCardinalityKept(Rule):
    id = "FIELD_CARDINALITY_KEPT"
    category = Category.WIRE
    default = Severity.ERROR
    mode = Mode.BREAKING
    summary = (
        "Singular, `optional` and repeated stay as they are; "
        "fields neither enter nor leave a `oneof`."
    )
    rationale = (
        "Changing between singular, `optional` and repeated changes how peers decode "
        "and merge the field (a repeated scalar is packed, a singular one is not; "
        "presence is lost or gained). Moving a field into or out of a `oneof` makes "
        "a peer clear other fields when it decodes it."
    )
    fix = "Keep the cardinality, or add a new field with a new number."

    def check(self, ctx: Context) -> Iterable[Finding]:
        cand = ctx.candidate
        for name, b, c in _pairs(ctx, "messages"):
            c_fields = {f.number: f for f in c.desc.field}
            for bf in b.desc.field:
                cf = c_fields.get(bf.number)
                if cf is None or cf.name != bf.name:
                    continue
                old, new = _cardinality(bf, b.desc), _cardinality(cf, c.desc)
                if old != new:
                    yield self.finding(
                        ctx,
                        cand.field_location(name, cf.number),
                        f"{name}.{cf.name}",
                        f"field {name}.{cf.name} changes from {old} to {new}",
                    )


class EnumValueKept(Rule):
    id = "ENUM_VALUE_KEPT"
    category = Category.WIRE
    default = Severity.ERROR
    mode = Mode.BREAKING
    summary = "Enum values are not removed without reserving them, and keep their numbers."
    rationale = (
        "A peer of the old schema still sends a removed value; reusing its number "
        "later gives it another meaning. A value whose number changes is decoded "
        "as another value by peers of the other revision."
    )
    fix = "Reserve the number and the name of removed values; never renumber a value."

    def check(self, ctx: Context) -> Iterable[Finding]:
        cand = ctx.candidate
        for name, b, c in _pairs(ctx, "enums"):
            c_by_number = {v.number for v in c.desc.value}
            c_by_name = {v.name: v.number for v in c.desc.value}
            for bv in b.desc.value:
                if bv.name in c_by_name and c_by_name[bv.name] != bv.number:
                    yield self.finding(
                        ctx,
                        cand.value_location(name, bv.name),
                        f"{name}.{bv.name}",
                        f"enum value {bv.name} of {name} changes its number from "
                        f"{bv.number} to {c_by_name[bv.name]}",
                        "Keep the number; add a new value instead.",
                    )
                elif bv.number not in c_by_number and bv.name not in c_by_name:
                    num_ok = _reserved_number(c.desc, bv.number, inclusive_end=True)
                    name_ok = bv.name in c.desc.reserved_name
                    if num_ok and name_ok:
                        continue
                    yield self.finding(
                        ctx,
                        cand.element_location(name),
                        f"{name}.{bv.name}",
                        f"enum value {name}.{bv.name} = {bv.number} was removed without "
                        "reserving its number and name",
                        f'Add reserved {bv.number}; and reserved "{bv.name}"; to the enum.',
                    )


def _model_pairs(
    ctx: Context,
) -> Iterator[tuple[model.Message, model.Message, dict[int, tuple[model.Field, model.Field]]]]:
    base = ctx.baseline
    assert base is not None
    files = set(base.inputs)
    for name, bm in base.schema.messages.items():
        cm = ctx.candidate.schema.messages.get(name)
        if cm is None or bm.file not in files:
            continue
        cf = {f.number: f for f in cm.all_fields()}
        pairs = {
            f.number: (f, cf[f.number])
            for f in bm.all_fields()
            if f.number in cf and cf[f.number].name == f.name
        }
        yield bm, cm, pairs


class BoundsKept(Rule):
    id = "BOUNDS_KEPT"
    category = Category.NANOPB
    default = Severity.ERROR
    mode = Mode.BREAKING
    summary = "The bound of an existing field is unchanged."
    rationale = (
        "nanopb rejects a message whose field exceeds the receiver's bound. A lower "
        "bound breaks the new decoder on messages from old peers that use the old "
        "bound; a higher one breaks the old peers' decoders on messages of the new "
        "revision. With `bounds.allow_increase` higher bounds are accepted, for "
        "systems where every receiver is upgraded first."
    )
    fix = "Keep the bound, or add a new field with the new bound and a new number."

    def check(self, ctx: Context) -> Iterable[Finding]:
        allow_up = ctx.config.allow_bound_increase
        for _bm, cm, pairs in _model_pairs(ctx):
            for bf, cf in pairs.values():
                for what, old, new in (
                    ("max_count", bf.max_count, cf.max_count),
                    (
                        "max_length" if cf.kind is model.Kind.STRING else "max_size",
                        bf.max_size,
                        cf.max_size,
                    ),
                ):
                    if old is None or new is None or old == new:
                        continue
                    name = f"{cm.full_name}.{cf.name}"
                    if new < old:
                        reason = (
                            f"{what} of field {name} shrinks from {old} to {new}; the new "
                            "decoder rejects messages of old peers that use the old bound"
                        )
                    elif allow_up:
                        continue
                    else:
                        reason = (
                            f"{what} of field {name} grows from {old} to {new}; decoders of "
                            f"old peers reject messages of the new revision that exceed {old}"
                        )
                    yield self.finding(ctx, cf.location, name, reason)


class EnumSizeKept(Rule):
    id = "ENUM_SIZE_KEPT"
    category = Category.NANOPB
    default = Severity.ERROR
    mode = Mode.BREAKING
    summary = "The storage size of an existing enum is unchanged under the target assumptions."
    rationale = (
        "nanopb stores a received enum value in a field of the enum's size, and "
        "rejects the whole message when the value does not fit. With short enums "
        "(the ARM EABI default) a nanopb C enum takes 1 octet up to value 255; a new "
        "value of 256 makes it 2 octets in the new revision, and peers built with "
        "the old schema reject messages carrying it. The rule judges the peers "
        "named in `target.peers`, with `target.short_enums` and `target.enum_size`."
    )
    fix = "Add a new enum type with enum_intsize: IS_32 and a new field number."

    def check(self, ctx: Context) -> Iterable[Finding]:
        base = ctx.baseline
        assert base is not None
        files = set(base.inputs)
        cfg = ctx.config
        for name, be in base.schema.enums.items():
            ce = ctx.candidate.schema.enums.get(name)
            if ce is None or be.file not in files:
                continue
            for peer in cfg.peers:
                old, new = enum_storage(be, peer, cfg), enum_storage(ce, peer, cfg)
                if old == new:
                    continue
                short_name = short(name, ".".join(ce.package))
                if new > old:
                    outside = [
                        v for v in ce.values if v.number > be.max_value or v.number < be.min_value
                    ]
                    trigger = max(outside, key=lambda v: abs(v.number)) if outside else None
                    loc = trigger.location if trigger else ce.location
                    if trigger:
                        reason = (
                            f"enum {short_name} grows from {old} to {new} bytes (value "
                            f"{trigger.number}); peers built with the old schema reject "
                            "messages carrying the new value"
                        )
                    else:
                        reason = (
                            f"enum {short_name} grows from {old} to {new} bytes; the layout "
                            "of every structure holding it changes"
                        )
                else:
                    loc = ce.location
                    reason = (
                        f"enum {short_name} shrinks from {old} to {new} bytes; the layout "
                        "of every structure holding it changes, and peers of the new "
                        "schema reject values of the old one that no longer fit"
                    )
                yield self.finding(ctx, loc, name, reason, peer=peer)
                break


class EnumIntsizeKept(Rule):
    id = "ENUM_INTSIZE_KEPT"
    category = Category.NANOPB
    default = Severity.ERROR
    mode = Mode.BREAKING
    summary = "`enum_intsize` of an existing enum is unchanged."
    rationale = (
        "`enum_intsize` fixes how many octets nanopb stores an enum in, and with it "
        "the largest value peers accept and the layout of the messages holding it."
    )
    fix = (
        "Keep enum_intsize; to widen an enum, add a new enum type with "
        "enum_intsize: IS_32 and a new field number."
    )

    def check(self, ctx: Context) -> Iterable[Finding]:
        base = ctx.baseline
        assert base is not None
        files = set(base.inputs)

        def text(bits: int) -> str:
            return f"IS_{bits}" if bits else "not set"

        for name, be in base.schema.enums.items():
            ce = ctx.candidate.schema.enums.get(name)
            if ce is None or be.file not in files:
                continue
            old, new = be.options.enum_intsize, ce.options.enum_intsize
            if old != new:
                yield self.finding(
                    ctx,
                    ce.location,
                    name,
                    f"enum_intsize of enum {name} changes from {text(old)} to {text(new)}",
                )


class IntSizeKept(Rule):
    id = "INT_SIZE_KEPT"
    category = Category.NANOPB
    default = Severity.ERROR
    mode = Mode.BREAKING
    summary = "`int_size` of an existing field is unchanged or larger."
    rationale = (
        "`int_size` narrows the C and C++ type of an integer field; nanopb rejects a "
        "message whose value does not fit. Narrowing a field makes the new peers "
        "reject values that old peers send."
    )
    fix = "Keep int_size at its old width or larger."

    def check(self, ctx: Context) -> Iterable[Finding]:
        for _bm, cm, pairs in _model_pairs(ctx):
            for bf, cf in pairs.values():
                if bf.kind is not model.Kind.SCALAR or cf.kind is not model.Kind.SCALAR:
                    continue
                old, new = scalar_bits(bf.ctype), scalar_bits(cf.ctype)
                if old is None or new is None or new >= old:
                    continue
                name = f"{cm.full_name}.{cf.name}"
                if bf.proto_type != cf.proto_type:
                    cause = f"type {bf.proto_type} to {cf.proto_type}"
                    fix = f"Keep the type {bf.proto_type}, or add a new field with a new number."
                else:
                    cause = "int_size"
                    fix = f"Keep int_size at IS_{old} or larger."
                yield self.finding(
                    ctx,
                    cf.location,
                    name,
                    f"field {name} narrows from {old} to {new} bits ({cause}); peers of "
                    f"the new schema reject values beyond {new} bits that old peers send",
                    fix,
                )


class MaxSizeGrowth(Rule):
    id = "MAX_SIZE_GROWTH"
    category = Category.NANOPB
    default = Severity.WARNING
    mode = Mode.BREAKING
    summary = "The maximum encoded size of a message grows."
    rationale = (
        "Peers size their receive and transmit buffers by the maximum encoded size "
        "(`max_encoded_size`, the `_size` macro of nanopb C). When it grows, buffers "
        "of peers built with the old schema may be too small for messages of the "
        "new revision."
    )
    fix = "Check that the buffers of all peers hold the new maximum size."

    def check(self, ctx: Context) -> Iterable[Finding]:
        base = ctx.baseline
        assert base is not None
        old_sizes = resolved_sizes(base.schema)
        new_sizes = resolved_sizes(ctx.candidate.schema)
        files = set(base.inputs)
        for name, bm in base.schema.messages.items():
            cm = ctx.candidate.schema.messages.get(name)
            if cm is None or bm.file not in files or cm.map_entry:
                continue
            old, new = old_sizes.get(name), new_sizes.get(name)
            if old is None or new is None or new <= old:
                continue
            yield self.finding(
                ctx,
                cm.location,
                name,
                f"the maximum encoded size of {name} grows from {old} to {new} octets",
                f"Check that the buffers of all peers hold {new} octets.",
                old=str(old),
                new=str(new),
            )


class NameKept(Rule):
    id = "NAME_KEPT"
    category = Category.SOURCE
    default = Severity.WARNING
    mode = Mode.BREAKING
    summary = "Packages, messages, fields, enums and values keep their names."
    rationale = (
        "Renames do not affect the wire format, but code written against the "
        "generated API no longer compiles: the structs, members and enum "
        "constants are named after the schema."
    )
    fix = "Keep the old name, or update all code using it together with the schema."

    def check(self, ctx: Context) -> Iterable[Finding]:
        base = ctx.baseline
        assert base is not None
        cand = ctx.candidate
        files = set(base.inputs)
        for fname in base.inputs:
            bf, cf = base.fdescs.get(fname), cand.fdescs.get(fname)
            if bf is not None and cf is not None and bf.package != cf.package:
                yield self.finding(
                    ctx,
                    cand.file_location(fname),
                    fname,
                    f"package of {fname} changes from {bf.package or '(none)'} to "
                    f"{cf.package or '(none)'}",
                )
        for index in ("messages", "enums"):
            b_index = base.messages if index == "messages" else base.enums
            c_index = cand.messages if index == "messages" else cand.enums
            kind = "message" if index == "messages" else "enum"
            for name, b in b_index.items():
                if b.file not in files or name in c_index:
                    continue
                if index == "messages" and b.desc.options.map_entry:
                    continue
                parent = name.rsplit(".", 1)[0]
                yield self.finding(
                    ctx,
                    _loc_or_file(cand, parent, b.file),
                    name,
                    f"{kind} {name} was removed or renamed",
                )
        for name, b, c in _pairs(ctx, "messages"):
            if b.desc.options.map_entry:
                continue
            c_fields = {f.number: f for f in c.desc.field}
            for bfd in b.desc.field:
                cfd = c_fields.get(bfd.number)
                if (
                    cfd is not None
                    and cfd.name != bfd.name
                    and _field_type(cfd) == _field_type(bfd)
                ):
                    yield self.finding(
                        ctx,
                        cand.field_location(name, cfd.number),
                        f"{name}.{cfd.name}",
                        f"field {name}.{bfd.name} is renamed to {cfd.name}",
                    )
        for name, b, c in _pairs(ctx, "enums"):
            c_names = {v.name for v in c.desc.value}
            c_by_number = {v.number: v.name for v in c.desc.value}
            for bv in b.desc.value:
                if bv.name not in c_names and bv.number in c_by_number:
                    yield self.finding(
                        ctx,
                        cand.value_location(name, c_by_number[bv.number]),
                        f"{name}.{bv.name}",
                        f"enum value {bv.name} of {name} is renamed to {c_by_number[bv.number]}",
                    )


class FileKept(Rule):
    id = "FILE_KEPT"
    category = Category.SOURCE
    default = Severity.OFF
    mode = Mode.BREAKING
    summary = "Types stay in their file."
    rationale = (
        "Each proto file gives one generated header; moving a type to another file "
        "changes the header that code using it has to include."
    )
    fix = "Keep the type in its file, or update the includes of the code using it."

    def check(self, ctx: Context) -> Iterable[Finding]:
        for index in ("messages", "enums"):
            for name, b, c in _pairs(ctx, index):
                if b.file != c.file:
                    yield self.finding(
                        ctx,
                        ctx.candidate.element_location(name),
                        name,
                        f"{name} moves from {b.file} to {c.file}",
                    )


BREAKING_RULES: list[type[Rule]] = [
    FieldNumberKept,
    FieldTypeKept,
    FieldCardinalityKept,
    EnumValueKept,
    BoundsKept,
    EnumSizeKept,
    EnumIntsizeKept,
    IntSizeKept,
    MaxSizeGrowth,
    NameKept,
    FileKept,
]
