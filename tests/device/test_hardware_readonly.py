"""Read-only checks against a real plugged-in duckyPad (DUCKYPAD_HW_TESTS=1).

Only enumeration and the info query (opcode 0, an all-zero request) are sent.
No reset, RTC, file, DUMP_SD or mass-storage command is ever issued here.
"""

import logging
import re

import hid
import pytest

from dpconfig.adapters import hid_common


pytestmark = pytest.mark.hardware

_LOG = logging.getLogger(__name__)
PROBE_TIMEOUT_MS = 3000


def _probe_info(path: bytes) -> list[int]:
    """Info query with a read timeout, so a silent device fails the test instead of hanging (B11)."""
    dev = hid.device()
    dev.open_path(path)
    try:
        dev.write(hid_common.get_empty_pc_to_duckypad_buf())
        return dev.read(hid_common.DUCKYPAD_TO_PC_HID_BUF_SIZE, PROBE_TIMEOUT_MS)
    finally:
        dev.close()


def test_real_device_enumerates_and_reports_info() -> None:
    paths = hid_common.get_duckypad_path()
    assert paths, 'no duckyPad HID interface found'
    for path in paths:
        reply = _probe_info(path)
        assert reply, f'no reply to the info query within {PROBE_TIMEOUT_MS} ms on {path!r}'
    infos = hid_common.get_all_dp_info(paths)
    assert infos, 'no interface answered the info query with status OK'
    for info in infos:
        _LOG.info('duckyPad model=%s fw=%s serial=%s', info['dp_model'], info['fw_version'], info['serial'])
        assert info['dp_model'] in {20, 24}
        assert re.fullmatch(r'\d+\.\d+\.\d+', info['fw_version'])
        assert tuple(int(x) for x in info['fw_version'].split('.')) >= (1, 0, 0)
        assert re.fullmatch(r'[0-9A-F]{8}', info['serial'])
        assert len(info['hid_msg']) == 64
        assert info['hid_msg'][2] == hid_common.HID_RESPONSE_OK
