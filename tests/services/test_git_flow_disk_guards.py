import os
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any, Literal

import pytest
from core_process.core_support import Peer

from dpconfig.adapters import disk_snapshot, ds_stdlib, profile_reader, profile_store, sync_scan, text_io
from dpconfig.adapters.pad_copy_store import PadCopyStore
from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD
from dpconfig.domain.sync_plan import renamed_dirs
from dpconfig.entrypoints.core_process.core import Core, build_core
from dpconfig.entrypoints.core_process.operations import Adapters
from dpconfig.entrypoints.core_process.transport import LineWriter
from dpconfig.service_layer import connect_flow, profile_delete_confirm
from dpconfig.service_layer.app_config import AppConfig
from dpconfig.service_layer.app_state import AppState
from services.test_git_flow import _command, _git, _profile, open_peer
from services.test_git_flow_guards import _init_desk_repo
from services.test_git_flow_sync import _auto_cmd, _make_git_ops_peer


@pytest.fixture
def peer(monkeypatch: pytest.MonkeyPatch) -> Iterator[Peer]:
    yield from open_peer(monkeypatch)


@pytest.mark.parametrize(
    ('rel_path', 'body'),
    [
        ('profile_Desk/key2.txt', 'DELAY 777\n'),
        ('profile_Desk/key99.txt', 'DELAY 99\n'),
        ('profile_Desk/config.txt', 'z1 Test\nnew_setting 77\n'),
        ('profile_info.txt', '1 Desk\n2 Missing\n'),
        ('profile_Unlisted/config.txt', 'z1 Other\n'),
    ],
)
def test_commit_warns_before_overwriting_unparsed_orphan_and_unlisted_disk_changes(
    peer: Peer, tmp_path: Path, rel_path: str, body: str
) -> None:
    folder = tmp_path / 'disk_guard'
    _init_desk_repo(folder)

    _command(peer, 'open_folder', [True, True], path=str(folder))
    _command(peer, 'store_header', text='REM header only\n')

    target = folder / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    text_io.write_text(target, body)
    if rel_path.startswith('profile_Unlisted/'):
        text_io.write_text(target.parent / 'key1.txt', 'DELAY 505\n')

    cancelled = _command(peer, 'git_commit', [True, False], message='header only')
    assert [q['title'] for q in cancelled['questions']] == ['Unsaved changes', 'Files changed on disk']
    assert rel_path in cancelled['questions'][1]['message']
    assert text_io.read_text(target) == body
    assert not (folder / 'user_header.txt').exists()


@pytest.mark.parametrize(('model', 'serial'), [('2020', '000000D7'), ('pro', '000000A1')])
def test_pad_copy_commit_warns_before_deleting_untracked_orphan_key(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, model: Literal['2020', 'pro'], serial: str
) -> None:
    for role in ('AUTHOR', 'COMMITTER'):
        monkeypatch.setenv(f'GIT_{role}_NAME', 'Test')
        monkeypatch.setenv(f'GIT_{role}_EMAIL', 'test@example.invalid')
    lib = tmp_path / f'lib_{model}'
    copy = PadCopyStore(lib).create(model, name='Desk', serial=serial)
    desk = _init_desk_repo(copy.folder)

    def build(writer: LineWriter, app: AppState) -> Core:
        app.session.settings.stdlib_line_list = ds_stdlib.default_stdlib_code.splitlines()
        adapters = replace(Adapters.real(AppConfig.from_env({})), library_root=lib)
        return build_core(writer, app, adapters)

    client = Peer(build=build)
    try:
        client.hello()
        _command(client, 'open_pad_copy', folder=copy.folder.name)
        _command(client, 'store_header', text='REM header only\n')
        orphan = desk / 'key2.txt'
        text_io.write_text(orphan, 'DELAY 777\n')

        cancelled = _command(client, 'git_commit', [True, False], message='header only')
        assert [q['title'] for q in cancelled['questions']] == ['Unsaved changes', 'Files changed on disk']
        assert 'profile_Desk/key2.txt' in cancelled['questions'][1]['message']
        assert text_io.read_text(orphan) == 'DELAY 777\n'
    finally:
        client.close()


