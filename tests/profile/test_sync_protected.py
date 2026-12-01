"""B4: the sync never deletes what the load left out (``protected`` paths).

B4 (fixed in the data-loss pass): ``sync_plan.get_file_sync_ops`` takes the
``protected`` paths from ``load_report`` and plans no delete or rmdir for them
or anything inside a protected folder. A folder that holds a protected path is
emptied around it instead of removed; copies of model-owned files still run.

Units build small trees in ``tmp_path``. The end-to-end cases load a fixture
profile tree as the device (MSC drive or local folder), save the model to a
backup with the real services, sync, and pin the plan and the device tree in
``goldens/protected/``.
"""

import shutil
from collections.abc import Callable
from pathlib import Path

import pytest
from profile_services import service_save
from profile_support import TREES, make_setting, model_snapshot
from sync.sync_helpers import CasePaths, assert_golden, canonical_ops, serialize_op, snapshot_tree

import duck_objs
import file_sync
import hid_common
import load_report
import profile_store
import sync_exec
import sync_plan
from hid_common import DP_MODEL_DUCKYPAD_PRO


E2E_TREES = ['legacy_layout', 'malformed_config', 'non_ascii', 'orphan_keys', 'skipped_items']


def _write(root: Path, files: dict[str, bytes]) -> Path:
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    return root


def _pair(tmp_path: Path, device: dict[str, bytes], backup: dict[str, bytes]) -> CasePaths:
    return CasePaths(device=_write(tmp_path / 'device', device), backup=_write(tmp_path / 'backup', backup))


def _plan(paths: CasePaths, protected: frozenset[str] = frozenset()) -> list[dict[str, object]]:
    ops = sync_plan.get_file_sync_ops(str(paths.device), str(paths.backup), protected)
    return [serialize_op(op, paths) for op in ops]


def _deleted(plan: list[dict[str, object]]) -> set[str]:
    """Device paths the plan deletes, relative and '/'-separated."""
    out = set()
    for op in plan:
        if op['action'] in {'rmf', 'rmdir'}:
            local_dir = str(op['local_dir'])
            source = str(op['source_path'])
            out.add(f'{local_dir}/{source}' if local_dir else source)
    return out


BASE = {'profile_info.txt': b'1 A\n', 'profile_A/config.txt': b'z1 a\n', 'profile_A/key1.txt': b'STRING a\n'}


def test_protected_root_file_is_not_deleted(tmp_path: Path) -> None:
    paths = _pair(tmp_path, {**BASE, 'key9.txt': b'x', 'config.txt': b'y'}, BASE)
    assert _deleted(_plan(paths)) == {'key9.txt', 'config.txt'}
    assert _plan(paths, frozenset({'key9.txt', 'config.txt'})) == []


def test_protected_folder_is_not_removed(tmp_path: Path) -> None:
    paths = _pair(tmp_path, {**BASE, 'profile_Old/config.txt': b'z1 o\n', 'profile_Old/key1.txt': b'o'}, BASE)
    assert _deleted(_plan(paths)) == {'profile_Old'}
    assert _plan(paths, frozenset({'profile_Old'})) == []


def test_protected_file_in_kept_profile_is_not_deleted(tmp_path: Path) -> None:
    paths = _pair(tmp_path, {**BASE, 'profile_A/key3.txt': b'orphan', 'profile_A/key3.dsb': b'\x01'}, BASE)
    plan = _plan(paths, frozenset({'profile_A/key3.txt'}))
    assert _deleted(plan) == {'profile_A/key3.dsb', 'profile_A/state.sps'}


