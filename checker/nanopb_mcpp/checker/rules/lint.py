# SPDX-License-Identifier: Zlib
"""Check one revision of a schema."""

from __future__ import annotations

import os
from collections.abc import Iterable, Iterator

from nanopb_mcpp import model, validate
from nanopb_mcpp.naming import (
    COMMON_MACROS,
    CPP_KEYWORDS,
    CppNames,
    enum_prefix,
    enum_prefix_blocker,
    upper_snake,
)

from ..config import Config
from ..findings import Category, Finding, Mode, Severity
from .base import Context, Rule
from .util import resolved_sizes


def _bound_fix(f: model.Field) -> str:
    name = f"{f.message}.{f.name}"
    hint = validate.bound_hint(f)
    if not hint:
        return (
            f"Bound the fields of {f.type_name}, or break the recursion through it; "
            "nanopb stores a recursive message only with callbacks."
        )
    example = " ".join(f"{o}:{8 if o == 'max_count' else 16}" for o in hint.split(" and "))
    return f"Set {hint} in the .options file, for example '{name} {example}'."


class Proto3Only(Rule):
    id = "PROTO3_ONLY"
    category = Category.NANOPB
    default = Severity.ERROR
    mode = Mode.LINT
    summary = "Every file is proto3."
    rationale = (
        "nanopb-mcpp generates code for proto3 files only, including proto3 "
        "`optional`; proto2 and protobuf editions are rejected by the generator."
    )
    fix = 'Convert the file to `syntax = "proto3";`.'

    def check(self, ctx: Context) -> Iterable[Finding]:
        snap = ctx.candidate
        for name in snap.inputs:
            fd = snap.fdescs.get(name)
            if fd is None:
                continue
            syntax = fd.syntax or "proto2"
            if syntax != "proto3":
                yield self.finding(
                    ctx,
                    snap.file_location(name),
                    name,
                    f"{name} uses syntax {syntax}; nanopb-mcpp accepts proto3 only",
                    'Convert the file to syntax = "proto3".',
                )


class Bounded(Rule):
    id = "BOUNDED"
    category = Category.NANOPB
    default = Severity.ERROR
    mode = Mode.LINT
    summary = "Every string, bytes, repeated and map field has a bound."
    rationale = (
        "nanopb stores a field statically only when its size is bounded by "
        "`max_length`/`max_size` (strings, bytes) and `max_count` (repeated "
        "fields, maps). Without a bound nanopb falls back to callbacks, which "
        "nanopb-mcpp does not support, and nanopb C peers need code of their own."
    )
    fix = "Set the bound in the `.options` file of the proto file."

    def check(self, ctx: Context) -> Iterable[Finding]:
        schema = ctx.candidate.schema
        for msg in ctx.candidate.input_messages():
            for f in msg.all_fields():
                p = validate.unbounded(f, schema)
                if p is None:
                    continue
                reason = p.message.split(": set ", 1)[0]
                yield self.finding(ctx, f.location, p.element, reason, _bound_fix(f))


class MaxSize(Rule):
    id = "MAX_SIZE"
    category = Category.NANOPB
    default = Severity.OFF
    mode = Mode.LINT
    summary = "The maximum encoded size of a message is within the configured limit."
    rationale = (
        "Buffers for encoded messages are sized by `max_encoded_size` (or the "
        "`_size` macro of nanopb C). A limit keeps them within what a device "
        "or a transport can hold. The rule is off unless `limits.max_encoded_size` "
        "or `limits.messages` is configured; then it is an error."
    )
    fix = "Lower the bounds of the message's fields, or raise the limit."

    def default_severity(self, config: Config) -> Severity:
        if config.max_encoded_size is not None or config.message_limits:
            return Severity.ERROR
        return Severity.OFF

    def check(self, ctx: Context) -> Iterable[Finding]:
        cfg = ctx.config
        sizes = resolved_sizes(ctx.candidate.schema)
        for msg in ctx.candidate.input_messages():
            if msg.map_entry:
                continue
            limit = cfg.message_limits.get(msg.full_name, cfg.max_encoded_size)
            size = sizes.get(msg.full_name)
            if limit is None or size is None or size <= limit:
                continue
            yield self.finding(
                ctx,
                msg.location,
                msg.full_name,
                f"message {msg.full_name} needs up to {size} octets encoded, "
                f"more than the limit of {limit}",
            )