def test_external_disk_change_during_load_is_not_absorbed(
    peer: Peer, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    folder = tmp_path / 'mid_load'
    desk = _init_desk_repo(folder)

    orig_build = profile_reader.build_profile
    injected = {'done': False}

    def racing_build(root_dir_path: str) -> list[profile_reader.dp_profile]:
        profiles = orig_build(root_dir_path)
        if not injected['done'] and Path(root_dir_path) == folder:
            injected['done'] = True
            text_io.write_text(desk / 'key1.txt', 'DELAY 777\n')
        return profiles

    monkeypatch.setattr(profile_reader, 'build_profile', racing_build)
    _command(peer, 'open_folder', [True, True], path=str(folder))
    _command(peer, 'store_header', text='REM header only\n')

    cancelled = _command(peer, 'git_commit', [True, False], message='header only')
    assert [q['title'] for q in cancelled['questions']] == ['Unsaved changes', 'Files changed on disk']
    assert 'profile_Desk/key1.txt' in cancelled['questions'][1]['message']
    assert text_io.read_text(desk / 'key1.txt') == 'DELAY 777\n'


def test_case_mismatched_profile_folder_loads_and_plans_in_place_rename(tmp_path: Path) -> None:
    disk = tmp_path / 'disk'
    desk = _profile(disk, 'Desk')
    text_io.write_text(disk / 'profile_info.txt', '1 DESK\n')
    text_io.write_text(desk / 'key1.txt', 'DELAY 10\n')

    loaded = profile_store.load_tree(str(disk), is_dir_for_dp24=True)
    assert [str(p.name) for p in loaded.profiles] == ['DESK']
    assert loaded.report.is_empty

    model_dir = tmp_path / 'model'
    upper = _profile(model_dir, 'DESK')
    text_io.write_text(model_dir / 'profile_info.txt', '1 DESK\n')
    text_io.write_text(upper / 'key1.txt', 'DELAY 10\n')

    ops = sync_scan.get_file_sync_ops(str(disk), str(model_dir), loaded.report.protected_paths)
    assert profile_delete_confirm.profile_changes(ops, str(model_dir)).removed == ()
    assert dict(renamed_dirs(ops)) == {'profile_Desk': 'profile_DESK'}


@contextmanager
def _deny_dir_listing(directory: Path) -> Iterator[None]:
    if sys.platform == 'win32':
        user = os.environ['USERNAME']
        subprocess.run(['icacls', str(directory), '/deny', f'{user}:(RD)'], check=True, capture_output=True)
        try:
            yield
        finally:
            subprocess.run(['icacls', str(directory), '/remove:d', user], check=True, capture_output=True)
    else:
        directory.chmod(0o000)
        try:
            yield
        finally:
            directory.chmod(0o700)


def _make_dir_link(link: Path, target: Path) -> None:
    if sys.platform == 'win32':
        subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(target)], check=True, capture_output=True)
    else:
        link.symlink_to(target, target_is_directory=True)


def _remove_dir_link(link: Path) -> None:
    if sys.platform == 'win32':
        link.rmdir()
    else:
        link.unlink()


@pytest.mark.parametrize('case', ['profile_Old', 'profile_Desk/sub', 'dpkm_x', 'dangling_junction', 'looping_junction'])
def test_unreadable_subfolders_and_junctions_do_not_block_open(peer: Peer, tmp_path: Path, case: str) -> None:
    folder = tmp_path / f'unreadable_{case.replace("/", "_")}'
    desk = _profile(folder, 'Desk')
    text_io.write_text(folder / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk / 'key1.txt', 'DELAY 10\n')

    if case in {'profile_Old', 'profile_Desk/sub', 'dpkm_x'}:
        locked = folder / case
        locked.mkdir(parents=True)
        text_io.write_text(locked / 'inside.txt', 'data\n')
        with _deny_dir_listing(locked):
            opened = _command(peer, 'open_folder', [True, True], path=str(folder))
            assert opened['profile_names'] == ['Desk']
            assert opened['editable'] is True
            snap = peer.core.app.session.disk_files
            assert snap is not None and snap.get(case) == 'dir:unreadable'
    elif case == 'dangling_junction':
        link = folder / 'profile_Dangling'
        _make_dir_link(link, tmp_path / 'does_not_exist')
        try:
            opened = _command(peer, 'open_folder', [True, True], path=str(folder))
            assert opened['profile_names'] == ['Desk']
            assert opened['editable'] is True
        finally:
            _remove_dir_link(link)
    else:
        link = desk / 'loop'
        _make_dir_link(link, desk)
        try:
            opened = _command(peer, 'open_folder', [True, True], path=str(folder))
            assert opened['profile_names'] == ['Desk']
            assert opened['editable'] is True
        finally:
            _remove_dir_link(link)


