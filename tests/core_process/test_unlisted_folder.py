"""dpc-lrz, dpc-xv9: Save and Deploy never write a profile into a folder on disk that was not loaded.

The real core over a copied folder or a pad copy, with the pad's drive as a folder.
"""

import shutil
from collections.abc import Callable
from pathlib import Path

import pytest

from core_process import test_disk_guard
from core_process.core_support import Peer
from core_process.test_disk_guard import SAVE, _reopen
from core_process.test_flush_close_transfer import Rig
from core_process.test_operations import _snapshot
from core_process.test_pad_copies import _copy, _rig
from dpconfig.service_layer.close_flow import UNSAVED_TITLE


opened = test_disk_guard.opened

UNLISTED_TITLE = 'Profile folder in the way'
LISTING = 'profile_info.txt'
WITHOUT_CODING = '1 Media\n2 Gaming\n'


def _errors(rig: Rig) -> list[str]:
    return [str(text) for kind, _title, text in rig.asked if kind == 'showerror']


def _unlist(rig: Rig, folder: Path, listing: str = WITHOUT_CODING) -> None:
    (folder / LISTING).write_text(listing, encoding='utf-8')
    _reopen(rig, folder)


def _new(rig: Rig, name: str) -> None:
    rig.ok({'name': 'new_profile', 'new_name': name})


@pytest.mark.parametrize(('listing', 'name'), [(WITHOUT_CODING, 'Coding'), ('', 'cODING'), ('\n  \n\n', 'Coding?.')])
def test_save_refuses_a_new_profile_named_like_a_folder_that_was_not_loaded(
    opened: tuple[Rig, Path], listing: str, name: str
) -> None:
    rig, folder = opened
    _unlist(rig, folder, listing)
    _new(rig, name)
    before = _snapshot(folder)
    rig.statuses.clear()

    rig.ok(SAVE)
    (text,) = _errors(rig)
    assert str(folder / 'profile_Coding') in text
    assert 'Rename' in text
    assert 'Done!' not in rig.statuses
    assert _snapshot(folder) == before
    assert rig.state()['unsaved'] is True


def test_after_the_refusal_another_name_saves(opened: tuple[Rig, Path]) -> None:
    rig, folder = opened
    _unlist(rig, folder)
    kept = _snapshot(folder / 'profile_Coding')
    _new(rig, 'Coding')
    rig.ok(SAVE)
    rig.asked.clear()
    rig.ok({'name': 'rename_profile', 'new_name': 'Coding 2'})
    rig.ok(SAVE)
    assert _errors(rig) == []
    assert rig.state()['unsaved'] is False
    assert (folder / 'profile_Coding 2' / 'config.txt').is_file()
    assert _snapshot(folder / 'profile_Coding') == kept


def test_the_app_can_close_after_the_refusal(opened: tuple[Rig, Path]) -> None:
    rig, folder = opened
    _unlist(rig, folder)
    _new(rig, 'Coding')
    rig.ok(SAVE)
    rig.asked.clear()
    rig.ok({'name': 'close_request'}, {UNSAVED_TITLE: True})
    assert [title for _kind, title, _text in rig.asked] == [UNSAVED_TITLE]


def test_save_refuses_a_renamed_profile(opened: tuple[Rig, Path]) -> None:
    rig, folder = opened
    _unlist(rig, folder)
    before = _snapshot(folder)
    rig.ok({'name': 'rename_profile', 'new_name': 'Coding'})
    rig.ok(SAVE)
    assert len(_errors(rig)) == 1
    assert _snapshot(folder) == before


def test_save_does_not_mix_a_profile_into_a_folder_with_only_key_files(opened: tuple[Rig, Path]) -> None:
    rig, folder = opened
    (folder / 'profile_Coding' / 'config.txt').unlink()
    _unlist(rig, folder)
    _new(rig, 'Coding')
    before = _snapshot(folder)
    rig.ok(SAVE)
    assert len(_errors(rig)) == 1
    assert _snapshot(folder) == before


def test_save_refuses_a_folder_whose_name_changed_case_since_the_load(opened: tuple[Rig, Path]) -> None:
    rig, folder = opened
    _unlist(rig, folder)
    (folder / 'profile_Coding').rename(folder / 'aside')
    (folder / 'aside').rename(folder / 'profile_coding')
    _new(rig, 'Coding')
    before = _snapshot(folder)
    rig.ok(SAVE)
    (text,) = _errors(rig)
    assert str(folder / 'profile_coding') in text
    assert _snapshot(folder) == before


