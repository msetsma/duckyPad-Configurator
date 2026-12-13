"""F22d: the snippet files (``snippet_store``) and the name rules (``domain.snippet``).

One JSON file per snippet, named by its id whatever the snippet is called. A bad file is skipped
with a WARNING and never fails a load; a write replaces the file in one step.
"""

import json
import logging
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from dpconfig.domain.key_clip import KeyClip
from dpconfig.domain.snippet import Snippet, SnippetError, check_new_name, snippet_name, sorted_snippets
from dpconfig.entrypoints.core_process import snippet_store
from dpconfig.entrypoints.core_process.snippet_store import MAX_FILE_BYTES, SnippetStore, new_snippet_id


CLIP = KeyClip(
    name='Copy',
    name_line2='Text',
    color=(238, 130, 238),
    allow_abort=True,
    dont_repeat=False,
    press_script='CONTROL c\n',
    release_script='STRING released\n',
)
ODD_NAMES = ('CON', 'a/b\\c:d*e?f"g<h>i|j', '..', ' spaced ', 'ünï ✓ 🦆', 'x' * 40)


@pytest.fixture
def warnings(caplog: pytest.LogCaptureFixture) -> Iterator[pytest.LogCaptureFixture]:
    """The console log's records (it does not propagate to the root logger)."""
    console = logging.getLogger('duckypad.console')
    console.addHandler(caplog.handler)
    caplog.set_level(logging.DEBUG, logger='duckypad.console')
    yield caplog
    console.removeHandler(caplog.handler)


def _snippet(name: str = 'Copy text', clip: KeyClip = CLIP) -> Snippet:
    return Snippet(id=new_snippet_id(), name=name, clip=clip)


@pytest.mark.parametrize('name', ODD_NAMES)
def test_a_snippet_survives_the_round_trip_under_a_safe_file_name(tmp_path: Path, name: str) -> None:
    store = SnippetStore(tmp_path / 'snippets')
    snippet = _snippet(snippet_name(name))
    store.write(snippet)
    assert [path.name for path in store.folder.iterdir()] == [f'{snippet.id}.json']
    assert store.load() == (snippet,)
    assert json.loads((store.folder / f'{snippet.id}.json').read_text('utf-8'))['name'] == name.strip()


def test_a_key_with_no_colour_or_names_round_trips(tmp_path: Path) -> None:
    store = SnippetStore(tmp_path)
    bare = KeyClip(
        name=None, name_line2=None, color=None, allow_abort=False, dont_repeat=True, press_script='', release_script=''
    )
    snippet = _snippet(clip=bare)
    store.write(snippet)
    assert store.load() == (snippet,)


def test_a_missing_folder_is_an_empty_library(tmp_path: Path) -> None:
    assert SnippetStore(tmp_path / 'none').load() == ()


def _good_file(store: SnippetStore) -> dict[str, Any]:
    snippet = _snippet()
    store.write(snippet)
    return json.loads((store.folder / f'{snippet.id}.json').read_text('utf-8'))


BAD_FILES: dict[str, object] = {
    'not json': b'{"format": 1, "name": ',
    'not utf-8': b'\xff\xfe\x00',
    'a list': [],
    'another format': {'format': 2},
    'an extra field': {'extra': 1},
    'an empty name': {'name': ''},
    'a two-line name': {'name': 'a\nb'},
    'a long name': {'name': 'x' * 41},
    'a colour out of range': {'key': {'color': [0, 0, 256]}},
    'a colour as text': {'key': {'color': '#ffffff'}},
    'a two-line key name': {'key': {'name': 'a\nb'}},
    'a string flag': {'key': {'allow_abort': 'yes'}},
    'a deep nest': b'[' * 100000,
}


def _bad_content(good: dict[str, Any], change: object) -> bytes:
    if isinstance(change, bytes):
        return change
    if not isinstance(change, dict):
        return json.dumps(change).encode()
    merged = dict(good)
    for field, value in change.items():
        merged[field] = {**good['key'], **value} if field == 'key' and isinstance(value, dict) else value
    return json.dumps(merged).encode()


def test_corrupt_and_foreign_files_are_skipped_with_a_warning(
    tmp_path: Path, warnings: pytest.LogCaptureFixture
) -> None:
    store = SnippetStore(tmp_path)
    good = _good_file(store)
    kept = store.load()
    for change in BAD_FILES.values():
        (tmp_path / f'{new_snippet_id()}.json').write_bytes(_bad_content(good, change))
    (tmp_path / 'notes.txt').write_text('mine')
    (tmp_path / 'Copy.json').write_text(json.dumps(good))  # a snippet, but not under an id name
    (tmp_path / '.0123.tmp').write_text('half')  # a write that never finished
    (tmp_path / f'{new_snippet_id()}.json').write_bytes(b' ' * (MAX_FILE_BYTES + 1))
    (tmp_path / 'folder').mkdir()
    warnings.clear()
    assert store.load() == kept
    skipped = [r for r in warnings.records if r.levelname == 'WARNING' and 'skipped' in r.getMessage()]
    assert len(skipped) == len(BAD_FILES) + 4


