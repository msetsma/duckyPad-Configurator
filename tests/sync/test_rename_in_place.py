"""B118 and B120 on a Pro drive or a local folder: a profile folder under another spelling is updated in place."""

import shutil
import sys
from pathlib import Path

import pytest

from dpconfig.adapters import profile_store, sync_exec
from dpconfig.adapters.load_report import LoadReport, SkippedPath, SkipReason
from dpconfig.domain.duck_objs import dp_global_settings, dp_profile
from dpconfig.domain.file_op import FileAction
from dpconfig.domain.save_scope import make_save_scope
from dpconfig.domain.sync_plan import DirDiff, pair_renamed_dirs, renamed_dirs, respell_path
from dpconfig.service_layer import file_sync, profile_delete_confirm, stale_key_files
from dpconfig.service_layer.load_notice import SkippedOnLoad
from sync.abort_cases import INFO, read_tree, write_tree


HAS_TRAILING_DOTS = pytest.mark.skipif(sys.platform == 'win32', reason='Windows drops a dot at the end of a name')
SPELLINGS = [('work', 'Work'), pytest.param('Work.', 'Work', marks=HAS_TRAILING_DOTS)]


def _trees(old: str, new: str) -> tuple[dict[str, bytes], dict[str, bytes]]:
    return (
        {
            INFO: f'1 {old}\n'.encode(),
            f'profile_{old}/config.txt': b'z1 a\nz2 b\n',
            f'profile_{old}/key1.txt': b'STRING a',
            f'profile_{old}/key2.txt': b'STRING b',
        },
        {
            INFO: f'1 {new}\n'.encode(),
            f'profile_{new}/config.txt': b'z1 a\nz3 c\n',
            f'profile_{new}/key1.txt': b'STRING changed',
            f'profile_{new}/key3.txt': b'STRING c',
        },
    )