def test_folder_holding_a_protected_file_is_emptied_around_it(tmp_path: Path) -> None:
    """A profile removed in the GUI still holds a protected file: everything else goes, the folder stays."""
    device = {
        **BASE,
        'profile_Gone/config.txt': b'z1 g\n',
        'profile_Gone/key1.txt': b'g',
        'profile_Gone/key5.txt': b'orphan',
        'profile_Gone/state.sps': b'\x00',
        'profile_Gone/sub/a.txt': b'a',
        'profile_Gone/kept/b.txt': b'b',
    }
    paths = _pair(tmp_path, device, BASE)
    protected = frozenset({'profile_Gone/key5.txt', 'profile_Gone/kept/b.txt'})
    plan = _plan(paths, protected)
    assert _deleted(plan) == {
        'profile_Gone/config.txt',
        'profile_Gone/key1.txt',
        'profile_Gone/state.sps',
        'profile_Gone/sub',
    }
    # state.sps is deleted once, not again by the state.sps phase.
    assert len(plan) == len({tuple(sorted(op.items())) for op in plan})
    sync_exec.apply_ops_msc(sync_plan.get_file_sync_ops(str(paths.device), str(paths.backup), protected))
    left = sorted(
        p.relative_to(paths.device / 'profile_Gone').as_posix() for p in (paths.device / 'profile_Gone').rglob('*')
    )
    assert left == ['kept', 'kept/b.txt', 'key5.txt']


def test_changed_protected_file_is_overwritten_not_deleted_first(tmp_path: Path) -> None:
    """A changed file is copied over its old version (B10, step 5), protected or not."""
    paths = _pair(tmp_path, {**BASE, 'profile_A/key1.txt': b'old'}, BASE)
    plan = _plan(paths, frozenset({'profile_A/key1.txt'}))
    assert [(op['action'], op['source_path']) for op in plan if op['source_path'] != 'state.sps'] == [
        ('cpf', 'key1.txt')
    ]


def test_writes_into_a_protected_folder_keep_its_other_files(tmp_path: Path) -> None:
    """A new profile named like an unlisted folder: its files are written, the folder's own files stay."""
    device = {**BASE, 'profile_B/config.txt': b'z2 b\n', 'profile_B/key2.txt': b'old b', 'profile_B/state.sps': b''}
    backup = {
        'profile_info.txt': b'1 A\n2 B\n',
        'profile_A/config.txt': b'z1 a\n',
        'profile_A/key1.txt': b'STRING a\n',
        'profile_B/config.txt': b'z1 new\n',
        'profile_B/key1.txt': b'new',
    }
    paths = _pair(tmp_path, device, backup)
    plan = _plan(paths, frozenset({'profile_B'}))
    # Nothing is deleted: the changed profile_info.txt is copied over (B10), nothing inside profile_B goes.
    assert _deleted(plan) == set()
    assert sorted((op['action'], op['local_dir'], op['source_path']) for op in plan) == [
        ('cpf', '', 'profile_info.txt'),
        ('cpf', 'profile_B', 'config.txt'),
        ('cpf', 'profile_B', 'key1.txt'),
    ]


# ---------------------------------------------------------------- end to end


def _load_save(tmp_path: Path, tree: str) -> tuple[CasePaths, frozenset[str]]:
    """Copy fixture ``tree`` as the device, load it, save the model as the backup."""
    paths = CasePaths(device=tmp_path / 'device', backup=tmp_path / 'backup')
    shutil.copytree(TREES / tree, paths.device)
    loaded = profile_store.load_tree(str(paths.device), is_dir_for_dp24=True)
    service_save(loaded.profiles, str(paths.backup), DP_MODEL_DUCKYPAD_PRO, make_setting(loaded.user_header or ()))
    return paths, loaded.report.protected_paths


def _protected_snapshot(root: Path, protected: frozenset[str]) -> dict[str, str]:
    tree = snapshot_tree(root)
    return {k: v for k, v in tree.items() if any(k == p or k.startswith(p + '/') for p in protected)}


@pytest.mark.parametrize('tree', E2E_TREES)
def test_e2e_plan_never_deletes_protected(tree: str, tmp_path: Path) -> None:
    paths, protected = _load_save(tmp_path, tree)
    assert protected
    unprotected = _deleted(_plan(paths))
    # Before the fix the sync deleted protected paths in every one of these trees.
    assert unprotected & protected
    plan = _plan(paths, protected)
    assert not any(sync_plan.is_protected(path, protected) for path in _deleted(plan))
    assert_golden(f'protected/plan/{tree}', {'protected': sorted(protected), 'ops': canonical_ops(plan)})