def test_a_folder_moved_away_is_no_longer_in_the_way_and_later_saves_go_on(
    opened: tuple[Rig, Path], tmp_path: Path
) -> None:
    rig, folder = opened
    _unlist(rig, folder)
    _new(rig, 'Coding')
    rig.ok(SAVE)
    shutil.move(folder / 'profile_Coding', tmp_path / 'moved')
    rig.asked.clear()
    rig.ok(SAVE)
    rig.ok({'name': 'set_dim_unused', 'value': False})
    rig.ok(SAVE)
    assert _errors(rig) == []
    assert 'DIM_UNUSED_KEYS 0' in (folder / 'profile_Coding' / 'config.txt').read_text(encoding='utf-8')


def test_deploy_asks_before_it_writes_into_a_folder_the_pad_did_not_load(
    tmp_path: Path, make_peer: Callable[..., Peer]
) -> None:
    """dpc-xv9: the card has folders but no list, and the computer has no copy."""
    rig = _rig(tmp_path, make_peer)
    pad = rig.side.target
    (pad / LISTING).unlink()
    before = _snapshot(pad)
    rig.ok({'name': 'connect'})
    assert rig.state()['profile_names'] == []
    _new(rig, 'Coding')
    rig.asked.clear()

    rig.ok({'name': 'deploy'}, {UNLISTED_TITLE: False})
    (text,) = [str(text) for _kind, title, text in rig.asked if title == UNLISTED_TITLE]
    assert '- profile_Coding' in text
    assert _snapshot(pad) == before


def test_a_deploy_that_stopped_is_completed_after_an_edit(tmp_path: Path, make_peer: Callable[..., Peer]) -> None:
    rig = _rig(tmp_path, make_peer)
    pad = rig.side.target
    rig.ok({'name': 'connect'})
    rig.ok({'name': 'duplicate_profile', 'new_name': 'Mine'})
    rig.ok(SAVE)
    shutil.copytree(_copy(rig) / 'profile_Mine', pad / 'profile_Mine')  # written, but not listed yet
    mine = rig.state()['profile_names'].index('Mine')
    rig.ok({'name': 'select_key', 'slot': 0})
    rig.ok({'name': 'store_script', 'profile': mine, 'slot': 0, 'tab': 'press', 'text': 'STRING later'})
    before = _snapshot(pad)

    rig.ok({'name': 'deploy'}, {UNLISTED_TITLE: False})
    assert _snapshot(pad) == before
    rig.asked.clear()
    rig.ok({'name': 'deploy'})
    assert UNLISTED_TITLE in [title for _kind, title, _text in rig.asked]
    assert (pad / 'profile_Mine' / 'key1.txt').read_bytes() == b'STRING later\n'
    assert 'Mine' in (pad / LISTING).read_text(encoding='utf-8')


def test_an_unchanged_stopped_deploy_is_completed_without_the_question(
    tmp_path: Path, make_peer: Callable[..., Peer]
) -> None:
    rig = _rig(tmp_path, make_peer)
    pad = rig.side.target
    rig.ok({'name': 'connect'})
    rig.ok({'name': 'duplicate_profile', 'new_name': 'Mine'})
    rig.ok(SAVE)
    shutil.copytree(_copy(rig) / 'profile_Mine', pad / 'profile_Mine')
    (pad / 'profile_Mine' / 'config.txt').write_bytes(b'')  # the write that stopped
    rig.asked.clear()
    rig.ok({'name': 'deploy'})
    assert UNLISTED_TITLE not in [title for _kind, title, _text in rig.asked]
    assert _snapshot(pad / 'profile_Mine') == _snapshot(_copy(rig) / 'profile_Mine')


def test_a_list_saved_with_a_byte_order_mark_loads_its_first_profile(opened: tuple[Rig, Path]) -> None:
    rig, folder = opened
    _unlist(rig, folder, '\ufeff1 Coding\n2 Media\n')
    assert rig.state()['profile_names'] == ['Coding', 'Media']


def test_a_list_saved_as_utf16_says_so_and_opens_nothing(opened: tuple[Rig, Path]) -> None:
    """dpc-ego"""
    rig, folder = opened
    names = rig.state()['profile_names']
    (folder / LISTING).write_bytes('\ufeff1 Coding\r\n'.encode('utf-16-le'))
    before = _snapshot(folder)
    copy = rig.state()['pad_copy']
    rig.ok(
        {'name': 'open_pad_copy', 'folder': copy['folder']} if copy else {'name': 'open_folder', 'path': str(folder)}
    )
    (text,) = _errors(rig)
    assert str(folder / LISTING) in text
    assert 'Save it as UTF-8' in text
    assert rig.state()['profile_names'] == names
    assert _snapshot(folder) == before