def test_a_folder_that_cannot_be_listed_is_an_empty_library(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, warnings: pytest.LogCaptureFixture
) -> None:
    store = SnippetStore(tmp_path)
    store.write(_snippet())

    def refuse(self: Path) -> Iterator[Path]:
        raise PermissionError(13, 'denied', str(self))

    monkeypatch.setattr(Path, 'iterdir', refuse)
    assert store.load() == ()
    assert any(r.levelname == 'WARNING' for r in warnings.records)


def test_a_failed_write_keeps_the_old_file_and_leaves_no_temp_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = SnippetStore(tmp_path)
    old = _snippet('Old')
    store.write(old)
    before = (tmp_path / f'{old.id}.json').read_bytes()

    def fail(source: str, target: object) -> None:
        raise OSError(28, 'No space left on device')

    monkeypatch.setattr(snippet_store.os, 'replace', fail)
    with pytest.raises(SnippetError, match='could not save the snippet'):
        store.write(Snippet(id=old.id, name='New', clip=CLIP))
    assert [path.name for path in tmp_path.iterdir()] == [f'{old.id}.json']
    assert (tmp_path / f'{old.id}.json').read_bytes() == before


def test_a_write_replaces_the_file(tmp_path: Path) -> None:
    store = SnippetStore(tmp_path)
    old = _snippet('Old')
    store.write(old)
    renamed = Snippet(id=old.id, name='New', clip=CLIP)
    store.write(renamed)
    assert store.load() == (renamed,)


def test_delete_removes_the_file_and_refuses_a_path_for_an_id(tmp_path: Path) -> None:
    store = SnippetStore(tmp_path)
    snippet = _snippet()
    store.write(snippet)
    store.delete(snippet.id)
    store.delete(snippet.id)  # gone already
    assert store.load() == ()
    with pytest.raises(SnippetError):
        store.delete('../outside')


# --- the name rules -----------------------------------------------------------------------------


@pytest.mark.parametrize('text', ['', '   ', 'x' * 41, 'two\nlines', 'tab\there', 'zero\u200bwidth'])
def test_a_bad_name_is_refused(text: str) -> None:
    with pytest.raises(SnippetError):
        snippet_name(text)


def test_a_name_loses_its_outer_spaces() -> None:
    assert snippet_name('  Copy text  ') == 'Copy text'
    assert snippet_name(' ' + 'x' * 40 + ' ') == 'x' * 40


def test_a_taken_name_is_refused_case_ignored_but_a_rename_may_keep_its_own() -> None:
    library = (_snippet('Copy text'), _snippet('Paste'))
    with pytest.raises(SnippetError, match='exists'):
        check_new_name('COPY TEXT', library)
    check_new_name('copy TEXT', library, renamed=library[0].id)
    check_new_name('Other', library)


def test_the_library_is_listed_by_name_case_ignored() -> None:
    names = [snippet.name for snippet in sorted_snippets([_snippet('b'), _snippet('C'), _snippet('a')])]
    assert names == ['a', 'b', 'C']


# --- what interrogate found: a save the load would not take back, names the commands refuse -------


@pytest.mark.parametrize('name', ['L' * 70, 'Co\tpy'])
def test_a_key_name_a_profile_can_hold_is_kept(tmp_path: Path, name: str) -> None:
    """``config.txt`` takes a key name of any length, a tab too; the snippet file must as well."""
    store = SnippetStore(tmp_path)
    snippet = _snippet(clip=replace(CLIP, name=name, press_script='x' * 300_000))
    store.write(snippet)
    assert store.load() == (snippet,)


def test_a_snippet_the_load_would_skip_is_refused_and_not_written(tmp_path: Path) -> None:
    store = SnippetStore(tmp_path)
    too_large = _snippet(clip=replace(CLIP, press_script='\u4e00' * 186_300, release_script='\u4e00' * 186_300))
    with pytest.raises(SnippetError, match='too large'):
        store.write(too_large)
    two_lines = _snippet(clip=replace(CLIP, name='a\nb'))
    with pytest.raises(SnippetError, match='cannot be kept'):
        store.write(two_lines)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize('name', ['   ', ' spaced ', 'line\u2028sep', 'zero\u200bwidth', 'Cafe\u0301'])
def test_a_file_whose_name_the_commands_refuse_is_skipped(
    tmp_path: Path, name: str, warnings: pytest.LogCaptureFixture
) -> None:
    store = SnippetStore(tmp_path)
    good = _good_file(store)
    (tmp_path / f'{new_snippet_id()}.json').write_text(json.dumps({**good, 'name': name}))
    assert [snippet.name for snippet in store.load()] == [good['name']]
    assert any('skipped' in r.getMessage() for r in warnings.records if r.levelname == 'WARNING')


@pytest.mark.parametrize('text', ['bad\ud800', 'x\U000e0001'])
def test_a_surrogate_or_a_tag_character_is_refused(text: str) -> None:
    with pytest.raises(SnippetError):
        snippet_name(text)


def test_names_that_look_the_same_are_one_name() -> None:
    library = (_snippet('Caf\u00e9'),)
    with pytest.raises(SnippetError, match='exists'):
        check_new_name(snippet_name('Cafe\u0301'), library)
    with pytest.raises(SnippetError, match='exists'):
        check_new_name(snippet_name('CAFE\u0301'), library)
