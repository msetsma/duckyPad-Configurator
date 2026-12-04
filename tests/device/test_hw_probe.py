"""The hardware probe (tools/hw/info_probe.py) sends the app's info query and judges replies; no device needed."""

import importlib.util
from pathlib import Path
from typing import ClassVar

import hid
import pytest

from dpconfig.adapters import hid_common


_PROBE_PATH = Path(__file__).resolve().parents[2] / 'tools' / 'hw' / 'info_probe.py'
_spec = importlib.util.spec_from_file_location('info_probe', _PROBE_PATH)
assert _spec is not None
assert _spec.loader is not None
info_probe = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(info_probe)

GOOD_REPLY = [5, 0, 0, 3, 10, 0, 24, 0xDE, 0xAD, 0xBE, 0xEF] + [0] * 53


class _FakeDevice:
    """Records every written frame; answers the replies in ``replies`` one per read, then silence."""

    written: ClassVar[list[list[int]]] = []
    replies: ClassVar[list[list[int]]] = []

    def open_path(self, path: bytes) -> None:
        pass

    def write(self, frame: list[int]) -> int:
        _FakeDevice.written.append(list(frame))
        return len(frame)

    def read(self, size: int, timeout_ms: int = 0) -> list[int]:
        return _FakeDevice.replies.pop(0) if _FakeDevice.replies else []

    def close(self) -> None:
        pass


@pytest.fixture
def fake_device(monkeypatch: pytest.MonkeyPatch) -> type[_FakeDevice]:
    _FakeDevice.written = []
    _FakeDevice.replies = []
    monkeypatch.setattr(hid, 'device', _FakeDevice)
    return _FakeDevice


def test_probe_sends_the_frame_the_app_sends(fake_device: type[_FakeDevice]) -> None:
    fake_device.replies = [GOOD_REPLY, GOOD_REPLY]
    hid_common.query_info(b'path')
    info_probe.probe_path(b'path', 1)
    app_frame, probe_frame = fake_device.written
    assert probe_frame == app_frame == hid_common.get_empty_pc_to_duckypad_buf()
    assert app_frame[2] == 0  # opcode 0 is the info query, the only command the probe may send


def test_probe_counts_valid_replies_and_names_failures(fake_device: type[_FakeDevice]) -> None:
    busy = [5, 0, 2] + [0] * 61
    fake_device.replies = [GOOD_REPLY, busy, GOOD_REPLY]  # then silence
    valid, failures, firmware = info_probe.probe_path(b'path', 4)
    assert (valid, firmware) == (2, '3.10.0')
    assert failures == {
        'status 2 (busy)': 1,
        'DeviceTimeoutError: duckyPad did not answer within 3 s while probing.': 1,
    }
    assert len(fake_device.written) == 4


def test_non_duckypad_reply_is_not_valid() -> None:
    assert info_probe.check_reply(GOOD_REPLY) is None
    assert info_probe.check_reply([5, 0, 0, 3, 10, 0, 99, 0, 0, 0, 0]) is not None