class CNameUnique(Rule):
    id = "C_NAME_UNIQUE"
    category = Category.SOURCE
    default = Severity.ERROR
    mode = Mode.LINT
    summary = "No two types map to the same C or C++ identifier."
    rationale = (
        "nanopb flattens package and nesting into one C identifier, so `a.B_C` and "
        "the nested `a.B.C` both become `a_B_C`; nanopb-mcpp names nested types "
        "`B_C` in the package namespace the same way. The generated code cannot "
        "hold both."
    )
    fix = "Rename one of the types."

    def check(self, ctx: Context) -> Iterable[Finding]:
        snap = ctx.candidate
        schema = snap.schema
        inputs = set(snap.inputs)
        by_c: dict[str, list[model.Message | model.EnumType]] = {}
        types: list[model.Message | model.EnumType] = [
            *schema.messages.values(),
            *schema.enums.values(),
        ]
        for t in types:
            by_c.setdefault(t.c_name, []).append(t)
        reported: set[str] = set()
        for c_name, types in by_c.items():
            names = sorted({t.full_name for t in types})
            if len(names) < 2:
                continue
            for t in types:
                if t.file in inputs and t.full_name not in reported:
                    reported.add(t.full_name)
                    others = ", ".join(n for n in names if n != t.full_name)
                    yield self.finding(
                        ctx,
                        t.location,
                        t.full_name,
                        f"{t.full_name} and {others} map to the same C name {c_name}",
                    )
        cpp = CppNames(schema)
        for f in snap.input_files():
            for p in validate.type_name_conflicts(schema, f, cpp):
                if p.element not in reported:
                    reported.add(p.element)
                    yield self.finding(ctx, p.location, p.element, p.message)


