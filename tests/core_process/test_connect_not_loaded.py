"""dpc-sxx: Connect names what the pad copy holds and the app did not load, before the pad's profiles replace it."""

from collections.abc import Callable
from pathlib import Path

import pytest

from core_process.core_support import Peer
from core_process.test_disk_guard import _reopen
from core_process.test_flush_close_transfer import Rig
from core_process.test_operations import KEY, _snapshot
from core_process.test_pad_copies import KEEP_COPY, _copy, _damage_listing, _rig
from dpconfig.entrypoints.core_process.pad_copies import DIFF_TITLE, PICK_COPY_TITLE
from dpconfig.service_layer.pad_copy_flow import COPY_ERROR_TITLE


USE_PAD = 0
CANCEL = -1
LISTING = 'profile_info.txt'


def _connected(tmp_path: Path, make_peer: Callable[..., Peer]) -> Rig:
    """A pad with its copy open; the pad's first key then changed elsewhere."""
    rig = _rig(tmp_path, make_peer)
    rig.ok({'name': 'connect'})
    (rig.side.target / 'profile_Coding' / 'key1.txt').write_bytes(KEY)
    return rig


def _unlist_two(copy: Path) -> None:
    """The copy's list loses Coding, which the pad has too, and never had Old, which only the copy has."""
    (copy / 'profile_Old').mkdir()
    (copy / 'profile_Old' / 'config.txt').write_text('z1 Mine\n', encoding='utf-8')
    (copy / 'profile_Old' / 'key1.txt').write_text('STRING only here\n', encoding='utf-8')
    (copy / 'profile_Coding' / 'key1.txt').write_text('STRING my edit\n', encoding='utf-8')
    (copy / LISTING).write_text('1 Media\n2 Gaming\n', encoding='utf-8')


def _question(rig: Rig) -> str:
    (text,) = [str(text) for _kind, title, text in rig.asked if title == DIFF_TITLE]
    return text


@pytest.mark.parametrize('is_reopened', [True, False])
def test_use_the_pads_profiles_names_the_folders_first_and_backs_them_up(
    tmp_path: Path, make_peer: Callable[..., Peer], *, is_reopened: bool
) -> None:
    rig = _connected(tmp_path, make_peer)
    _unlist_two(_copy(rig))
    if is_reopened:
        _reopen(rig, _copy(rig))
    before = {name: data for name, data in _snapshot(_copy(rig)).items() if name != 'pad.json'}

    rig.ok({'name': 'connect'}, {DIFF_TITLE: USE_PAD})
    (backup,) = [
        path for path in (rig.side.root / 'backups').glob('*_device_before_save') if (path / 'profile_Old').is_dir()
    ]
    assert _snapshot(backup) == before
    assert not (_copy(rig) / 'profile_Old').exists()
    assert (_copy(rig) / 'profile_Coding' / 'key1.txt').read_bytes() == KEY
    text = _question(rig)
    assert '- profile_Old' in text
    assert '- profile_Coding' in text
    assert 'backups' in text


@pytest.mark.parametrize('answer', [KEEP_COPY, CANCEL])
def test_keep_my_copy_and_cancel_keep_the_folders(tmp_path: Path, make_peer: Callable[..., Peer], answer: int) -> None:
    rig = _connected(tmp_path, make_peer)
    _unlist_two(_copy(rig))
    _reopen(rig, _copy(rig))
    before = _snapshot(_copy(rig))
    rig.ok({'name': 'connect'}, {DIFF_TITLE: answer})
    assert '- profile_Old' in _question(rig)
    assert _snapshot(_copy(rig)) == before


def test_an_unlinked_copy_the_user_picks_names_its_folders_too(tmp_path: Path, make_peer: Callable[..., Peer]) -> None:
    rig = _rig(tmp_path, make_peer)
    rig.ok({'name': 'new_pad_copy', 'model': 'pro', 'pad_name': 'Desk'})
    desk = _copy(rig, 'new-1')
    (desk / 'profile_Old').mkdir()
    (desk / LISTING).write_text('', encoding='utf-8')
    rig.ok({'name': 'connect'}, {PICK_COPY_TITLE: 0, DIFF_TITLE: CANCEL})
    assert '- profile_Old' in _question(rig)
    assert (desk / 'profile_Old').is_dir()


def test_a_key_file_that_was_not_loaded_is_named_and_a_whole_copy_adds_nothing(
    tmp_path: Path, make_peer: Callable[..., Peer]
) -> None:
    rig = _connected(tmp_path, make_peer)
    rig.ok({'name': 'connect'}, {DIFF_TITLE: CANCEL})
    assert 'not loaded' not in _question(rig)
    (_copy(rig) / 'profile_Media' / 'key19.txt').write_text('STRING orphan\n', encoding='utf-8')
    rig.asked.clear()
    rig.ok({'name': 'connect'}, {DIFF_TITLE: CANCEL})
    assert '- profile_Media/key19.txt' in _question(rig)


def test_an_open_copy_that_no_longer_loads_stops_before_the_question_and_save_repairs_it(
    tmp_path: Path, make_peer: Callable[..., Peer]
) -> None:
    rig = _connected(tmp_path, make_peer)
    rig.edit_first_key('STRING unsaved')
    _damage_listing(_copy(rig))
    before = _snapshot(_copy(rig))
    rig.ok({'name': 'connect'}, {DIFF_TITLE: USE_PAD})
    assert [title for _kind, title, _text in rig.asked] == [COPY_ERROR_TITLE]
    assert 'try Save first' in str(rig.asked[0][2])
    assert _snapshot(_copy(rig)) == before

    rig.ok({'name': 'save'})
    assert (_copy(rig) / 'profile_Coding' / 'key1.txt').read_bytes() == b'STRING unsaved\n'
    rig.asked.clear()
    rig.ok({'name': 'connect'}, {DIFF_TITLE: CANCEL})
    assert 'not loaded' not in _question(rig)
