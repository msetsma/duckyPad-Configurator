"""dpc-267: Save asks before it replaces or deletes a profile file that changed on disk outside the app.

The real core over a copied folder or a pad copy, with real Git for the Save that Commit runs. The question comes
after Save's other questions, so an edit made while one of those is open is caught too (dpc-fdl).
"""

from collections.abc import Callable
from pathlib import Path

import pytest

from core_process import test_git
from core_process.core_support import Peer
from core_process.test_flush_close_transfer import Rig, _build
from core_process.test_git import _git, _open, _publish
from core_process.test_operations import Scenario, _side, _snapshot, _tree, set_key
from core_process.test_pad_copies import _copy, _rig as _pad_rig
from dpconfig.adapters import device_backup, profile_reader, sync_exec
from dpconfig.domain.duck_objs import dp_profile
from dpconfig.domain.file_op import DpFileOp
from dpconfig.service_layer import disk_guard, git_flow, stale_key_files
from dpconfig.service_layer.save_changes import PREVIEW_TITLE


git_settings = test_git.git_settings
rig = test_git.rig
other = test_git.other

TITLE = disk_guard.DISK_CHANGED_TITLE
MINE = 'profile_Coding/key1.txt'  # the key ``edit_first_key`` changes in the app
THEIRS = 'profile_Media/key1.txt'
OUTSIDE = b'STRING outside\n'
SAVE = {'name': 'save'}
CANCEL: dict[str, object] = {TITLE: False}


def _questions(rig: Rig) -> list[str]:
    """The text of each "changed on disk" question since the last call."""
    found = [str(text) for _kind, title, text in rig.asked if title == TITLE]
    rig.asked.clear()
    return found


@pytest.fixture(params=['folder', 'pad copy'])
def opened(request: pytest.FixtureRequest, tmp_path: Path, make_peer: Callable[..., Peer]) -> tuple[Rig, Path]:
    """The app with a local folder or a pad copy open, and the folder Save writes."""
    if request.param == 'pad copy':
        rig = _pad_rig(tmp_path, make_peer)
        rig.ok({'name': 'connect'})
        rig.asked.clear()
        return rig, _copy(rig)
    rig = _open_tree(tmp_path, make_peer, _tree('pro_typical'))
    return rig, rig.side.target


def _reopen(rig: Rig, folder: Path) -> None:
    copy = rig.state()['pad_copy']
    rig.ok(
        {'name': 'open_pad_copy', 'folder': copy['folder']} if copy else {'name': 'open_folder', 'path': str(folder)}
    )
    rig.asked.clear()


def _edit_key(rig: Rig, slot: int, text: str) -> None:
    rig.ok({'name': 'select_key', 'slot': slot})
    rig.ok({'name': 'store_script', 'profile': 0, 'slot': slot, 'tab': 'press', 'text': text})


def _backups_of(rig: Rig, path: str) -> list[bytes]:
    return [file.read_bytes() for file in (rig.side.root / 'backups').glob(f'*_device_before_save/{path}')]


def _edit(folder: Path) -> None:
    (folder / THEIRS).write_bytes(OUTSIDE)


def _add_key(folder: Path) -> None:
    (folder / 'profile_Media/key19.txt').write_bytes(OUTSIDE)


def _add_profile(folder: Path) -> None:
    (folder / 'profile_New').mkdir()
    (folder / 'profile_New/key1.txt').write_bytes(OUTSIDE)


def _delete(folder: Path) -> None:
    (folder / THEIRS).unlink()


