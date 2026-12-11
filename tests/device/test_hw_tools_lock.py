"""B188: tools/hw/dp_ctl.py and info_probe.py hold the one-core lock around every device call.

Fakes only: a recording lock, a fake scan and a fake ``hid.device``; no pad is opened.
"""

import importlib.util
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

import hid
import pytest

from dpconfig.adapters import hid_common, hid_transport
from dpconfig.entrypoints.common.flash_device import core_lock
from dpconfig.service_layer.flash import OTHER_SESSION_TEXT


_TOOLS = Path(__file__).resolve().parents[2] / 'tools' / 'hw'
PRO_INFO = [4, 0, 0, 3, 3, 5, 24, 0xDE, 0xAD, 0xBE, 0xEF] + [0] * 53


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(f'{name}_under_test', _TOOLS / f'{name}.py')
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


dp_ctl = _load('dp_ctl')
info_probe = _load('info_probe')


@dataclass(frozen=True)
class FakeLock:
    """The one-core lock: ``held_elsewhere`` plays another session holding it; writes to the shared ``log``."""

    held_elsewhere: bool
    log: list[str]

    def try_acquire(self) -> bool:
        self.log.append('lock')
        return not self.held_elsewhere

    def release(self) -> None:
        self.log.append('unlock')


@dataclass(frozen=True)
class FakeDevice:
    """A HID handle that writes each opcode it is sent to ``log``."""

    log: list[str]

    def write(self, frame: list[int]) -> int:
        self.log.append(f'write opcode {frame[2]}')
        return len(frame)

    def close(self) -> None:
        self.log.append('close')


@pytest.fixture
def log(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """One ordered log of the lock, the scan, the enumeration and every device write."""
    entries: list[str] = []

    def scan() -> list[dict[str, object]]:
        entries.append('scan')
        return [hid_common.make_dp_info_dict(PRO_INFO, b'pro')]

    def enumerate_hid(vendor_id: int = 0, product_id: int = 0) -> list[dict[str, object]]:
        del vendor_id, product_id
        entries.append('enumerate')
        return []

    monkeypatch.setattr(hid_common, 'scan_duckypads', scan)
    monkeypatch.setattr(hid_common, 'get_duckypad_path', list)
    monkeypatch.setattr(hid, 'device', lambda: FakeDevice(entries))
    monkeypatch.setattr(hid, 'enumerate', enumerate_hid)
    monkeypatch.setattr(dp_ctl.hid_open, 'open_path', lambda dev, path: entries.append(f'open {path!r}'))
    return entries


def _lock(log: list[str], *, held_elsewhere: bool) -> FakeLock:
    return FakeLock(held_elsewhere, log)


def test_dp_ctl_reboot_runs_inside_the_lock(log: list[str]) -> None:
    dp_ctl.main(['reboot', '--msc'], lambda: _lock(log, held_elsewhere=False))
    reset = f'write opcode {hid_transport.HID_COMMAND_SW_RESET}'
    assert log == ['lock', 'scan', "open b'pro'", reset, 'close', 'unlock']


def test_dp_ctl_refuses_while_another_session_holds_the_lock(log: list[str]) -> None:
    with pytest.raises(SystemExit) as refused:
        dp_ctl.main(['reboot', '--msc'], lambda: _lock(log, held_elsewhere=True))
    assert refused.value.code == f'dp_ctl: refused: {OTHER_SESSION_TEXT}'
    assert log == ['lock', 'unlock']


def test_dp_ctl_releases_the_lock_after_an_error(log: list[str], monkeypatch: pytest.MonkeyPatch) -> None:
    def broken_scan() -> list[dict[str, object]]:
        log.append('scan')
        raise OSError('unplugged')

    monkeypatch.setattr(hid_common, 'scan_duckypads', broken_scan)
    with pytest.raises(OSError, match='unplugged'):
        dp_ctl.main(['info'], lambda: _lock(log, held_elsewhere=False))
    assert log == ['lock', 'scan', 'unlock']


def test_dp_ctl_refuses_on_a_real_lock_file_another_open_holds(log: list[str], tmp_path: Path) -> None:
    holder = core_lock(tmp_path)()
    assert holder.try_acquire()
    try:
        with pytest.raises(SystemExit, match='refused'):
            dp_ctl.main(['next'], core_lock(tmp_path))
    finally:
        holder.release()
    assert log == []


def test_info_probe_runs_inside_the_lock(log: list[str]) -> None:
    assert info_probe.main(['--tries', '1'], lambda: _lock(log, held_elsewhere=False)) == 2
    assert log == ['lock', 'enumerate', 'unlock']


def test_info_probe_refuses_while_another_session_holds_the_lock(
    log: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert info_probe.main(['--tries', '1'], lambda: _lock(log, held_elsewhere=True)) == info_probe.EXIT_LOCKED
    assert log == ['lock', 'unlock']
    assert capsys.readouterr().out == f'refused: {OTHER_SESSION_TEXT}\n'


def test_info_probe_writes_the_refusal_to_its_log_file(log: list[str], tmp_path: Path) -> None:
    out = tmp_path / 'probe.log'
    code = info_probe.main(['--log', str(out)], lambda: _lock(log, held_elsewhere=True))
    assert code == info_probe.EXIT_LOCKED
    assert out.read_text(encoding='utf-8') == f'refused: {OTHER_SESSION_TEXT}\n'