@pytest.mark.parametrize('connection', ['usbmsc', 'local_dir'])
@pytest.mark.parametrize('tree', E2E_TREES)
def test_e2e_msc_and_local_sync_keep_protected(tree: str, connection: str, tmp_path: Path) -> None:
    paths, protected = _load_save(tmp_path, tree)
    before = _protected_snapshot(paths.device, protected)
    dp = hid_common.dp_type()
    dp.connection_type = getattr(dp, connection)
    file_sync.duckypad_file_sync(str(paths.device), str(paths.backup), dp, protected=protected)
    assert _protected_snapshot(paths.device, protected) == before
    # The model's files were written: the device loads back to the backup's model.
    device_model = model_snapshot(*_reload(paths.device), paths.device)
    backup_model = model_snapshot(*_reload(paths.backup), paths.backup)
    assert device_model == backup_model
    assert_golden(f'protected/after_sync/{tree}', snapshot_tree(paths.device))


def _reload(root: Path) -> tuple[list[duck_objs.dp_profile], duck_objs.dp_global_settings]:
    loaded = profile_store.load_tree(str(root), is_dir_for_dp24=True)
    setting = make_setting(loaded.user_header or ())
    return loaded.profiles, setting


def test_refresh_hid_mirror_keeps_protected_paths(tmp_path: Path) -> None:
    mirror = _write(
        tmp_path / 'hid_dump',
        {**BASE, 'profile_A/key3.txt': b'orphan', 'profile_Old/key1.txt': b'old', 'profile_B/x.txt': b'mine'},
    )
    backup = _write(tmp_path / 'backup', {**BASE, 'profile_B/config.txt': b'z1 b\n', 'profile_B/x.txt': b'model'})
    protected = frozenset({'profile_A/key3.txt', 'profile_Old', 'profile_B', 'gone.txt'})
    file_sync.refresh_hid_mirror(str(mirror), str(backup), protected)
    files = {p.relative_to(mirror).as_posix(): p.read_bytes() for p in mirror.rglob('*') if p.is_file()}
    assert files == {
        **BASE,
        'profile_A/key3.txt': b'orphan',
        'profile_Old/key1.txt': b'old',
        'profile_B/config.txt': b'z1 b\n',
        'profile_B/x.txt': b'model',
    }
    assert sorted(p.name for p in tmp_path.iterdir()) == ['backup', 'hid_dump']


def test_refresh_hid_mirror_without_protected_is_a_copy(tmp_path: Path) -> None:
    mirror = _write(tmp_path / 'hid_dump', {'old.txt': b'x'})
    backup = _write(tmp_path / 'backup', BASE)
    file_sync.refresh_hid_mirror(str(mirror), str(backup))
    assert snapshot_tree(mirror) == snapshot_tree(backup)


# ---------------------------------------------------------------- released after a save

ORPHAN_DEVICE = {
    **BASE,
    'profile_A/key3.txt': b'STRING orphan\n',
    'profile_A/key3-release.txt': b'STRING orphan release\n',
}


def _set_key3(profiles: list[duck_objs.dp_profile], script: str | None) -> None:
    profile = profiles[0]
    if script is None:
        profile.keylist[2] = None
        return
    key = duck_objs.dp_key()
    key.index = 2
    key.name = 'mine'
    key.script = script
    profile.keylist[2] = key


def _save_sync(profiles: list[duck_objs.dp_profile], device: Path, backup: Path, protected: frozenset[str]) -> None:
    service_save(profiles, str(backup), DP_MODEL_DUCKYPAD_PRO, make_setting())
    dp = hid_common.dp_type()
    dp.connection_type = dp.usbmsc
    file_sync.duckypad_file_sync(str(device), str(backup), dp, protected=protected)