def _stop_at(device: Path, backup: Path, index: int, *, half_file: bool) -> None:
    """Run the ops before ``index``; with ``half_file`` the copy at ``index`` writes half of its file."""
    ops = file_sync.plan_sync(str(device), str(backup)).ops
    sync_exec.apply_ops_msc(ops[:index])
    if half_file and index < len(ops) and ops[index].action == FileAction.COPY_FILE:
        op = ops[index]
        data = (Path(op.source_parent) / op.source_path).read_bytes()
        (Path(op.device_parent) / op.device_path).write_bytes(data[: len(data) // 2])


@pytest.mark.parametrize('half_file', [False, True], ids=['between_ops', 'inside_a_copy'])
@pytest.mark.parametrize(('old_name', 'new_name'), SPELLINGS)
def test_save_stopped_at_any_op(old_name: str, new_name: str, half_file: bool, tmp_path: Path) -> None:
    old, new = _trees(old_name, new_name)
    backup, device = write_tree(tmp_path / 'backup', new), tmp_path / 'device'
    op_count = len(file_sync.plan_sync(str(write_tree(device, old)), str(backup)).ops)
    for index in range(op_count + 1):
        shutil.rmtree(device)
        _stop_at(write_tree(device, old), backup, index, half_file=half_file)
        if (device / INFO).read_bytes() in {old[INFO], new[INFO]}:
            tree = profile_store.load_tree(str(device), is_dir_for_dp24=True)
            assert [p.name for p in tree.profiles] in [[old_name], [new_name]]
            assert SkipReason.UNLISTED_PROFILE not in {item.reason for item in tree.report.skipped}
            assert (Path(str(tree.profiles[0].path)) / 'key1.txt').read_bytes() in {
                b'STRING a',
                b'STRING changed',
                b'STRING ',
            }
        sync_exec.apply_ops_msc(file_sync.plan_sync(str(device), str(backup)).ops)
        assert read_tree(device) == new


def test_protected_file_follows_the_renamed_folder(tmp_path: Path) -> None:
    """B4: after the rename the load's paths have the old name; the next plan and the report still keep the file."""
    old, new = _trees('work', 'Work')
    orphan = 'profile_work/key9.txt'
    device, backup = write_tree(tmp_path / 'device', old | {orphan: b'x'}), write_tree(tmp_path / 'backup', new)
    protected = frozenset({orphan})
    sync_exec.apply_ops_msc(file_sync.plan_sync(str(device), str(backup), protected).ops)
    assert read_tree(device) == new | {'profile_Work/key9.txt': b'x'}
    assert file_sync.plan_sync(str(device), str(backup), protected).ops == ()
    skipped = SkippedOnLoad()
    paths = (orphan, 'profile_work/key3.txt', 'profile_work/key4.txt', 'profile_other')
    skipped.loaded(LoadReport(skipped=tuple(SkippedPath(path, SkipReason.KEY_NOT_LOADED) for path in paths)))
    skipped.keep({orphan})
    skipped.synced(str(backup), {'profile_work/key4.txt'}, {'profile_work': 'profile_Work'})
    assert skipped.report.protected_paths == {'profile_Work/key9.txt', 'profile_other'}
    assert skipped.kept == {'profile_Work/key9.txt'}


def test_file_of_a_removed_profile_does_not_follow_another_profile(tmp_path: Path) -> None:
    """B4: ``work`` was removed, not renamed, so its kept file stays ``profile_work``'s (a case-sensitive folder)."""
    backup = write_tree(tmp_path / 'backup', {'profile_Work/config.txt': b'z1 a\n'})
    skipped = SkippedOnLoad()
    skipped.loaded(LoadReport(skipped=(SkippedPath('profile_work/key9.txt', SkipReason.KEY_NOT_LOADED),)))
    skipped.synced(str(backup))
    assert skipped.report.protected_paths == {'profile_work/key9.txt'}


def test_unloaded_folder_that_a_save_renamed_stays_protected(tmp_path: Path) -> None:
    """B4: after a Yes to the old-key-files question the plan may rename the folder; its other files are kept."""
    device = write_tree(
        tmp_path / 'device', {INFO: b'1 A\n', 'profile_work/key3.dsb': b'x', 'profile_work/key3_old.txt': b'x'}
    )
    backup = write_tree(tmp_path / 'backup', {INFO: b'1 Work\n', 'profile_Work/config.txt': b'z1 a\n'})
    skipped = SkippedOnLoad()
    skipped.loaded(LoadReport(skipped=(SkippedPath('profile_work', SkipReason.UNLISTED_PROFILE),)))
    deleting = {'profile_work/key3.dsb'}
    released = stale_key_files.release(skipped.report.protected_paths, deleting, str(device))
    plan = file_sync.plan_sync(str(device), str(backup), released)
    sync_exec.apply_ops_msc(plan.ops)
    skipped.synced(str(backup), deleting, renamed_dirs(plan.ops))
    assert skipped.report.protected_paths == {'profile_Work'}
    assert file_sync.plan_sync(str(device), str(backup), skipped.report.protected_paths).ops == ()
    without = write_tree(tmp_path / 'without', {INFO: b'1 A\n'})
    sync_exec.apply_ops_msc(file_sync.plan_sync(str(device), str(without), skipped.report.protected_paths).ops)
    assert (device / 'profile_Work' / 'key3_old.txt').is_file()


def test_rename_in_case_asks_no_delete_question(tmp_path: Path) -> None:
    old, new = _trees('work', 'Work')
    device, backup = write_tree(tmp_path / 'device', old), write_tree(tmp_path / 'backup', new)
    plan = file_sync.plan_sync(str(device), str(backup))
    assert not profile_delete_confirm.profile_changes(plan.ops, plan.model_root).needs_confirm


def test_old_key_file_in_a_renamed_folder_is_still_asked_about(tmp_path: Path) -> None:
    old, new = _trees('work', 'Work')
    stale = 'profile_work/key3-release.dsb'
    device, backup = write_tree(tmp_path / 'device', old | {stale: b'x'}), write_tree(tmp_path / 'backup', new)
    found = stale_key_files.find_stale(frozenset({stale}), str(device), str(backup))
    assert [item.path for item in found] == [stale]


def test_unloaded_folder_is_the_models_only_when_the_device_joins_the_names(tmp_path: Path) -> None:
    """On a case-sensitive local folder ``profile_work`` is another folder: Save must not ask to delete in it."""
    device = write_tree(tmp_path / 'device', {'profile_work/key3.dsb': b'x'})
    backup = write_tree(tmp_path / 'backup', {'profile_Work/key1.dsb': b'x'})
    found = stale_key_files.find_stale(frozenset({'profile_work'}), str(device), str(backup))
    assert bool(found) is (device / 'profile_Work').is_dir()


def test_folder_that_cannot_be_renamed_keeps_its_name(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The load and the firmware find it under both; a folder that is gone (drive unplugged) stops the Save."""
    old, new = _trees('work', 'Work')
    device, backup = write_tree(tmp_path / 'device', old), write_tree(tmp_path / 'backup', new)
    ops = file_sync.plan_sync(str(device), str(backup)).ops

    def refuse(self: Path, target: Path) -> Path:
        raise PermissionError(13, f'in use, not {target.name}', str(self))

    monkeypatch.setattr(Path, 'rename', refuse)
    sync_exec.apply_ops_msc(ops)
    assert 'keeps its name' in caplog.text
    assert [p.name for p in profile_store.load_tree(str(device), is_dir_for_dp24=True).profiles] == ['Work']
    assert [op.action for op in file_sync.plan_sync(str(device), str(backup)).ops] == [FileAction.RENAME_DIR]
    shutil.rmtree(device)
    with pytest.raises(PermissionError):
        sync_exec.apply_ops_msc(ops[-1:])


def _top(create: tuple[str, ...], delete: tuple[str, ...]) -> DirDiff:
    return DirDiff(
        orig_path='device',
        new_path='backup',
        files_to_add=(),
        files_to_delete=(),
        dirs_to_create=create,
        dirs_to_delete=delete,
        dir_in_both_not_checked=('profile_A',),
    )


def test_pairs_only_spellings_that_every_fat_card_joins() -> None:
    top = _top(('profile_Work', 'profile_é', 'profile_New'), ('profile_WORK. .', 'profile_work', 'profile_É'))
    paired, renamed = pair_renamed_dirs(top, frozenset())
    assert renamed == {'profile_WORK. .': 'profile_Work'}
    assert paired.dirs_to_create == ('profile_é', 'profile_New')
    assert paired.dirs_to_delete == ('profile_work', 'profile_É')
    assert paired.dir_in_both_not_checked == ('profile_A', 'profile_WORK. .')


def test_folder_the_load_skipped_is_not_paired() -> None:
    """B4: on a case-sensitive file system it is another folder, which nobody has seen."""
    top = _top(('profile_Work',), ('profile_work',))
    assert pair_renamed_dirs(top, frozenset({'profile_work'})) == (top, {})


def test_respell_path() -> None:
    names = ['profile_Work', 'profile_a', 'profile_A']
    assert respell_path('profile_work./key1.txt', names) == 'profile_Work/key1.txt'
    assert respell_path('profile_work', names) == 'profile_Work'
    assert respell_path('profile_b', names) == 'profile_b'
    assert respell_path('profile_A./key1.txt', names) == 'profile_A./key1.txt'
    assert respell_path('profile_a/key1.txt', names) == 'profile_a/key1.txt'


def test_linked_file_check_sees_the_model_folder_under_another_spelling() -> None:
    """B110: Save writes ``config.txt`` into ``profile_WORK.``, also where the load skipped that file."""
    profile = dp_profile()
    profile.name = 'Work'
    path = 'profile_WORK./config.txt'
    assert make_save_scope([profile], dp_global_settings(), 24, frozenset({path})).may_touch(path)
