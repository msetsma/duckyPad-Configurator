"""Import is a step of its own for Undo and Redo (dpc-1gy): no older step takes the imported profile away."""

import zipfile
from pathlib import Path

import pytest

from core_process.test_flush_close_transfer import Rig, rig


__all__ = ['rig']

FILE_TITLE = 'Select a file'
LOADED = ['Coding', 'Media', 'Gaming']
NO_STEPS = {'undo': None, 'redo': None}


def _zip(folder: Path, name: str) -> str:
    path = folder / f'{name}.zip'
    with zipfile.ZipFile(path, 'w') as made:
        made.writestr(f'profile_{name}/key1.txt', f'STRING {name}\n')
        made.writestr(f'profile_{name}/config.txt', 'z1 Hello\n')
    return str(path)


def _import(rig: Rig, zip_path: str) -> None:
    rig.ok({'name': 'import_profile'}, {FILE_TITLE: zip_path})


def _history(undo: str | None, redo: str | None) -> dict[str, str | None]:
    return {'undo': undo, 'redo': redo}


def _script(rig: Rig) -> str:
    rig.ok({'name': 'select_profile', 'index': 0})
    rig.ok({'name': 'select_key', 'slot': 0})
    return rig.state()['key_editor']['script']


def test_undo_takes_back_the_import_before_the_older_edit(rig: Rig, tmp_path: Path) -> None:
    rig.open()
    before = _script(rig)
    rig.edit_first_key()
    _import(rig, _zip(tmp_path, 'Extra'))
    state = rig.state()
    assert (state['profile_names'], state['history']) == ([*LOADED, 'Extra'], _history('import profile', None))

    rig.ok({'name': 'undo'})
    state = rig.state()
    assert (state['profile_names'], state['history']) == (LOADED, _history('edit script', 'import profile'))
    assert _script(rig) == 'STRING edited'

    rig.ok({'name': 'undo'})
    assert (_script(rig), rig.state()['unsaved']) == (before, False)

    rig.ok({'name': 'redo'})
    rig.ok({'name': 'redo'})
    state = rig.state()
    assert (state['profile_names'], state['history']) == ([*LOADED, 'Extra'], _history('import profile', None))
    assert _script(rig) == 'STRING edited'


def test_each_import_is_a_step_and_marks_the_model_unsaved(rig: Rig, tmp_path: Path) -> None:
    rig.open()
    for name in ('One', 'Two'):
        _import(rig, _zip(tmp_path, name))
    assert (rig.state()['profile_names'], rig.state()['unsaved']) == ([*LOADED, 'One', 'Two'], True)
    rig.ok({'name': 'undo'})
    assert (rig.state()['profile_names'], rig.state()['unsaved']) == ([*LOADED, 'One'], True)
    rig.ok({'name': 'undo'})
    state = rig.state()
    assert (state['profile_names'], state['unsaved']) == (LOADED, False)
    assert state['history'] == _history(None, 'import profile')


def test_an_import_after_an_undo_drops_the_redo_that_would_remove_it(rig: Rig, tmp_path: Path) -> None:
    rig.open()
    rig.edit_first_key()
    rig.ok({'name': 'undo'})
    _import(rig, _zip(tmp_path, 'Extra'))
    assert rig.state()['history'] == _history('import profile', None)
    assert rig.run({'name': 'redo'})['error']['code'] == 'invalid'
    assert rig.state()['profile_names'] == [*LOADED, 'Extra']


def test_typing_in_the_same_key_after_an_import_is_a_step_of_its_own(rig: Rig, tmp_path: Path) -> None:
    rig.open()
    rig.edit_first_key('STRING one')
    _import(rig, _zip(tmp_path, 'Extra'))
    rig.edit_first_key('STRING two')
    rig.ok({'name': 'undo'})
    state = rig.state()
    assert (state['profile_names'], state['history']['undo']) == ([*LOADED, 'Extra'], 'import profile')
    assert _script(rig) == 'STRING one'


def test_text_flushed_by_the_import_is_the_step_before_it(rig: Rig, tmp_path: Path) -> None:
    rig.open()
    rig.ok({'name': 'select_key', 'slot': 0})
    rig.peer.pending = [{'name': 'store_script', 'profile': 0, 'slot': 0, 'tab': 'press', 'text': 'STRING typed'}]
    _import(rig, _zip(tmp_path, 'Extra'))
    rig.peer.pending = []
    rig.ok({'name': 'undo'})
    assert (rig.state()['profile_names'], rig.state()['history']['undo']) == (LOADED, 'edit script')
    assert _script(rig) == 'STRING typed'


@pytest.mark.parametrize('how', ['cancelled', 'not_a_zip', 'name_taken'])
def test_an_import_that_adds_nothing_keeps_the_steps(rig: Rig, tmp_path: Path, how: str) -> None:
    bad = tmp_path / 'bad.zip'
    bad.write_bytes(b'not a zip')
    answer = {'cancelled': '', 'not_a_zip': str(bad), 'name_taken': _zip(tmp_path, 'Media')}[how]
    rig.open()
    _import(rig, answer)
    assert (rig.state()['history'], rig.state()['unsaved']) == (NO_STEPS, False)
    rig.edit_first_key()
    rig.ok({'name': 'rename_profile', 'new_name': 'Renamed'})
    rig.ok({'name': 'undo'})
    _import(rig, answer)
    state = rig.state()
    assert (state['profile_names'], state['history']) == (LOADED, _history('edit script', 'rename profile'))