def test_file_the_model_wrote_over_is_released_after_the_save(tmp_path: Path) -> None:
    """A key added in a slot with an orphan file, saved, then removed again: its files go.

    The first save wrote the model's key3.txt over the orphan, so the orphan is
    gone already; keeping the path protected would keep a key the user removed.
    The orphan release file the model never wrote stays protected.
    """
    device = _write(tmp_path / 'device', ORPHAN_DEVICE)
    loaded = profile_store.load_tree(str(device), is_dir_for_dp24=True)
    assert loaded.report.protected_paths == {'profile_A/key3.txt', 'profile_A/key3-release.txt'}
    _set_key3(loaded.profiles, 'STRING mine\n')
    _save_sync(loaded.profiles, device, tmp_path / 'b1', loaded.report.protected_paths)
    assert (device / 'profile_A/key3.txt').read_bytes() == b'STRING mine\n'
    after_save = loaded.report.released_by(str(tmp_path / 'b1'))
    assert after_save.protected_paths == {'profile_A/key3-release.txt'}
    assert after_save.lost_lines == loaded.report.lost_lines
    _set_key3(loaded.profiles, None)
    _save_sync(loaded.profiles, device, tmp_path / 'b2', after_save.protected_paths)
    assert not (device / 'profile_A/key3.txt').exists()
    assert not (device / 'profile_A/key3.dsb').exists()
    assert (device / 'profile_A/key3-release.txt').read_bytes() == b'STRING orphan release\n'


def test_protected_folder_is_not_released_by_a_model_folder_of_that_name(tmp_path: Path) -> None:
    """Only files are released: an unlisted folder keeps its unread files even when the model writes into it."""
    backup = _write(tmp_path / 'backup', {'profile_B/key1.txt': b'new'})
    report = load_report.LoadReport(
        skipped=(
            load_report.SkippedPath('profile_B', load_report.SkipReason.UNLISTED_PROFILE),
            load_report.SkippedPath('key9.txt', load_report.SkipReason.UNRECOGNIZED),
        )
    )
    assert report.released_by(str(backup)) == report


def _failing_key1_read(real_read_text: Callable[[str | Path], str]) -> Callable[[str | Path], str]:
    """``read_text`` that cannot read any ``key1.txt``, like a file the user may not read."""

    def read_text(path: str | Path) -> str:
        if Path(path).name == 'key1.txt':
            raise PermissionError(13, 'Permission denied', str(path))
        return real_read_text(path)

    return read_text


@pytest.mark.parametrize('connection', ['usbmsc', 'local_dir'])
def test_unreadable_key_file_survives_save_and_sync(
    connection: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """B57 fixed: a key file the load cannot read is not overwritten with an empty script on Save."""
    device = _write(
        tmp_path / 'device',
        {
            'profile_info.txt': b'1 P\n',
            'profile_P/config.txt': b'z1 A\nz2 B\n',
            'profile_P/key1.txt': b'STRING secret\n',
            'profile_P/key1.dsb': b'\x01\x02',
            'profile_P/key2.txt': b'STRING b\n',
        },
    )
    monkeypatch.setattr(duck_objs, 'read_text', _failing_key1_read(duck_objs.read_text))
    loaded = profile_store.load_tree(str(device), is_dir_for_dp24=True)
    monkeypatch.undo()
    backup = tmp_path / 'backup'
    service_save(loaded.profiles, str(backup), DP_MODEL_DUCKYPAD_PRO, make_setting(loaded.user_header or ()))
    assert not (backup / 'profile_P' / 'key1.txt').exists()
    dp = hid_common.dp_type()
    dp.connection_type = getattr(dp, connection)
    file_sync.duckypad_file_sync(str(device), str(backup), dp, protected=loaded.report.protected_paths)
    assert (device / 'profile_P' / 'key1.txt').read_bytes() == b'STRING secret\n'
    assert (device / 'profile_P' / 'key1.dsb').read_bytes() == b'\x01\x02'
    assert (device / 'profile_P' / 'key2.txt').read_bytes() == b'STRING b\n'