class CppNameConflict(Rule):
    id = "CPP_NAME_CONFLICT"
    category = Category.SOURCE
    default = Severity.WARNING
    mode = Mode.LINT
    summary = (
        "No names that need renaming in C++: keywords, common macros, enum values after "
        "the prefix is dropped, and names the generated structs declare."
    )
    rationale = (
        "The generator gives a name that is a C++ keyword or a common macro (`EOF`, "
        "`NULL`, `DEBUG`, `ERROR`, `min`, `max`, Zephyr's `BIT`) a trailing underscore "
        "(`class` gives the member `class_`), because a macro breaks the generated code "
        "wherever it is defined; code written against the schema has to know the "
        "changed name. Enum values drop the enum's prefix (`SEVERITY_ERROR` becomes "
        "`Severity::ERROR`), so a value can become a macro name only once the prefix is "
        "dropped, and an enum keeps every prefix when one stripped name is not a valid "
        "identifier. Names that two elements would both declare in one struct or oneof "
        "class (a field `field_number`, a oneof member `which`, a oneof `source` beside "
        "a nested message `Source`) stop the generator."
    )
    fix = "Rename the element."

    def _word(self, word: str) -> str | None:
        if word in CPP_KEYWORDS:
            return f"is the C++ keyword {word}; the generated name is {word}_"
        if word in COMMON_MACROS:
            return f"has the name of the common macro {word}; the generated name is {word}_"
        return None

    def check(self, ctx: Context) -> Iterator[Finding]:
        snap = ctx.candidate
        names = CppNames(snap.schema)
        seen: set[tuple[str, str]] = set()
        for f in snap.input_files():
            for part in f.package_parts:
                why = self._word(part)
                if why and (f.name, part) not in seen:
                    seen.add((f.name, part))
                    yield self.finding(
                        ctx, snap.file_location(f.name), f.package, f"package part '{part}' {why}"
                    )
            for e in f.enums:
                why = self._word(e.local[-1])
                if why:
                    yield self.finding(ctx, e.location, e.full_name, f"enum {e.full_name} {why}")
                yield from self._enum_values(ctx, e)
                for p in validate.enum_conflicts(e):
                    yield self.finding(ctx, p.location, p.element, p.message.rsplit("; ", 1)[0])
            for m in f.messages:
                if m.map_entry:
                    continue
                why = self._word(m.local[-1])
                if why:
                    yield self.finding(ctx, m.location, m.full_name, f"message {m.full_name} {why}")
                for fld in m.all_fields():
                    why = self._word(fld.name)
                    if why:
                        yield self.finding(
                            ctx,
                            fld.location,
                            f"{m.full_name}.{fld.name}",
                            f"field {m.full_name}.{fld.name} {why}",
                        )
                for o in m.oneofs():
                    why = self._word(o.name)
                    if why:
                        yield self.finding(
                            ctx,
                            o.location,
                            f"{m.full_name}.{o.name}",
                            f"oneof {m.full_name}.{o.name} {why}",
                        )
                for p in validate.name_conflicts(m, names):
                    yield self.finding(ctx, p.location, p.element, p.message.rsplit("; ", 1)[0])

    def _enum_values(self, ctx: Context, e: model.EnumType) -> Iterator[Finding]:
        prefix = enum_prefix(e)
        blocker = enum_prefix_blocker(e)
        dropped = blocker is None
        if blocker is not None and all(v.name.startswith(prefix) for v in e.values):
            yield self.finding(
                ctx,
                e.location,
                e.full_name,
                f"enum {e.full_name} keeps the prefix {prefix} on every value, because "
                f"{blocker} without it is not a valid C++ name or equals another value's name",
            )
        for v in e.values:
            base = v.name[len(prefix) :] if dropped else v.name
            why = self._word(base)
            if why:
                what = f"without the prefix {prefix} " if dropped else ""
                yield self.finding(
                    ctx,
                    v.location,
                    f"{e.full_name}.{v.name}",
                    f"enum value {v.name} {what}{why}",
                )


class EnumNoNegative(Rule):
    id = "ENUM_NO_NEGATIVE"
    category = Category.WIRE
    default = Severity.ERROR
    mode = Mode.LINT
    summary = "No enum has a negative value."
    rationale = (
        "nanopb decodes an enum without negative values as unsigned. A receiver "
        "built before a negative value was added rejects every message that carries "
        "it, because a negative varint does not fit the unsigned field. An enum "
        "with a negative value from the start also costs 10 octets per value on "
        "the wire."
    )
    fix = "Use a value of zero or more."

    def check(self, ctx: Context) -> Iterable[Finding]:
        for e in ctx.candidate.input_enums():
            for v in e.values:
                if v.number < 0:
                    yield self.finding(
                        ctx,
                        v.location,
                        f"{e.full_name}.{v.name}",
                        f"enum value {e.full_name}.{v.name} is negative ({v.number}); "
                        "peers that decode the enum as unsigned reject it",
                    )


class EnumIntsizeFits(Rule):
    id = "ENUM_INTSIZE_FITS"
    category = Category.NANOPB
    default = Severity.ERROR
    mode = Mode.LINT
    summary = "Enum values fit the enum's `enum_intsize`."
    rationale = (
        "`enum_intsize` fixes the storage of an enum; nanopb C does not compile, and "
        "nanopb-mcpp stops, when a value does not fit it."
    )
    fix = "Set a larger `enum_intsize`, or remove the option."

    def check(self, ctx: Context) -> Iterable[Finding]:
        for e in ctx.candidate.input_enums():
            p = validate.enum_intsize_problem(e)
            if p:
                yield self.finding(
                    ctx,
                    p.location,
                    p.element,
                    p.message,
                    "Set a larger enum_intsize, or remove it.",
                )


