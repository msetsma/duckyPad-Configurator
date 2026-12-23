"""Characterization: what file_sync.duckypad_file_sync does to the trees for each fixture case.

MSC path (usbmsc and local_dir run the same code): the golden
goldens/after_sync/<case>.json records both trees after the sync, as sha256 per
file. The backup tree is recorded too because B14 makes the sync delete
state_dpp.sps inside the *backup* folder instead of the device.

HID path: file_sync.duckypad_file_sync_hid is mocked, or run against a fake
hid.device with do_hid_fileop recorded (goldens/hid/<case>.json).
"""

from pathlib import Path

import pytest

from dpconfig.adapters import hid_find, hid_op, sync_exec, sync_scan
from dpconfig.domain import device_model
from dpconfig.domain.domain_errors import DeviceError, NameTakenError
from dpconfig.domain.file_op import DpFileOp
from dpconfig.service_layer import file_sync
from sync.sync_helpers import CASES, CasePaths, assert_golden, canonical_ops, copy_case, serialize_op, snapshot_tree


PLAN_ERROR_CASES = {'file_vs_dir_clash'}
EXEC_ERROR_CASES = {'new_profile_with_subfolder'}
OK_CASES = [c for c in CASES if c not in PLAN_ERROR_CASES | EXEC_ERROR_CASES]
HID_CASES = ['added_profile', 'identical', 'state_sps', 'whitelist_filter']
FAKE_HID_PATH = b'fake-hid-path'


def _make_dp(connection: str) -> device_model.DuckyPadDevice:
    dp = device_model.DuckyPadDevice()
    dp.connection_type = getattr(dp, connection)
    dp.info_dict = {'hid_path': FAKE_HID_PATH}
    return dp


def _sync(paths: CasePaths, connection: str) -> None:
    file_sync.duckypad_file_sync(str(paths.device), str(paths.backup), _make_dp(connection))


@pytest.mark.parametrize('connection', ['usbmsc', 'local_dir'])
@pytest.mark.parametrize('case', OK_CASES)
def test_msc_sync_result_matches_golden(case: str, connection: str, tmp_path: Path) -> None:
    paths = copy_case(case, tmp_path)
    _sync(paths, connection)
    golden = {'device': snapshot_tree(paths.device), 'backup': snapshot_tree(paths.backup)}
    assert_golden(f'after_sync/{case}', golden)


@pytest.mark.parametrize('case', OK_CASES)
def test_msc_sync_is_idempotent_for_whitelisted_files(case: str, tmp_path: Path) -> None:
    """A second sync of the result plans only state_dpp.sps deletes, or nothing."""
    paths = copy_case(case, tmp_path)
    _sync(paths, 'usbmsc')
    ops = sync_scan.get_file_sync_ops(str(paths.device), str(paths.backup))
    leftovers = {(op.action, op.source_path) for op in ops}
    assert leftovers <= {('rmf', 'state_dpp.sps')}


@pytest.mark.parametrize('connection', ['usbmsc', 'local_dir'])
def test_msc_sync_skips_subfolder_of_a_new_profile(connection: str, tmp_path: Path) -> None:
    """New profile folder with a subfolder: its files are copied, the subfolder is skipped.

    B36 (fixed in step 5): the plan used to emit a ``cpf`` of the subfolder,
    which raised (IsADirectoryError on POSIX, PermissionError on Windows) part-way.
    """
    paths = copy_case('new_profile_with_subfolder', tmp_path)
    _sync(paths, connection)
    gamma = sorted(p.relative_to(paths.device).as_posix() for p in (paths.device / 'profile_Gamma').rglob('*'))
    assert gamma == ['profile_Gamma/config.txt']


@pytest.mark.parametrize('connection', ['usbmsc', 'local_dir'])
def test_msc_sync_reports_each_op_before_it_runs(connection: str, tmp_path: Path) -> None:
    """Step 8.6: the same ``Saving: <path>`` line per op as the HID sync."""
    paths = copy_case('added_profile', tmp_path)
    plan = file_sync.plan_sync(str(paths.device), str(paths.backup))
    before = snapshot_tree(paths.device)
    texts: list[str] = []

    def progress(text: str) -> None:
        if not texts:
            assert snapshot_tree(paths.device) == before
        texts.append(text)

    file_sync.apply_sync(plan, _make_dp(connection), progress)
    assert texts == [f'Saving: {op.source_path}' for op in plan.ops]
    assert len(texts) > 1


