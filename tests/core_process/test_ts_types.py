"""F2 phase 3: the checked-in TypeScript types equal what ``ts_types`` generates from ``protocol``."""

from typing import Literal

import pytest
from pydantic import Field

from dpconfig.entrypoints.core_process import ts_types
from dpconfig.entrypoints.core_process.protocol import Record


def test_checked_in_file_is_current() -> None:
    assert ts_types.TS_PATH.is_file(), (
        f'{ts_types.TS_PATH} is missing; generate it from the repo root: {ts_types.REGENERATE}'
    )
    # read_text turns a CRLF checkout (Windows autocrlf) back into LF before the compare
    assert ts_types.TS_PATH.read_text(encoding='utf-8') == ts_types.render(), (
        f'{ts_types.TS_PATH} is stale; regenerate it from the repo root: {ts_types.REGENERATE}'
    )


class _Sent(Record):
    """A test record: a tag and a field with a default."""

    type: Literal['sent'] = 'sent'
    note: str | None = None
    count: int


def test_a_default_is_optional_only_in_a_ui_message_and_never_on_a_tag() -> None:
    writer = ts_types._Writer({})
    assert ts_types._record_text(writer, _Sent, sent_by_ui=True).splitlines()[-4:] == [
        "  readonly type: 'sent';",
        '  readonly note?: string | null;',
        '  readonly count: number;',
        '}',
    ]
    assert '  readonly note: string | null;' in ts_types._record_text(writer, _Sent, sent_by_ui=False)


def test_both_python_numbers_are_a_typescript_number() -> None:
    writer = ts_types._Writer({})
    assert (writer.ts(int), writer.ts(float)) == ('number', 'number')


@pytest.mark.parametrize('annotation', [bytes, dict[str, int], list, tuple[int, str], Literal[b'x']])
def test_an_unknown_annotation_raises(annotation: object) -> None:
    with pytest.raises(TypeError, match='no TypeScript'):
        ts_types._Writer({}).ts(annotation)


class _Aliased(Record):
    key_name: str = Field(alias='keyName')


def test_an_aliased_field_raises() -> None:
    with pytest.raises(TypeError, match=r'aliased field _Aliased\.key_name'):
        ts_types._record_text(ts_types._Writer({}), _Aliased, sent_by_ui=True)


@pytest.mark.parametrize(
    ('annotation', 'expected'),
    [
        (list[str], 'readonly string[]'),
        (tuple[str, ...], 'readonly string[]'),
        (list[int | None], 'readonly (number | null)[]'),
        (tuple[int | None, ...], 'readonly (number | null)[]'),
    ],
)
def test_a_list_and_a_variadic_tuple_become_readonly_arrays(annotation: object, expected: str) -> None:
    assert ts_types._Writer({}).ts(annotation) == expected