@pytest.mark.parametrize(
    ('change', 'line'),
    [
        (_edit, f'- {THEIRS} (edited)'),
        (_add_key, '- profile_Media/key19.txt (added)'),
        (_add_profile, '- profile_New/key1.txt (added)'),
        (_delete, f'- {THEIRS} (deleted)'),
    ],
)
def test_an_outside_change_is_named_and_cancel_writes_nothing(
    opened: tuple[Rig, Path], change: Callable[[Path], None], line: str
) -> None:
    rig, folder = opened
    rig.edit_first_key()
    change(folder)
    before = _snapshot(folder)
    rig.ok(SAVE, CANCEL)
    (text,) = _questions(rig)
    assert [x for x in text.splitlines() if x.startswith('- ')] == [line]
    assert _snapshot(folder) == before
    assert rig.state()['unsaved'] is True
    assert rig.statuses[-1] == 'Save cancelled'

    rig.ok(SAVE)
    assert len(_questions(rig)) == 1  # Cancel did not count as an answer for the next Save
    assert rig.state()['unsaved'] is False
    rig.edit_first_key('STRING again')
    rig.ok(SAVE)
    assert _questions(rig) == []


def test_the_replaced_version_is_in_the_backup(opened: tuple[Rig, Path]) -> None:
    rig, folder = opened
    _edit(folder)
    rig.ok(SAVE)
    assert OUTSIDE in _backups_of(rig, THEIRS)


def test_a_removed_profile_that_changed_on_disk_is_asked_about(opened: tuple[Rig, Path]) -> None:
    rig, folder = opened
    rig.ok({'name': 'select_profile', 'index': 1})
    rig.ok({'name': 'remove_profile'})
    _edit(folder)
    rig.ok(SAVE, CANCEL)
    assert THEIRS in _questions(rig)[0]
    assert (folder / THEIRS).read_bytes() == OUTSIDE


def test_no_outside_change_asks_nothing(opened: tuple[Rig, Path]) -> None:
    rig, folder = opened
    for text in ('STRING one', 'STRING two'):
        rig.edit_first_key(text)
        rig.ok(SAVE)
    rig.ok({'name': 'rename_profile', 'new_name': 'coding'})  # Save renames the folder in place
    rig.ok(SAVE)
    rig.ok({'name': 'remove_profile'})
    rig.ok(SAVE)
    assert _questions(rig) == []
    assert not (folder / MINE).exists()


def test_line_endings_and_build_output_are_no_change(opened: tuple[Rig, Path]) -> None:
    rig, folder = opened
    rig.edit_first_key()
    rig.ok(SAVE)
    for path in folder.rglob('*.txt'):
        path.write_bytes(path.read_bytes().replace(b'\n', b'\r\n'))
    for path in folder.rglob('*.dsb'):
        path.unlink()
    (folder / 'profile_Coding/.DS_Store').write_bytes(b'x')
    rig.edit_first_key('STRING again')
    rig.ok(SAVE)
    (folder / 'profile_Coding/.DS_Store').write_bytes(b'y')
    rig.ok({'name': 'remove_profile'})
    rig.ok(SAVE)
    assert _questions(rig) == []


def test_a_file_restored_after_save_deleted_it_is_asked_about(opened: tuple[Rig, Path]) -> None:
    rig, folder = opened
    before = (folder / THEIRS).read_bytes()
    rig.ok({'name': 'select_profile', 'index': 1})
    rig.ok({'name': 'remove_profile'})
    rig.ok(SAVE)
    assert _questions(rig) == []
    (folder / THEIRS).parent.mkdir()
    (folder / THEIRS).write_bytes(before)
    rig.ok(SAVE, CANCEL)
    assert f'{THEIRS} (added)' in _questions(rig)[0]


def _open_tree(tmp_path: Path, make_peer: Callable[..., Peer], tree: dict[str, bytes]) -> Rig:
    side = _side(tmp_path, 'core', Scenario(tree=tree, steps=(), answers=(), order=()))
    peer = make_peer(build=_build(side, []))
    peer.hello()
    rig = Rig(side, peer)
    rig.open()
    return rig


