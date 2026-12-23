"""dpc-vnk: Save never says "Done!" when a folder is where a file of the model goes, or a file where a profile folder goes.

The real core over a copied folder or a pad copy. Something outside the app replaced the file or folder after the load.
"""

import shutil
from collections.abc import Callable
from pathlib import Path

import pytest

from core_process import test_disk_guard, test_flush_close_transfer, test_pad_copies
from core_process.core_support import Peer
from core_process.test_disk_guard import SAVE, TITLE, _during
from core_process.test_flush_close_transfer import Rig
from dpconfig.entrypoints.core_process.pad_copies import DIFF_TITLE
from dpconfig.service_layer.save_changes import PREVIEW_TITLE


opened = test_disk_guard.opened
rig = test_flush_close_transfer.rig

KEY = 'profile_Coding/key1.txt'  # the key ``edit_first_key`` changes in the app
EDIT = b'STRING edited'


def _entries(folder: Path) -> dict[str, bytes | None]:
    """Every folder (None) and file under ``folder``."""
    return {p.relative_to(folder).as_posix(): None if p.is_dir() else p.read_bytes() for p in folder.rglob('*')}


def _replace_with_folder(path: Path) -> None:
    path.unlink()
    path.mkdir()
    (path / 'mine.md').write_bytes(b'mine')


def _edit_both_scripts(rig: Rig) -> None:
    rig.edit_first_key()
    rig.ok({'name': 'select_tab', 'tab': 'release'})
    rig.ok({'name': 'store_script', 'profile': 0, 'slot': 0, 'tab': 'release', 'text': 'STRING released'})
    rig.ok({'name': 'select_tab', 'tab': 'press'})


def _errors(rig: Rig) -> list[str]:
    return [str(text) for kind, _title, text in rig.asked if kind == 'showerror']


@pytest.mark.parametrize(
    'name',
    [
        KEY,
        'profile_Coding/key1-release.txt',
        'profile_Coding/key1.dsb',
        'profile_Coding/key1-release.dsb',
        'profile_Coding/config.txt',
        'profile_info.txt',
        'user_header.txt',
    ],
)
def test_a_folder_in_the_place_of_a_file_stops_save(opened: tuple[Rig, Path], name: str) -> None:
    rig, folder = opened
    _edit_both_scripts(rig)
    rig.ok(SAVE)
    rig.edit_first_key('STRING again')
    _replace_with_folder(folder / name)
    before = _entries(folder)
    rig.asked.clear()
    rig.statuses.clear()

    rig.ok(SAVE)
    (text,) = _errors(rig)
    assert f'{name} is a folder' in text
    assert 'Done!' not in rig.statuses
    assert rig.state()['unsaved'] is True
    assert _entries(folder) == before

    shutil.rmtree(folder / name)
    rig.ok(SAVE)
    assert rig.statuses[-1] == 'Done!'
    assert (folder / name).is_file()
    assert (folder / KEY).read_bytes().strip() == b'STRING again'


def test_a_file_in_the_place_of_a_profile_folder_stops_save(opened: tuple[Rig, Path]) -> None:
    rig, folder = opened
    rig.edit_first_key()
    shutil.rmtree(folder / 'profile_Coding')
    (folder / 'profile_Coding').write_bytes(b'mine')
    before = _entries(folder)
    rig.ok(SAVE)
    (text,) = _errors(rig)
    assert 'profile_Coding is a file' in text
    assert 'Done!' not in rig.statuses
    assert rig.state()['unsaved'] is True
    assert _entries(folder) == before


def test_every_taken_name_is_listed(opened: tuple[Rig, Path]) -> None:
    rig, folder = opened
    rig.edit_first_key()
    names = (KEY, 'profile_Media/config.txt', 'user_header.txt')
    for name in names:
        _replace_with_folder(folder / name)
    rig.ok(SAVE)
    (text,) = _errors(rig)
    assert [line for line in text.splitlines() if line.startswith('- ')] == [f'- {name} is a folder' for name in names]


@pytest.mark.parametrize('name', ['profile_Coding/KEY1.TXT', 'PROFILE_INFO.TXT'])
def test_a_folder_that_differs_only_in_case_is_never_written_into_or_deleted(
    opened: tuple[Rig, Path], name: str
) -> None:
    rig, folder = opened
    if not (folder / name).exists():
        pytest.skip('the disk keeps the two names apart')
    rig.edit_first_key()
    (folder / name).unlink()
    (folder / name).mkdir()
    before = _entries(folder)
    rig.ok(SAVE)
    assert len(_errors(rig)) == 1
    assert 'Done!' not in rig.statuses
    assert _entries(folder) == before


def test_a_file_that_becomes_a_folder_while_a_question_is_open_stops_save(rig: Rig) -> None:
    rig.open()
    folder = rig.side.target
    rig.edit_first_key()
    _during(rig, PREVIEW_TITLE, lambda: _replace_with_folder(folder / KEY))
    rig.ok(SAVE)
    assert TITLE in [title for _kind, title, _text in rig.asked]  # answered Overwrite
    (text,) = _errors(rig)
    assert 'key1.txt' in text
    assert 'is a folder' in text
    assert 'Done!' not in rig.statuses
    assert rig.state()['unsaved'] is True
    assert [p.name for p in (folder / KEY).iterdir()] == ['mine.md']


def test_a_key_that_was_a_folder_at_the_load_does_not_stop_save(opened: tuple[Rig, Path]) -> None:
    """The app left that key out and said so (B57), so Save has no file for its name."""
    rig, folder = opened
    _replace_with_folder(folder / 'profile_Coding/key2.txt')
    test_disk_guard._reopen(rig, folder)
    rig.edit_first_key()
    rig.ok(SAVE)
    assert _errors(rig) == []
    assert rig.statuses[-1] == 'Done!'
    assert (folder / KEY).read_bytes().strip() == EDIT
    assert (folder / 'profile_Coding/key2.txt/mine.md').is_file()


def test_connect_does_not_report_a_copy_as_filled_when_a_key_has_no_place(
    tmp_path: Path, make_peer: Callable[..., Peer]
) -> None:
    """Connect writes the pad into its copy with the same sync."""
    rig = test_pad_copies._rig(tmp_path, make_peer)
    rig.ok({'name': 'connect'})
    copy = test_pad_copies._copy(rig)
    (rig.side.target / 'profile_Coding/key2.txt').write_bytes(b'STRING on the pad\n')
    _replace_with_folder(copy / KEY)
    before = _entries(copy)
    rig.ok({'name': 'connect'}, {DIFF_TITLE: 0})
    assert any(f'{KEY} is a folder' in text for text in _errors(rig)), rig.asked
    assert _entries(copy) == before
