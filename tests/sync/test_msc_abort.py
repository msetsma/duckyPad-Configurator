"""B114 on a Pro drive or a local folder: a Save stopped at any op loads no half-written new profile."""

import shutil
from collections.abc import Iterator, Sequence
from pathlib import Path

import pytest

from dpconfig.adapters import profile_store, sync_exec, sync_scan
from dpconfig.adapters.load_report import SkipReason
from dpconfig.domain.file_op import DpFileOp, FileAction
from sync.abort_cases import CASES, INFO, assert_whole_profiles, read_tree, write_tree


def _stop_at(ops: Sequence[DpFileOp], index: int, *, half_file: bool) -> Path | None:
    """Run the ops before ``index``; with ``half_file`` the copy at ``index`` writes half of its file."""
    sync_exec.apply_ops_msc(ops[:index])
    if not half_file or index == len(ops) or ops[index].action != FileAction.COPY_FILE:
        return None
    op = ops[index]
    target = Path(op.device_parent) / op.device_path
    data = (Path(op.source_parent) / op.source_path).read_bytes()
    target.write_bytes(data[: len(data) // 2])
    return target


@pytest.mark.parametrize('half_file', [False, True], ids=['between_ops', 'inside_a_copy'])
@pytest.mark.parametrize('case', CASES)
def test_save_stopped_at_any_op(case: str, half_file: bool, tmp_path: Path) -> None:
    old, new = CASES[case]
    backup = write_tree(tmp_path / 'backup', new)
    device = tmp_path / 'device'
    op_count = len(sync_scan.get_file_sync_ops(str(write_tree(device, old)), str(backup)))
    for index in range(op_count + 1):
        shutil.rmtree(device)
        ops = sync_scan.get_file_sync_ops(str(write_tree(device, old)), str(backup))
        torn = _stop_at(ops, index, half_file=half_file)
        tree = profile_store.load_tree(str(device), is_dir_for_dp24=True)
        if torn != device / INFO:
            loaded = {str(p.name): _files(device, f'profile_{p.name}/') for p in tree.profiles}
            assert_whole_profiles(case, (device / INFO).read_bytes(), loaded)
        unlisted = {p.path for p in tree.report.skipped if p.reason is SkipReason.UNLISTED_PROFILE}
        on_card = {p.name for p in device.iterdir() if p.is_dir()}
        assert on_card - unlisted == {f'profile_{p.name}' for p in tree.profiles}
        # The same edits made again after that load: the Save ends with every new file on the device.
        again = sync_scan.get_file_sync_ops(str(device), str(backup), tree.report.protected_paths)
        sync_exec.apply_ops_msc(again)
        assert new.items() <= read_tree(device).items()


def _stopped_again(device: Path, backup: Path, connect: bool) -> Iterator[None]:
    """Stop a second Save, from this state of ``device``, at every op and inside every copy."""
    before = device.with_name('between_saves')
    shutil.copytree(device, before)
    report = profile_store.load_tree(str(device), is_dir_for_dp24=True).report
    protected = report.protected_paths if connect else frozenset()
    ops = sync_scan.get_file_sync_ops(str(device), str(backup), protected)
    for index in range(len(ops) + 1):
        for half_file in (False, True):
            _stop_at(ops, index, half_file=half_file)
            yield
            shutil.rmtree(device)
            shutil.copytree(before, device)
    shutil.rmtree(before)


@pytest.mark.parametrize('connect', [False, True], ids=['second_save_at_once', 'connect_between'])
@pytest.mark.parametrize('half_file', [False, True], ids=['between_ops', 'inside_a_copy'])
@pytest.mark.parametrize('case', CASES)
def test_second_save_stopped_too(case: str, half_file: bool, connect: bool, tmp_path: Path) -> None:
    """The folder of the first Save is on both sides then; it still counts as new until it is listed."""
    old, new = CASES[case]
    backup = write_tree(tmp_path / 'backup', new)
    device = write_tree(tmp_path / 'device', old)
    op_count = len(sync_scan.get_file_sync_ops(str(device), str(backup)))
    for index in range(op_count):
        shutil.rmtree(device)
        ops = sync_scan.get_file_sync_ops(str(write_tree(device, old)), str(backup))
        _stop_at(ops, index, half_file=half_file)
        for _ in _stopped_again(device, backup, connect):
            info = (device / INFO).read_bytes()
            if info not in {old[INFO], new[INFO]}:
                continue  # One of the two Saves stopped inside profile_info.txt.
            tree = profile_store.load_tree(str(device), is_dir_for_dp24=True)
            assert_whole_profiles(
                case, info, {str(p.name): _files(device, f'profile_{p.name}/') for p in tree.profiles}
            )


def _files(root: Path, prefix: str) -> dict[str, bytes]:
    return {path: content for path, content in read_tree(root).items() if path.startswith(prefix)}
