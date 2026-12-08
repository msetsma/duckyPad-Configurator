"""TypeScript types of the core's message records (F2 phase 3), generated from ``protocol``.

``render()`` is the whole ``app/src/generated/core-protocol.ts``: ``PROTOCOL``, ``OTHER_SESSION``, one
``type`` per enum and named union, and one ``interface`` per record, with the
docstrings as comments. It walks every name in ``protocol.__all__`` and every
record a field names, so a new record or enum needs no change here.
``tests/core_process/test_ts_types.py`` fails when the checked-in file differs;
rewrite it from the repo root with
``uv --directory src run python -m dpconfig.entrypoints.core_process.ts_types``.

The emitter knows only what the records use: ``str``, ``int``, ``bool``, ``None``,
``Literal``, unions, ``tuple[X, ...]``, ``list[X]``, ``StrEnum`` and records. Anything else
raises ``TypeError``, and so does a field alias (the TypeScript key would not
match the wire), so a new kind of field cannot slip through unnoticed.

Every field of a core message is required, since the core writes every field
(``model_dump``, nulls included). A field of a UI message is optional when it has
a default, except a ``Literal`` tag, which the discriminated parse needs.
"""

import inspect
import types
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Literal, TypeIs, Union, get_args, get_origin, get_type_hints

from dpconfig.entrypoints.core_process import protocol


__all__ = ['TS_PATH', 'main', 'render']

TS_PATH = Path(__file__).resolve().parents[4] / 'app' / 'src' / 'generated' / 'core-protocol.ts'
REGENERATE = 'uv --directory src run python -m dpconfig.entrypoints.core_process.ts_types'
_HEADER = (
    '// Generated from src/dpconfig/entrypoints/core_process/protocol.py by\n'
    '// dpconfig.entrypoints.core_process.ts_types. Do not edit; regenerate from the repo root with\n'
    f'// {REGENERATE}\n'
)
_OTHER_SESSION_COMMENT = (
    '/** `State.operation` while another core holds the one-core lock: every edit and operation is refused. */'
)


def _is_record(value: object) -> TypeIs[type[protocol.Record]]:
    return isinstance(value, type) and issubclass(value, protocol.Record) and value is not protocol.Record


def _is_enum(value: object) -> TypeIs[type[StrEnum]]:
    return isinstance(value, type) and issubclass(value, StrEnum)


def _is_union_alias(value: object) -> bool:
    return get_origin(value) is Annotated


def _comment(obj: object, indent: str = '') -> str:
    doc = obj.__dict__.get('__doc__') if isinstance(obj, type) else None
    if not doc:
        return ''
    lines = inspect.cleandoc(doc).replace('*/', '*\\/').splitlines()
    if len(lines) == 1:
        return f'{indent}/** {lines[0]} */\n'
    body = ''.join(f'{indent} *{" " + line if line else ""}\n' for line in lines)
    return f'{indent}/**\n{body}{indent} */\n'


def _literal(value: object) -> str:
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, str):
        return "'" + value.replace('\\', '\\\\').replace("'", "\\'") + "'"
    if isinstance(value, int):
        return str(value)
    raise TypeError(f'no TypeScript for the literal {value!r}')


class _Writer:
    """Turns annotations into TypeScript and collects the records and enums they name, in the order it meets them."""

    def __init__(self, aliases: dict[str, object]) -> None:
        self.aliases = aliases
        self.named: list[type[protocol.Record] | type[StrEnum]] = []

    def ts(self, annotation: object) -> str:
        for name, alias in self.aliases.items():
            if annotation == alias:
                return name
        if annotation is None or annotation is type(None):
            return 'null'
        if annotation is str:
            return 'string'
        if annotation is bool:
            return 'boolean'
        if annotation is int or annotation is float:
            return 'number'
        if _is_record(annotation) or _is_enum(annotation):
            if annotation not in self.named:
                self.named.append(annotation)
            return annotation.__name__
        return self.expand(annotation)

    def expand(self, annotation: object) -> str:
        origin, args = get_origin(annotation), get_args(annotation)
        if origin is Annotated:
            return self.ts(args[0])
        if origin is Literal:
            return ' | '.join(_literal(arg) for arg in args)
        if origin is Union or origin is types.UnionType:
            return ' | '.join(self.ts(arg) for arg in args)
        # Both become a readonly array: records are frozen, and a UI may still pass a mutable array.
        if (origin is tuple and len(args) == 2 and args[1] is Ellipsis) or (origin is list and len(args) == 1):
            item = self.ts(args[0])
            return f'readonly ({item})[]' if ' | ' in item else f'readonly {item}[]'
        raise TypeError(f'no TypeScript for {annotation!r}')


def _field_hints(model: type[protocol.Record]) -> dict[str, object]:
    """The annotation of each field, ``Annotated`` kept; class variables such as a command's ``kind`` are left out."""
    hints = get_type_hints(model, include_extras=True)
    return {name: hints[name] for name in model.model_fields}


def _client_records() -> set[type[protocol.Record]]:
    """Every record reachable from ``ClientMessage``: the ones the UI sends."""
    probe = _Writer({})
    probe.ts(protocol.ClientMessage)
    found = 0
    while found < len(probe.named):
        model = probe.named[found]
        if _is_record(model):
            for annotation in _field_hints(model).values():
                probe.ts(annotation)
        found += 1
    return {model for model in probe.named if _is_record(model)}


def _record_text(writer: _Writer, model: type[protocol.Record], sent_by_ui: bool) -> str:
    hints = _field_hints(model)
    lines = [f'{_comment(model)}export interface {model.__name__} {{']
    for name, info in model.model_fields.items():
        if info.alias or info.validation_alias or info.serialization_alias:
            raise TypeError(f'no TypeScript for the aliased field {model.__name__}.{name}')
        annotation = hints[name]
        optional = sent_by_ui and not info.is_required() and get_origin(annotation) is not Literal
        lines.append(f'  readonly {name}{"?" if optional else ""}: {writer.ts(annotation)};')
    lines.append('}')
    return '\n'.join(lines)


def _enum_text(enum: type[StrEnum]) -> str:
    return f'{_comment(enum)}export type {enum.__name__} = {" | ".join(_literal(m.value) for m in enum)};'


def render() -> str:
    """The whole ``core-protocol.ts``."""
    public = {name: getattr(protocol, name) for name in protocol.__all__}
    aliases = {name: value for name, value in public.items() if _is_union_alias(value)}
    writer = _Writer(aliases)
    client = _client_records()
    other_session = f'export const OTHER_SESSION = {_literal(protocol.OTHER_SESSION)};'
    blocks = [f'export const PROTOCOL = {protocol.PROTOCOL};', f'{_OTHER_SESSION_COMMENT}\n{other_session}']
    blocks += [f'export type {name} = {writer.expand(alias)};' for name, alias in aliases.items()]
    for value in public.values():
        if _is_record(value) or _is_enum(value):
            writer.ts(value)
    written = 0
    while written < len(writer.named):  # a record's fields can name further records and enums
        named = writer.named[written]
        blocks.append(_record_text(writer, named, named in client) if _is_record(named) else _enum_text(named))
        written += 1
    return _HEADER + '\n' + '\n\n'.join(blocks) + '\n'


def main() -> int:
    """Write ``TS_PATH``."""
    TS_PATH.parent.mkdir(parents=True, exist_ok=True)
    TS_PATH.write_text(render(), encoding='utf-8', newline='\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