def test_file_name_case_and_a_folder_the_load_left_out_ask_nothing(
    tmp_path: Path, make_peer: Callable[..., Peer]
) -> None:
    tree = _tree('pro_typical')
    tree['profile_Coding/KEY2.TXT'] = tree.pop('profile_Coding/key2.txt')
    tree['Profile_coding2/key1.txt'] = OUTSIDE
    rig = _open_tree(tmp_path, make_peer, tree)
    for text in ('STRING one', 'STRING two'):
        rig.edit_first_key(text)
        rig.ok(SAVE)
    assert _questions(rig) == []
    assert (rig.side.target / 'Profile_coding2/key1.txt').read_bytes() == OUTSIDE


def test_an_old_key_file_in_a_folder_save_renamed_asks_only_its_own_question(
    tmp_path: Path, make_peer: Callable[..., Peer]
) -> None:
    tree = _tree('pro_typical')
    orphan = 'profile_Coding/key19-release.txt'
    assert not any(path.startswith('profile_Coding/key19') for path in tree)
    rig = _open_tree(tmp_path, make_peer, {**tree, orphan: OUTSIDE})
    rig.ok({'name': 'rename_profile', 'new_name': 'coding'})
    rig.ok(SAVE)
    set_key(rig.peer.core.app.session, 18, 'New', 'STRING new')
    rig.asked.clear()
    rig.ok(SAVE)
    assert stale_key_files.STALE_TITLE in [title for _kind, title, _text in rig.asked]
    assert _questions(rig) == []
    assert not (rig.side.target / orphan).exists()


def test_commit_after_a_revert_in_a_terminal_asks_when_only_the_case_of_the_profile_name_changed(
    git_settings: None, opened: tuple[Rig, Path]
) -> None:
    del git_settings
    rig, folder = opened
    rig.edit_first_key('STRING good')
    rig.ok({'name': 'git_init'})
    rig.ok({'name': 'git_commit', 'message': 'Good'})
    _reopen(rig, folder)
    rig.ok({'name': 'rename_profile', 'new_name': 'coding'})
    rig.ok({'name': 'git_commit', 'message': 'Case'})
    rig.edit_first_key('STRING bad')
    rig.ok({'name': 'git_commit', 'message': 'Bad'})
    assert _questions(rig) == []
    _git(folder, 'revert', '--no-edit', 'HEAD')
    head = _git(folder, 'rev-parse', 'HEAD')
    _edit_key(rig, 1, 'STRING other key')
    rig.ok({'name': 'git_commit', 'message': 'Mine'}, CANCEL)
    assert 'profile_coding/key1.txt (edited)' in _questions(rig)[0]
    assert (folder / 'profile_coding/key1.txt').read_bytes().strip() == b'STRING good'
    assert _git(folder, 'rev-parse', 'HEAD') == head


def test_an_older_version_of_a_file_with_an_upper_case_name_is_asked_about(opened: tuple[Rig, Path]) -> None:
    rig, folder = opened
    lower, upper = (folder / 'profile_Coding' / name for name in ('key2.txt', 'KEY2.TXT'))
    lower.rename(upper)
    old = upper.read_bytes()
    _reopen(rig, folder)
    _edit_key(rig, 1, 'STRING newer')
    rig.ok(SAVE)
    assert _questions(rig) == []
    lower.write_bytes(old)
    rig.edit_first_key('STRING again')
    rig.ok(SAVE, CANCEL)
    assert 'key2.txt (edited)' in _questions(rig)[0].lower()
    assert lower.read_bytes() == old


def test_a_file_respelled_outside_keeps_no_record_of_its_old_text(opened: tuple[Rig, Path]) -> None:
    """Both sides make the same file, so the plan leaves it alone; its text under the old spelling is still dropped."""
    rig, folder = opened
    lower, upper = (folder / 'profile_Coding' / name for name in ('key2.txt', 'KEY2.TXT'))
    lower.rename(upper)
    old = upper.read_bytes()
    _reopen(rig, folder)
    _edit_key(rig, 1, 'STRING same')
    rig.ok(SAVE)
    made = lower.read_bytes()
    lower.write_bytes(old)
    _reopen(rig, folder)
    _edit_key(rig, 1, 'STRING same')
    upper.replace(lower)
    lower.write_bytes(made)
    rig.ok(SAVE)
    assert _questions(rig) == []
    lower.write_bytes(old)
    rig.ok(SAVE, CANCEL)
    assert 'key2.txt (edited)' in _questions(rig)[0].lower()