class OptionsUnused(Rule):
    id = "OPTIONS_UNUSED"
    category = Category.NANOPB
    default = Severity.WARNING
    mode = Mode.LINT
    summary = "Every entry of an options file matches an element."
    rationale = (
        "nanopb ignores a line of an `.options` file that matches no element, so a "
        "mistyped name leaves a field without its intended bound or size, silently."
    )
    fix = "Correct the name in the pattern, or remove the line."

    def check(self, ctx: Context) -> Iterable[Finding]:
        snap = ctx.candidate
        matched: dict[tuple[str, str], bool] = {}
        entries: dict[tuple[str, str], model.OptionsEntry] = {}
        mine: set[str] = set()
        for f in snap.schema.files.values():
            for e in f.options_entries:
                key = (os.path.normpath(os.path.join(snap.root, e.location.file)), e.mask)
                matched[key] = matched.get(key, False) or e.matched
                entries.setdefault(key, e)
                if f.name in snap.inputs:
                    mine.add(key[0])
        for key, e in entries.items():
            if matched[key] or key[0] not in mine:
                continue
            yield self.finding(
                ctx,
                e.location,
                e.mask,
                f"pattern '{e.mask}' matches no element; nanopb ignores the line",
                "Correct the name in the pattern, or remove the line.",
            )


class OptionsUnsupported(Rule):
    id = "OPTIONS_UNSUPPORTED"
    category = Category.NANOPB
    default = Severity.ERROR
    mode = Mode.LINT
    summary = "No option that nanopb-mcpp rejects."
    rationale = (
        "Some nanopb options cannot be honoured by C++ classes (`type:FT_POINTER`, "
        "`type:FT_CALLBACK`, `packed_struct`, `anonymous_oneof`, `no_unions`, "
        "`submsg_callback` and others, see the options reference); the generator "
        "stops on them instead of ignoring them."
    )
    fix = "Remove the option; see the options reference for the supported ones."

    def check(self, ctx: Context) -> Iterable[Finding]:
        snap = ctx.candidate
        problems: list[validate.Problem] = []
        for f in snap.input_files():
            problems += validate.rejected_options(f.options, f.name, f.location)
            for e in f.enums:
                problems += validate.rejected_options(e.options, f"enum {e.full_name}", e.location)
            for m in f.messages:
                problems += validate.rejected_options(
                    m.options, f"message {m.full_name}", m.location
                )
                for oname, (oopts, oloc) in m.oneof_options.items():
                    problems += validate.rejected_options(
                        oopts, f"oneof {m.full_name}.{oname}", oloc
                    )
                for fld in m.all_fields():
                    problems += validate.rejected_options(
                        fld.options, f"field {m.full_name}.{fld.name}", fld.location
                    )
        seen: set[str] = set()
        for p in problems:
            if p.message in seen:
                continue
            seen.add(p.message)
            yield self.finding(ctx, p.location, p.element, p.message)


class UnusedType(Rule):
    id = "UNUSED_TYPE"
    category = Category.SOURCE
    default = Severity.OFF
    mode = Mode.LINT
    summary = "A message that no other message or configured root uses."
    rationale = (
        "A message that is neither a field type of another message nor a configured "
        "root (`roots`) is probably left over; its code still takes flash if used "
        "anywhere by mistake, and it confuses readers of the schema."
    )
    fix = "Remove the message, or add it to `roots`."

    def check(self, ctx: Context) -> Iterable[Finding]:
        snap = ctx.candidate
        used = set(ctx.config.roots)
        for el in snap.messages.values():
            for fd in el.desc.field:
                if fd.type_name:
                    used.add(fd.type_name.lstrip("."))
        for m in snap.input_messages():
            if m.map_entry or m.full_name in used:
                continue
            yield self.finding(
                ctx,
                m.location,
                m.full_name,
                f"message {m.full_name} is not used by any message and is not a configured root",
            )