def _load_connect_fakes() -> Any:
    import importlib.util

    fakes_dir = Path(__file__).resolve().parents[1] / 'profile'
    if str(fakes_dir) not in sys.path:
        sys.path.insert(0, str(fakes_dir))
    spec = importlib.util.spec_from_file_location('_connect_fakes', fakes_dir / 'connect_fakes.py')
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _empty_session() -> Any:
    from dpconfig.domain.device_model import DuckyPadDevice
    from dpconfig.domain.duck_objs import dp_global_settings
    from dpconfig.service_layer.load_notice import SkippedOnLoad
    from dpconfig.service_layer.session import Session

    return Session(
        device=DuckyPadDevice(),
        settings=dp_global_settings(),
        profiles=[],
        root_path='',
        skipped_on_load=SkippedOnLoad(),
    )


def test_real_device_load_skips_disk_snapshot_and_failed_snapshot_never_fails_save(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    connect_fakes = _load_connect_fakes()
    fake_gui, make_connect_run = connect_fakes.FakeGui, connect_fakes.make_connect_run

    drive = tmp_path / 'pro_drive'
    desk = _profile(drive, 'Desk')
    text_io.write_text(drive / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk / 'key1.txt', 'DELAY 10\n')
    calls: list[str] = []
    orig_capture = disk_snapshot.capture_disk_snapshot

    def spy_capture(root_path: str) -> Any:
        calls.append(root_path)
        return orig_capture(root_path)

    monkeypatch.setattr(disk_snapshot, 'capture_disk_snapshot', spy_capture)
    pro_info = {'dp_model': DP_MODEL_DUCKYPAD_PRO, 'serial': 'PRO1', 'hid_path': b'pro', 'fw_version': '3.0.0'}
    gui = fake_gui(scan=[pro_info], drive=str(drive))
    run = make_connect_run(tmp_path, gui, _empty_session())
    run.connect_button_click()
    assert [str(p.name) for p in run.state.profiles] == ['Desk']
    assert calls == []
    assert run.state.disk_files is None

    dp20_info = {'dp_model': DP_MODEL_OG_DUCKYPAD, 'serial': 'OG1', 'hid_path': b'og', 'fw_version': '3.0.0'}
    gui20 = fake_gui(scan=[dp20_info])
    dump_dir = tmp_path / 'hid_dump'
    desk20 = _profile(dump_dir, 'Desk')
    text_io.write_text(dump_dir / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk20 / 'key1.txt', 'DELAY 10\n')
    run20 = make_connect_run(tmp_path, gui20, _empty_session(), hid_dump_path=str(dump_dir))
    run20.connect_button_click()
    assert [str(p.name) for p in run20.state.profiles] == ['Desk']
    assert calls == []
    assert run20.state.disk_files is None

    # A finished Save must never fail if snapshot capture raises OSError on backup_path.
    def broken_scandir(_path: object) -> Any:
        raise PermissionError('denied')

    monkeypatch.setattr(os, 'scandir', broken_scandir)
    assert disk_snapshot.capture_disk_snapshot(str(drive)) is None
    assert disk_snapshot.update_after_sync(None, str(drive), str(drive), ()) is None


def test_commit_asks_honestly_after_partial_failed_save(peer: Peer, tmp_path: Path) -> None:
    folder = tmp_path / 'partial_save'
    prof_a = _profile(folder, 'A')
    prof_b = _profile(folder, 'B')
    text_io.write_text(folder / 'profile_info.txt', '1 A\n2 B\n')
    text_io.write_text(prof_a / 'key1.txt', 'DELAY 10\n')
    text_io.write_text(prof_b / 'key1.txt', 'DELAY 20\n')
    _git(folder, 'init', '-b', 'main')
    _git(folder, 'add', '.')
    _git(folder, 'commit', '-m', 'base')

    _command(peer, 'open_folder', [True, True], path=str(folder))
    _command(peer, 'select_key', slot=0)
    _command(peer, 'store_script', profile=0, slot=0, tab='press', text='DELAY 111')
    _command(peer, 'select_profile', index=1)
    _command(peer, 'select_key', slot=0)
    _command(peer, 'store_script', profile=1, slot=0, tab='press', text='DELAY 222')

    target_b = prof_b / 'key1.txt'
    target_b.chmod(0o444)
    try:
        failed_save = _command(peer, 'save', [True, None])
        assert failed_save['questions'][1]['kind'] == 'showerror'
    finally:
        target_b.chmod(0o644)

    # Outside changes after the failed Save: add A/key2.txt and edit B/key1.txt.
    text_io.write_text(prof_a / 'key2.txt', 'DELAY 555\n')
    text_io.write_text(target_b, 'DELAY 666\n')

    cancelled = _command(peer, 'git_commit', [True, False], message='after failed save')
    assert len(cancelled['questions']) == 2
    assert cancelled['questions'][0]['title'] == 'Unsaved changes'
    assert cancelled['questions'][1]['kind'] == 'askyesno_warning'
    assert 'could not tell' in cancelled['questions'][1]['message'].lower()
    assert text_io.read_text(prof_a / 'key2.txt') == 'DELAY 555\n'
    assert text_io.read_text(target_b) == 'DELAY 666\n'

    # Even if outside edits restore the load-time bytes (killing the "disk_files kept after sync starts" mutant),
    # disk state is still unknown after a failed Save, so Commit must still ask honestly.
    (prof_a / 'key2.txt').unlink()
    text_io.write_text(prof_a / 'key1.txt', 'DELAY 10\n')
    text_io.write_text(target_b, 'DELAY 20\n')
    still_unknown = _command(peer, 'git_commit', [True, False], message='still unknown')
    assert len(still_unknown['questions']) == 2
    assert still_unknown['questions'][1]['kind'] == 'askyesno_warning'
    assert 'could not tell' in still_unknown['questions'][1]['message'].lower()

    # Confirming Save & Commit succeeds and restores known disk state for subsequent commits.
    confirmed = _command(peer, 'git_commit', [True, True, True], message='overwrite confirmed')
    assert confirmed['git']['dirty_count'] == 0
    _command(peer, 'store_header', text='REM clean next\n')
    clean_next = _command(peer, 'git_commit', [True, True], message='known again')
    assert [q['title'] for q in clean_next['questions']] == ['Unsaved changes', 'Save these changes?']


def test_non_save_files_inside_profile_do_not_warn_unless_folder_removed(peer: Peer, tmp_path: Path) -> None:
    folder = tmp_path / 'ds_store'
    desk = _profile(folder, 'Desk')
    extra = _profile(folder, 'Extra')
    text_io.write_text(folder / 'profile_info.txt', '1 Desk\n2 Extra\n')
    text_io.write_text(desk / 'key1.txt', 'DELAY 10\n')
    text_io.write_text(extra / 'key1.txt', 'DELAY 20\n')
    _git(folder, 'init', '-b', 'main')
    _git(folder, 'add', '.')
    _git(folder, 'commit', '-m', 'base')

    _command(peer, 'open_folder', [True, True], path=str(folder))
    # External non-Save files inside kept profile Desk: .DS_Store, notes.txt, subfolder files.
    (desk / '.DS_Store').write_bytes(b'\x00\x00\x00\x01Bud1')
    text_io.write_text(desk / 'notes.txt', 'my notes\n')
    (desk / 'sub').mkdir()
    text_io.write_text(desk / 'sub' / 'other.txt', 'nested\n')
    (desk / 'key_sub').mkdir()
    text_io.write_text(desk / 'key_sub' / 'nested.txt', 'nested key\n')

    _command(peer, 'store_header', text='REM header edit\n')
    committed = _command(peer, 'git_commit', [True, True], message='no false warning')
    assert [q['title'] for q in committed['questions']] == ['Unsaved changes', 'Save these changes?']
    assert (desk / '.DS_Store').is_file()
    assert text_io.read_text(desk / 'notes.txt') == 'my notes\n'

    # Case-only rename keeps profile_Desk in place, so .DS_Store inside it must not warn either.
    _command(peer, 'select_profile', index=0)
    _command(peer, 'rename_profile', new_name='DESK')
    renamed = _command(peer, 'git_commit', [True, True], message='case rename with ds_store')
    assert [q['title'] for q in renamed['questions']] == ['Unsaved changes', 'Save these changes?']

    # Now add .DS_Store and notes.txt inside Extra, and REMOVE profile Extra in the app:
    # Save's RMDIR will delete the whole folder, so Commit MUST warn!
    (extra / '.DS_Store').write_bytes(b'\x00\x00\x00\x01Bud1')
    text_io.write_text(extra / 'notes.txt', 'extra notes\n')
    _command(peer, 'select_profile', index=1)
    _command(peer, 'remove_profile', [True])
    warned = _command(peer, 'git_commit', [True, False], message='remove extra')
    assert [q['title'] for q in warned['questions']] == ['Unsaved changes', 'Files changed on disk']
    assert 'profile_Extra/.DS_Store' in warned['questions'][1]['message']
    assert 'profile_Extra/notes.txt' in warned['questions'][1]['message']
    assert (extra / '.DS_Store').is_file()
    assert text_io.read_text(extra / 'notes.txt') == 'extra notes\n'


def test_save_predicts_disk_state_instead_of_recapturing_outside_changes(peer: Peer, tmp_path: Path) -> None:
    folder = tmp_path / 'predict_vs_recapture'
    desk = _profile(folder, 'Desk')
    text_io.write_text(folder / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk / 'key1.txt', 'DELAY 10\n')
    text_io.write_text(desk / 'key3.txt', 'REM orphan v1\n')
    _git(folder, 'init', '-b', 'main')
    _git(folder, 'add', '.')
    _git(folder, 'commit', '-m', 'base')

    _command(peer, 'open_folder', [True, True], path=str(folder))
    # Edit protected orphan key3.txt outside the app, then Save an unrelated header edit.
    text_io.write_text(desk / 'key3.txt', 'REM orphan v2\n')
    _command(peer, 'store_header', text='REM header\n')
    _command(peer, 'save', [None, True])
    assert text_io.read_text(desk / 'key3.txt') == 'REM orphan v2\n'

    # Now assign key 3 in the app so the next Save WILL overwrite key3.txt: Commit must warn!
    _command(peer, 'select_key', slot=2)
    _command(peer, 'rename_key', slot=2, profile=0, text='K3')
    _command(peer, 'store_script', profile=0, slot=2, tab='press', text='DELAY 33')
    warned = _command(peer, 'git_commit', [True, False], message='overwrite key3')
    assert [q['title'] for q in warned['questions']] == ['Unsaved changes', 'Files changed on disk']
    assert 'profile_Desk/key3.txt' in warned['questions'][1]['message']
    assert text_io.read_text(desk / 'key3.txt') == 'REM orphan v2\n'


def test_case_only_rename_save_predicts_renamed_folder_without_false_warning(peer: Peer, tmp_path: Path) -> None:
    folder = tmp_path / 'rename_predict'
    desk = _profile(folder, 'Desk')
    text_io.write_text(folder / 'profile_info.txt', '1 Desk\n')
    text_io.write_text(desk / 'key1.txt', 'DELAY 10\n')
    text_io.write_text(desk / 'key3.txt', 'REM orphan\n')
    _git(folder, 'init', '-b', 'main')
    _git(folder, 'add', '.')
    _git(folder, 'commit', '-m', 'base')

    _command(peer, 'open_folder', [True, True], path=str(folder))
    _command(peer, 'rename_profile', new_name='DESK')
    _command(peer, 'save', [None, True])

    _command(peer, 'store_header', text='REM after case rename\n')
    committed = _command(peer, 'git_commit', [True, True], message='no false warning after case rename')
    assert [q['title'] for q in committed['questions']] == ['Unsaved changes', 'Save these changes?']


def test_connect_folder_fallback_carries_over_and_failed_load_restores_disk_files(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    for role in ('AUTHOR', 'COMMITTER'):
        monkeypatch.setenv(f'GIT_{role}_NAME', 'Test')
        monkeypatch.setenv(f'GIT_{role}_EMAIL', 'test@example.invalid')
    folder_a = tmp_path / 'folder_a'
    desk_a = _init_desk_repo(folder_a)
    folder_b = tmp_path / 'folder_b'
    _init_desk_repo(folder_b)

    client, ops = _make_git_ops_peer(monkeypatch, scan_empty=True)
    try:
        _auto_cmd(client, 'connect', (True, str(folder_a), True, True))
        assert ops.disk_changed_files() == ()
        assert client.core.app.session.disk_files is not None

        # External edit after Connect fallback must name the specific file (not unknown, not silent).
        _command(client, 'store_header', text='REM fallback edit\n')
        text_io.write_text(desk_a / 'key1.txt', 'DELAY 777\n')
        warned = _command(client, 'git_commit', [True, False], message='fallback warn')
        assert [q['title'] for q in warned['questions']] == ['Unsaved changes', 'Files changed on disk']
        assert 'profile_Desk/key1.txt' in warned['questions'][1]['message']
        assert 'could not tell' not in warned['questions'][1]['message'].lower()
    finally:
        client.close()

    # Failed load after state.disk_files was already replaced must restore the previous disk_files.
    connect_fakes = _load_connect_fakes()
    fake_gui, make_connect_run = connect_fakes.FakeGui, connect_fakes.make_connect_run

    gui = fake_gui(yes_no=[True, True, True, True])
    run = make_connect_run(tmp_path, gui, _empty_session())
    connect_flow.open_folder(run.state, run.ports, str(folder_a))
    snap_a = run.state.disk_files
    assert snap_a is not None

    class _ExplodingGrid:
        def __getattr__(self, name: str) -> Any:
            return getattr(run.ports.grid, name)

        def enable_buttons(self) -> None:
            raise OSError('grid exploded')

    connect_flow.open_folder(run.state, replace(run.ports, grid=_ExplodingGrid()), str(folder_b))
    assert run.state.root_path == str(folder_a)
    assert run.state.disk_files == snap_a