def test_two_files_that_compare_as_one_name_ask_nothing(tmp_path: Path, make_peer: Callable[..., Peer]) -> None:
    """``file_key`` folds 'ß' to 'ss', but the disk keeps the two folders apart: the app knows both texts."""
    tree = _tree('pro_typical')
    pair = ('Straße', 'Strasse')
    count = len(tree['profile_info.txt'].splitlines())
    for number, name in enumerate(pair, count + 1):
        tree['profile_info.txt'] = tree['profile_info.txt'].rstrip() + f'\n{number} {name}\n'.encode()
        tree[f'profile_{name}/config.txt'] = b'z1 A\n'
        tree[f'profile_{name}/key1.txt'] = f'STRING {number}\n'.encode()
    rig = _open_tree(tmp_path, make_peer, tree)
    assert rig.state()['profile_names'][-2:] == list(pair)
    for _name in pair:
        rig.ok({'name': 'select_profile', 'index': count})
        rig.ok({'name': 'remove_profile'})
    rig.ok(SAVE, CANCEL)
    assert _questions(rig) == []
    assert not list(rig.side.target.glob('profile_Str*'))


def test_an_edit_while_the_folder_loads_is_asked_about(
    opened: tuple[Rig, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    rig, folder = opened
    build = profile_reader.build_profile

    def then_edit(root: str) -> list[dp_profile]:
        profiles = build(root)
        _edit(folder)
        return profiles

    monkeypatch.setattr(profile_reader, 'build_profile', then_edit)
    _reopen(rig, folder)
    monkeypatch.undo()
    rig.ok(SAVE, CANCEL)
    assert f'{THEIRS} (edited)' in _questions(rig)[0]
    assert (folder / THEIRS).read_bytes() == OUTSIDE


def test_a_restored_folder_is_asked_about_when_the_case_of_its_name_changed(opened: tuple[Rig, Path]) -> None:
    rig, folder = opened
    before = (folder / MINE).read_bytes()
    rig.ok({'name': 'rename_profile', 'new_name': 'coding'})
    rig.ok(SAVE)
    rig.ok({'name': 'remove_profile'})
    rig.ok(SAVE)
    assert _questions(rig) == []
    (folder / MINE).parent.mkdir()
    (folder / MINE).write_bytes(before)
    rig.ok(SAVE, CANCEL)
    assert f'{MINE} (added)' in _questions(rig)[0]
    assert (folder / MINE).read_bytes() == before


def test_the_same_change_on_both_sides_asks_nothing(opened: tuple[Rig, Path]) -> None:
    rig, folder = opened
    rig.edit_first_key('STRING same')
    (folder / MINE).write_bytes(b'STRING same\r\n')
    rig.ok(SAVE)
    assert _questions(rig) == []


def test_an_outside_change_save_did_not_touch_is_still_new_to_the_next_save(
    tmp_path: Path, make_peer: Callable[..., Peer], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A file edited after Save made its plan, which leaves that file alone, is not taken for the app's own."""
    rig = _pad_rig(tmp_path, make_peer)
    rig.ok({'name': 'connect'})
    rig.edit_first_key()
    apply_ops = sync_exec.apply_ops_msc

    def then_edit(ops: tuple[DpFileOp, ...]) -> None:
        apply_ops(ops)
        _edit(_copy(rig))

    monkeypatch.setattr(sync_exec, 'apply_ops_msc', then_edit)
    rig.ok(SAVE)
    monkeypatch.undo()
    assert _questions(rig) == []
    rig.ok(SAVE, CANCEL)
    assert THEIRS in _questions(rig)[0]


def test_a_save_after_one_that_stopped_half_way_asks_nothing(
    opened: tuple[Rig, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    rig, _folder = opened
    rig.edit_first_key()
    rig.ok({'name': 'select_profile', 'index': 1})
    rig.ok({'name': 'remove_profile'})
    apply_ops = sync_exec.apply_ops_msc

    def stop_half_way(ops: tuple[DpFileOp, ...]) -> None:
        apply_ops(ops[: len(ops) // 2])
        raise OSError('disk full')

    monkeypatch.setattr(sync_exec, 'apply_ops_msc', stop_half_way)
    rig.ok(SAVE)
    monkeypatch.undo()
    assert rig.state()['unsaved'] is True
    rig.ok({'name': 'select_profile', 'index': 0})
    rig.edit_first_key('STRING after')
    rig.ok(SAVE)
    assert _questions(rig) == []
    assert rig.state()['unsaved'] is False


def _during(rig: Rig, title: str, change: Callable[[], object]) -> None:
    """Run ``change`` once, while the question ``title`` is open."""
    answer = rig.peer.answer
    left = [change]

    def changing(qid: int, value: object) -> None:
        if left and rig.asked[-1][1] == title:
            left.pop()()
        answer(qid, value)

    rig.peer.answer = changing


@pytest.mark.parametrize('title', [PREVIEW_TITLE, TITLE])
def test_an_edit_while_a_save_question_is_open_is_asked_about(rig: Rig, title: str) -> None:
    folder = rig.side.target
    rig.edit_first_key()
    if title == TITLE:
        _edit(folder)
    _during(rig, title, lambda: (folder / MINE).write_bytes(OUTSIDE))
    rig.ok(SAVE)
    texts = _questions(rig)
    assert len(texts) == (1 if title == PREVIEW_TITLE else 2)
    assert MINE in texts[-1]


def _after_each_backup(monkeypatch: pytest.MonkeyPatch, *changes: Callable[[], object]) -> None:
    """Run the next of ``changes`` right after Save copied the folder to the backup."""
    back_up = device_backup.back_up_device_tree
    left = list(changes)

    def then_change(root: str, destination: str, target: str) -> device_backup.DeviceBackup:
        done = back_up(root, destination, target)
        if left:
            left.pop(0)()
        return done

    monkeypatch.setattr(device_backup, 'back_up_device_tree', then_change)


def test_an_edit_during_the_backup_is_asked_about_and_backed_up(
    opened: tuple[Rig, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    rig, folder = opened
    later = b'STRING later\n'
    rig.edit_first_key()
    mine = folder / MINE
    _after_each_backup(monkeypatch, lambda: mine.write_bytes(OUTSIDE), lambda: mine.write_bytes(later))
    rig.ok(SAVE)
    assert [MINE in text for text in _questions(rig)] == [True, True]
    assert {OUTSIDE, later} <= set(_backups_of(rig, MINE))
    assert mine.read_bytes() not in {OUTSIDE, later}
    assert rig.state()['unsaved'] is False


def test_cancel_after_an_edit_during_the_backup_writes_nothing(
    opened: tuple[Rig, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    rig, folder = opened
    rig.edit_first_key()
    before = _snapshot(folder)
    _after_each_backup(monkeypatch, lambda: (folder / MINE).write_bytes(OUTSIDE))
    rig.ok(SAVE, CANCEL)
    assert len(_questions(rig)) == 1
    assert _snapshot(folder) == {**before, MINE: OUTSIDE}
    assert rig.state()['unsaved'] is True


def test_a_version_the_app_knows_that_comes_back_during_the_backup_is_backed_up_too(
    opened: tuple[Rig, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    rig, folder = opened
    known = (folder / MINE).read_bytes()
    (folder / MINE).write_bytes(OUTSIDE)
    rig.edit_first_key()
    _after_each_backup(monkeypatch, lambda: (folder / MINE).write_bytes(known))
    rig.ok(SAVE)
    assert len(_questions(rig)) == 1
    assert {OUTSIDE, known} <= set(_backups_of(rig, MINE))


def test_a_folder_picked_when_connect_finds_no_pad_is_guarded(tmp_path: Path, make_peer: Callable[..., Peer]) -> None:
    rig = _pad_rig(tmp_path, make_peer, scan=[])
    folder = rig.side.target
    answer = rig.peer.answer

    def pick(qid: int, value: object) -> None:
        answer(qid, str(folder) if rig.asked[-1][0] == 'askdirectory' else value)

    rig.peer.answer = pick
    rig.ok({'name': 'connect'})
    assert rig.state()['root_path'] == str(folder)
    _edit(folder)
    rig.edit_first_key()
    rig.ok(SAVE, CANCEL)
    assert THEIRS in _questions(rig)[0]


def test_commit_saves_over_an_outside_edit_only_after_the_question(rig: Rig, other: Path) -> None:
    del other
    rig.edit_first_key()
    _edit(rig.side.target)
    rig.ok({'name': 'git_commit', 'message': 'Mine'}, CANCEL)
    assert THEIRS in _questions(rig)[0]
    assert (rig.side.target / THEIRS).read_bytes() == OUTSIDE
    assert _git(rig.side.target, 'log', '-1', '--format=%s') == 'First'
    assert rig.statuses[-1] == 'Commit cancelled'


def test_a_branch_switch_while_commit_shows_the_preview_is_asked_about(rig: Rig, other: Path) -> None:
    del other
    folder = rig.side.target
    _git(folder, 'switch', '-c', 'side')
    (folder / MINE).write_bytes(OUTSIDE)
    _git(folder, 'commit', '--all', '-m', 'Side')
    _git(folder, 'switch', 'main')
    rig.edit_first_key()
    _during(rig, PREVIEW_TITLE, lambda: _git(folder, 'switch', 'side'))
    rig.ok({'name': 'git_commit', 'message': 'Mine'}, {**CANCEL, git_flow.PASSWORDS_TITLE: True})
    assert MINE in _questions(rig)[0]
    assert (folder / MINE).read_bytes() == OUTSIDE
    assert _git(folder, 'log', '-1', '--format=%s') == 'Side'


def test_a_save_after_a_pull_asks_nothing(rig: Rig, other: Path) -> None:
    _publish(other)
    rig.ok({'name': 'git_pull'})
    rig.edit_first_key()
    rig.ok(SAVE)
    assert _questions(rig) == []


def test_commit_after_a_pull_in_a_terminal_asks_before_it_puts_the_old_text_back(
    git_settings: None, opened: tuple[Rig, Path]
) -> None:
    del git_settings
    rig, folder = opened
    rig.ok({'name': 'git_init'})
    rig.ok({'name': 'git_commit', 'message': 'First'})
    _git(folder, 'switch', '-c', 'remote')
    _edit(folder)
    _git(folder, 'commit', '--all', '-m', 'Afar')
    _git(folder, 'switch', 'main')
    rig.edit_first_key()
    _git(folder, 'merge', '--ff-only', 'remote')
    rig.asked.clear()
    rig.ok({'name': 'git_commit', 'message': 'Mine'}, CANCEL)
    assert f'{THEIRS} (edited)' in _questions(rig)[0]
    assert (folder / THEIRS).read_bytes() == OUTSIDE
    assert _git(folder, 'log', '-1', '--format=%s') == 'Afar'


def test_a_clone_with_crlf_files_asks_nothing(rig: Rig, other: Path, tmp_path: Path) -> None:
    del other
    _git(tmp_path, 'clone', '--config', 'core.autocrlf=true', 'remote.git', 'windows')
    clone = tmp_path / 'windows'
    assert b'\r\n' in (clone / THEIRS).read_bytes()
    _open(rig, clone, True, True)
    for text in ('STRING one', 'STRING two'):
        rig.edit_first_key(text)
        rig.ok(SAVE)
        _git(clone, 'checkout', 'HEAD', '--', THEIRS)  # CRLF again
    assert _questions(rig) == []