class StyleEnumValuePrefix(Rule):
    id = "STYLE_ENUM_VALUE_PREFIX"
    category = Category.SOURCE
    default = Severity.OFF
    mode = Mode.LINT
    summary = "Enum values start with the enum name in UPPER_SNAKE_CASE."
    rationale = (
        "The protobuf style guide prefixes enum values with the enum name, because "
        "values of top-level enums share the package scope in C and C++."
    )
    fix = "Prefix the value with the enum name in UPPER_SNAKE_CASE."

    def check(self, ctx: Context) -> Iterable[Finding]:
        for e in ctx.candidate.input_enums():
            prefix = upper_snake(e.local[-1]) + "_"
            for v in e.values:
                if not v.name.startswith(prefix):
                    yield self.finding(
                        ctx,
                        v.location,
                        f"{e.full_name}.{v.name}",
                        f"enum value {v.name} of {e.full_name} does not start with {prefix}",
                        f"Rename it to {prefix}{v.name}.",
                    )


class StyleEnumZeroValue(Rule):
    id = "STYLE_ENUM_ZERO_VALUE"
    category = Category.SOURCE
    default = Severity.OFF
    mode = Mode.LINT
    summary = "The zero value of an enum is named `<PREFIX>_UNSPECIFIED`."
    rationale = (
        "A proto3 field that is not set reads as zero; the style guide reserves the "
        "zero value for 'not specified', named with the suffix `_UNSPECIFIED`."
    )
    fix = "Name the zero value `<ENUM_NAME>_UNSPECIFIED`."

    def check(self, ctx: Context) -> Iterable[Finding]:
        for e in ctx.candidate.input_enums():
            zero = [v for v in e.values if v.number == 0]
            if zero and not zero[0].name.endswith("_UNSPECIFIED"):
                want = upper_snake(e.local[-1]) + "_UNSPECIFIED"
                yield self.finding(
                    ctx,
                    zero[0].location,
                    f"{e.full_name}.{zero[0].name}",
                    f"the zero value {zero[0].name} of {e.full_name} is not named *_UNSPECIFIED",
                    f"Rename it to {want}.",
                )


class StyleFileLayout(Rule):
    id = "STYLE_FILE_LAYOUT"
    category = Category.SOURCE
    default = Severity.OFF
    mode = Mode.LINT
    summary = "Files lie in the directory of their package and have lower_snake_case names."
    rationale = (
        "The style guide places `package foo.bar.v1` in `foo/bar/v1/`, which keeps "
        "import paths, generated include paths and namespaces in step."
    )
    fix = "Move the file to the directory of its package."

    def check(self, ctx: Context) -> Iterable[Finding]:
        snap = ctx.candidate
        for f in snap.input_files():
            loc = snap.file_location(f.name)
            want = f.package.replace(".", "/")
            have = os.path.dirname(f.name)
            if f.package and have != want:
                yield self.finding(
                    ctx,
                    loc,
                    f.name,
                    f"{f.name} declares package {f.package} but is not in {want}/",
                    f"Move it to {want}/{os.path.basename(f.name)}.",
                )
            base = os.path.basename(f.name)[: -len(".proto")]
            if base != base.lower() or "-" in base:
                yield self.finding(
                    ctx,
                    loc,
                    f.name,
                    f"file name {os.path.basename(f.name)} is not lower_snake_case",
                    f"Rename it to {upper_snake(base).lower().replace('-', '_')}.proto.",
                )


LINT_RULES: list[type[Rule]] = [
    Proto3Only,
    Bounded,
    MaxSize,
    CNameUnique,
    CppNameConflict,
    EnumNoNegative,
    EnumIntsizeFits,
    OptionsUnused,
    OptionsUnsupported,
    UnusedType,
    StyleEnumValuePrefix,
    StyleEnumZeroValue,
    StyleFileLayout,
]
