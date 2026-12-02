"""B114 on a Pro drive or a local folder: a Save stopped at any op loads no half-written new profile."""

import shutil
from collections.abc import Sequence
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


def _files(root: Path, prefix: str) -> dict[str, bytes]:
    return {path: content for path, content in read_tree(root).items() if path.startswith(prefix)}
