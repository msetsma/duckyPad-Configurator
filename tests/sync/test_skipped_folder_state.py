"""B149: a profile saved into a folder that the load skipped loses the folder's old ``state_dpp.sps``, and nothing else."""

import shutil
from pathlib import Path

import pytest

from dpconfig.adapters import sync_exec, sync_scan
from dpconfig.domain.file_op import DpFileOp, FileAction
from dpconfig.domain.sync_plan import STATE_SPS_NAME
from dpconfig.service_layer import stale_key_files
from sync.abort_cases import INFO, read_tree, write_tree


A = {'profile_A/config.txt': b'z1 a\n', 'profile_A/state_dpp.sps': b'state of A'}
OTHERS = {
    'key1-release.txt': b'old release',
    'keynotes.txt': b'notes',
    'notes.md': b'keep',
    'sub/state_dpp.sps': b'not the firmware',
}
NEW = {
    INFO: b'1 A\n2 N\n',
    'profile_A/config.txt': b'z1 a\n',
    'profile_N/config.txt': b'z1 n\n',
    'profile_N/key1.txt': b'STRING new',
    'profile_N/key1.dsb': b'new',
}


def _device(root: Path, folder: str) -> Path:
    old = {'config.txt': b'z9 x\n', 'key1.txt': b'STRING old', STATE_SPS_NAME: b'old state', **OTHERS}
    return write_tree(root, {INFO: b'1 A\n', **A, **{f'{folder}/{name}': content for name, content in old.items()}})


def _is_one_folder(device: Path, folder: str) -> bool:
    other = device / 'profile_N'
    return other.is_dir() and other.samefile(device / folder)


@pytest.mark.parametrize('folder', ['profile_N', 'profile_n', 'PROFILE_N'])
@pytest.mark.parametrize('release_old', [False, True], ids=['keep_old_keys', 'delete_old_keys'])
def test_state_file_goes_before_the_first_change_in_the_folder(tmp_path: Path, folder: str, release_old: bool) -> None:
    """Stopped at every op, then saved again: the state file never outlives a write into its folder."""
    backup = write_tree(tmp_path / 'backup', NEW)
    device = tmp_path / 'device'

    def plan() -> list[DpFileOp]:
        protected = frozenset({folder})
        if release_old:
            stale = [item.path for item in stale_key_files.find_stale(protected, str(device), str(backup))]
            protected = stale_key_files.release(protected, stale, str(device))
        return sync_scan.get_file_sync_ops(str(device), str(backup), protected)

    for index in range(100):
        shutil.rmtree(device, ignore_errors=True)
        _device(device, folder)
        before = read_tree(device / folder)
        ops = plan()
        copies = [Path(op.device_path).name for op in ops if op.action == FileAction.COPY_FILE]
        assert copies[-1] == INFO  # B114: the folder is complete before it is listed.
        sync_exec.apply_ops_msc(ops[:index])
        now = read_tree(device / folder)
        if STATE_SPS_NAME in now:
            assert now == before
        sync_exec.apply_ops_msc(plan())
        if folder == 'profile_N' or _is_one_folder(device, folder):
            kept = {name: content for name, content in OTHERS.items() if not (release_old and 'release' in name)}
            written = {path.removeprefix('profile_N/'): c for path, c in NEW.items() if path.startswith('profile_N/')}
            assert read_tree(device / folder) == {**kept, **written}
        assert (device / 'profile_A' / STATE_SPS_NAME).read_bytes() == b'state of A'
        if index == len(ops):
            return
    pytest.fail('the plan never ended')


def test_state_file_of_a_skipped_folder_the_model_lacks_stays(tmp_path: Path) -> None:
    device = _device(tmp_path / 'device', 'profile_N')
    before = read_tree(device)
    backup = write_tree(tmp_path / 'backup', {INFO: b'1 A\n', 'profile_A/config.txt': b'z1 a\n'})
    sync_exec.apply_ops_msc(sync_scan.get_file_sync_ops(str(device), str(backup), frozenset({'profile_N'})))
    assert read_tree(device) == before
