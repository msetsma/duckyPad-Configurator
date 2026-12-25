"""B114 on a Pro drive or a local folder: a Save stopped at any op loads no half-written new profile."""

from collections.abc import Iterator, Sequence
from pathlib import Path

import pytest

from dpconfig.adapters import profile_store, sync_exec, sync_scan, text_io
from dpconfig.adapters.load_report import SkipReason
from dpconfig.domain.file_op import DpFileOp, FileAction
from dpconfig.domain.sync_plan import op_rel_path
from sync.abort_cases import CASES, INFO, assert_whole_profiles, read_tree, reset_tree, write_tree


pytestmark = pytest.mark.slow


def _stops(ops: Sequence[DpFileOp], *, half_file: bool) -> list[int]:
    """Every op to stop at; with ``half_file`` only the copies, as any other op stops the same way as without."""
    if half_file:
        return [index for index, op in enumerate(ops) if op.action == FileAction.COPY_FILE]
    return list(range(len(ops) + 1))


def _stop_at(ops: Sequence[DpFileOp], index: int, *, half_file: bool) -> Path | None:
    """Run the ops before ``index``; with ``half_file`` the copy at ``index`` writes half of its file."""
    sync_exec.apply_ops_msc(ops[:index])
    return _tear(ops[index]) if half_file and index < len(ops) else None


def _tear(op: DpFileOp) -> Path | None:
    """Write half of the file that ``op`` copies; None when it copies none."""
    if op.action != FileAction.COPY_FILE:
        return None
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
    all_ops = sync_scan.get_file_sync_ops(str(write_tree(device, old)), str(backup))
    for index in _stops(all_ops, half_file=half_file):
        ops = sync_scan.get_file_sync_ops(str(reset_tree(device, old)), str(backup))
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
    """Stop a second Save, from this state of ``device``, at every op and inside every copy.

    A stop differs from the one before it by one op, so the Save goes on from there: a copy replaces the half file.
    The caller only reads ``device``.
    """
    report = profile_store.load_tree(str(device), is_dir_for_dp24=True).report
    protected = report.protected_paths if connect else frozenset()
    ops = sync_scan.get_file_sync_ops(str(device), str(backup), protected)
    yield
    for op in ops:
        if _tear(op) is not None:
            yield
        sync_exec.apply_ops_msc([op])
        yield


@pytest.mark.parametrize('connect', [False, True], ids=['second_save_at_once', 'connect_between'])
@pytest.mark.parametrize('half_file', [False, True], ids=['between_ops', 'inside_a_copy'])
@pytest.mark.parametrize('case', CASES)
def test_second_save_stopped_too(case: str, half_file: bool, connect: bool, tmp_path: Path) -> None:
    """The folder of the first Save is on both sides then; it still counts as new until it is listed."""
    old, new = CASES[case]
    backup = write_tree(tmp_path / 'backup', new)
    device = write_tree(tmp_path / 'device', old)
    all_ops = sync_scan.get_file_sync_ops(str(device), str(backup))
    for index in _stops(all_ops, half_file=half_file):
        ops = sync_scan.get_file_sync_ops(str(reset_tree(device, old)), str(backup))
        _stop_at(ops, index, half_file=half_file)
        for _ in _stopped_again(device, backup, connect):
            info = (device / INFO).read_bytes()
            if info not in {old[INFO], new[INFO]}:
                continue  # One of the two Saves stopped inside profile_info.txt.
            tree = profile_store.load_tree(str(device), is_dir_for_dp24=True)
            assert_whole_profiles(
                case, info, {str(p.name): _files(device, f'profile_{p.name}/') for p in tree.profiles}
            )


def _copies(ops: Sequence[DpFileOp]) -> list[str]:
    return [op_rel_path(op) for op in ops if op.action == FileAction.COPY_FILE]


def test_profile_list_cut_at_any_byte_is_replaced(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """A list cut inside a character is not UTF-8, and 0x90 (the second byte of one letter here) is no cp1252 byte."""
    monkeypatch.setattr(text_io, 'legacy_encoding', lambda: 'cp1252')
    info = '1 Работа\n2 Атом\n'.encode()
    names = ('profile_Работа', 'profile_Атом')
    new = {INFO: info, **{f'{name}/config.txt': b'z1 b\n' for name in names}}
    backup = write_tree(tmp_path / 'backup', new)
    for length in range(len(info)):
        old = {INFO: info[:length], **{f'{name}/config.txt': b'z1 a\n' for name in names}}
        device = reset_tree(tmp_path / 'device', old)
        ops = sync_scan.get_file_sync_ops(str(device), str(backup))
        assert INFO in _copies(ops)
        sync_exec.apply_ops_msc(ops)
        assert read_tree(device) == new
    assert 'does not decode' in caplog.text


def test_listed_folder_without_a_config_is_written_before_the_list(tmp_path: Path) -> None:
    """No load takes such a folder, so it counts as new although the old list names it."""
    old = {INFO: b'1 A\n2 B\n', 'profile_A/key1.txt': b'STRING a', 'profile_B/config.txt': b'z1 a\n'}
    new = {INFO: b'1 B\n2 A\n', **{f'profile_{n}/config.txt': b'z1 b\n' for n in 'AB'}, 'profile_A/key1.txt': b'x'}
    device, backup = write_tree(tmp_path / 'device', old), write_tree(tmp_path / 'backup', new)
    ops = sync_scan.get_file_sync_ops(str(device), str(backup))
    assert _copies(ops) == ['profile_A/key1.txt', 'profile_A/config.txt', INFO, 'profile_B/config.txt']


def _files(root: Path, prefix: str) -> dict[str, bytes]:
    return {path: content for path, content in read_tree(root).items() if path.startswith(prefix)}