def test_msc_sync_file_vs_dir_raises_without_changes(tmp_path: Path) -> None:
    paths = copy_case('file_vs_dir_clash', tmp_path)
    before = snapshot_tree(paths.device)
    with pytest.raises(NameTakenError):
        _sync(paths, 'usbmsc')
    assert snapshot_tree(paths.device) == before


@pytest.mark.parametrize('case', ['identical', 'changed_file'])
def test_hidmsg_sends_the_plan_over_hid(case: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A HID sync sends the planner's ops (B4: with the protected paths, none here) and no device is opened when empty.

    Since the delete-confirm guardrail, ``duckypad_file_sync`` is ``plan_sync``
    then ``apply_sync``; the HID branch no longer goes through
    ``duckypad_file_sync_hid`` but calls the same executor the same way.
    """
    paths = copy_case(case, tmp_path)
    calls: list[tuple[object, ...]] = []
    monkeypatch.setattr(sync_exec, 'apply_ops_hid', lambda *args: calls.append(args))
    monkeypatch.setattr(hid_find, 'find_connected_path', lambda connected, *args: connected['hid_path'])
    expected = sync_scan.get_file_sync_ops(str(paths.device), str(paths.backup), frozenset())
    before = (snapshot_tree(paths.device), snapshot_tree(paths.backup))
    progress = [].append
    file_sync.duckypad_file_sync(str(paths.device), str(paths.backup), _make_dp('hidmsg'), progress)
    if expected:
        assert len(calls) == 1
        hid_path, ops, sent_progress = calls[0]
        assert (hid_path, sent_progress) == (FAKE_HID_PATH, progress)
        assert isinstance(ops, tuple)
        assert [str(op) for op in ops] == [str(op) for op in expected]
    else:
        assert calls == []
    assert (snapshot_tree(paths.device), snapshot_tree(paths.backup)) == before


@pytest.mark.parametrize('case', ['identical', 'changed_file'])
def test_b93_a_hid_sync_without_device_info_is_a_device_error(case: str, tmp_path: Path) -> None:
    """B93 (fixed): it failed with ``'NoneType' object is not subscriptable``."""
    paths = copy_case(case, tmp_path)
    dp = _make_dp('hidmsg')
    dp.info_dict = None
    with pytest.raises(DeviceError, match='No duckyPad is connected'):
        file_sync.duckypad_file_sync(str(paths.device), str(paths.backup), dp)


class _FakeHidDevice:
    """Stands in for hid.device(); records lifecycle calls."""

    def __init__(self, log: list[str]) -> None:
        self._log = log

    def open_path(self, path: bytes) -> None:
        self._log.append(f'open_path:{path.decode()}')

    def close(self) -> None:
        self._log.append('close')


@pytest.mark.parametrize('case', HID_CASES)
def test_hid_sync_ops_match_golden(case: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Ops file_sync.duckypad_file_sync_hid sends, with the device path make_hid_file_path builds.

    hid_path joins local_dir and source_path, so on HID the B14 state_dpp.sps delete
    reaches the device. Separators are normalized to '/' in the golden; on Windows
    the real path string holds a backslash for nested source paths.
    """
    paths = copy_case(case, tmp_path)
    log: list[str] = []
    sent: list[dict[str, object]] = []

    def record_op(op: DpFileOp, hid_obj: object, on_open: object) -> None:
        del hid_obj, on_open
        entry = serialize_op(op, paths)
        entry['hid_path'] = paths.rel(hid_op.make_hid_file_path(op))
        sent.append(entry)

    monkeypatch.setattr(hid_op.hid, 'device', lambda: _FakeHidDevice(log))
    monkeypatch.setattr(hid_op, 'do_hid_fileop', record_op)
    monkeypatch.setattr(hid_find, 'find_connected_path', lambda connected, *args: connected['hid_path'])
    file_sync.duckypad_file_sync(str(paths.device), str(paths.backup), _make_dp('hidmsg'))
    assert_golden(f'hid/{case}', {'device_calls': log, 'ops': canonical_ops(sent)})
