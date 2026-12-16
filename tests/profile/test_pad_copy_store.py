"""F8 S1: the pad copy library on disk (``pad_copy_store``), in a temp folder."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from dpconfig.adapters.pad_copy_store import (
    LAST_OPEN_FILE,
    PAD_FILE,
    LastDeploy,
    PadCopy,
    PadCopyStore,
    deployed,
    interrupted,
)
from dpconfig.domain.domain_errors import PadCopyError
from dpconfig.domain.model_digest import ModelDigest, ProfileDigest


AT = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
HEX = 'ab' * 32


def _digest() -> ModelDigest:
    return ModelDigest(whole=HEX, profiles=(ProfileDigest('Work', HEX),), user_header=HEX)


def test_an_empty_or_missing_root_has_no_copies(tmp_path: Path) -> None:
    store = PadCopyStore(tmp_path / 'nowhere')
    assert store.list() == ()
    assert store.read_last_open() is None


def test_create_numbers_new_copies_and_names_them_by_model(tmp_path: Path) -> None:
    store = PadCopyStore(tmp_path)
    first = store.create('pro')
    second = store.create('2020', 'Desk')
    assert [first.folder.name, second.folder.name] == ['new-1', 'new-2']
    assert first.record is not None
    assert first.record.name == 'duckyPad Pro'
    assert first.record.serial is None
    assert json.loads((first.folder / PAD_FILE).read_text(encoding='utf-8'))['schema'] == 1
    assert store.list() == (first, second)
    assert store.unlinked('2020') == (second,)


def test_create_for_a_known_pad_and_find_it(tmp_path: Path) -> None:
    store = PadCopyStore(tmp_path)
    copy = store.create('pro', serial='1A2B3C4D')
    assert copy.folder.name == 'pro-1A2B3C4D'
    assert store.find('pro', '1a2b3c4d') == copy
    assert store.find('2020', '1A2B3C4D') is None
    with pytest.raises(PadCopyError):
        store.create('pro', serial='1A2B3C4D')


def test_link_renames_the_folder_and_records_the_serial(tmp_path: Path) -> None:
    store = PadCopyStore(tmp_path)
    linked = store.link(store.create('pro', 'Mine'), '00c0ffee')
    assert linked.folder.name == 'pro-00C0FFEE'
    assert linked.record is not None
    assert linked.record.serial == '00C0FFEE'
    assert linked.record.name == 'Mine'
    assert store.find('pro', '00C0FFEE') == linked
    assert store.unlinked('pro') == ()
    with pytest.raises(PadCopyError):
        store.link(linked, '11111111')


def test_link_after_a_crash_between_rename_and_record_only_writes_the_record(tmp_path: Path) -> None:
    store = PadCopyStore(tmp_path)
    copy = store.create('pro')
    copy.folder.rename(store.pads / 'pro-00C0FFEE')
    found = store.find('pro', '00C0FFEE')
    assert found is not None
    assert found.record is not None
    assert found.record.serial is None
    relinked = store.link(found, '00C0FFEE')
    assert relinked.record is not None
    assert relinked.record.serial == '00C0FFEE'


def test_rename_changes_only_the_name(tmp_path: Path) -> None:
    store = PadCopyStore(tmp_path)
    renamed = store.rename(store.create('2020'), 'Office')
    assert renamed.folder.name == 'new-1'
    assert renamed.record is not None
    assert renamed.record.name == 'Office'
    with pytest.raises(PadCopyError):
        store.rename(renamed, ' ')


def test_an_unreadable_record_lists_as_none_and_is_never_rewritten(tmp_path: Path) -> None:
    store = PadCopyStore(tmp_path)
    copy = store.create('pro')
    (copy.folder / PAD_FILE).write_text('{not json', encoding='utf-8')
    (listed,) = store.list()
    assert listed.record is None
    with pytest.raises(PadCopyError):
        store.rename(listed, 'Other')
    assert copy.record is not None
    with pytest.raises(PadCopyError):
        store.write_record(listed, copy.record)
    assert (copy.folder / PAD_FILE).read_text(encoding='utf-8') == '{not json'


def test_last_deploy_round_trips(tmp_path: Path) -> None:
    store = PadCopyStore(tmp_path)
    copy = store.create('pro', serial='1A2B3C4D')
    assert copy.record is not None
    record = copy.record.model_copy(update={'last_deploy': deployed(_digest(), AT, 'backup_1')})
    store.write_record(copy, record)
    found = store.find('pro', '1A2B3C4D')
    assert found is not None
    assert found.record == record
    assert interrupted(AT).whole is None


def test_last_deploy_refuses_digests_that_do_not_match_its_state() -> None:
    with pytest.raises(ValueError, match='digest'):
        LastDeploy(state='deployed', at=AT, backup=None, whole=None, profiles=(), user_header=None)
    with pytest.raises(ValueError, match='digest'):
        LastDeploy(state='interrupted', at=AT, backup=None, whole=HEX, profiles=(), user_header=HEX)


def test_last_open_round_trips_and_forgets_a_gone_copy(tmp_path: Path) -> None:
    store = PadCopyStore(tmp_path)
    copy = store.create('pro')
    store.write_last_open(copy)
    assert store.read_last_open() == copy
    (copy.folder / PAD_FILE).unlink()
    copy.folder.rmdir()
    assert store.read_last_open() is None
    (tmp_path / LAST_OPEN_FILE).write_text('{"schema": 1, "folder": "../x"}', encoding='utf-8')
    assert store.read_last_open() is None


def test_write_last_open_refuses_a_folder_outside_the_library(tmp_path: Path) -> None:
    store = PadCopyStore(tmp_path / 'lib')
    outside = PadCopy(tmp_path / 'elsewhere', None)
    with pytest.raises(PadCopyError):
        store.write_last_open(outside)
