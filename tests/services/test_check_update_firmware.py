"""Characterize both firmware update checks and the model dispatcher.

Return codes: 0 no update, 1 has update, 2 unknown (any error).
"""

import http.client
import urllib.error
import urllib.request

import pytest

import check_update
from services.fakes import Recorder


DP20 = check_update.DP_MODEL_OG_DUCKYPAD
DPP = check_update.DP_MODEL_DUCKYPAD_PRO


def _entry(name: str, kind: str = 'file') -> dict[str, str]:
    return {'name': name, 'type': kind}


DPP_LISTING = [
    _entry('DPP_FW_3.9.0_aaaa.bin'),
    _entry('DPP_FW_3.10.0_bbbb.bin'),
    _entry('DPP_FW_3.2.1_cccc.bin'),
    _entry('DPP_FW_9.9.9_dddd.bin', kind='dir'),
    _entry('README.md'),
    _entry('DPP_FW_99.0.0_eeee.hex'),
    {'name': 'DPP_FW_50.0.0_ffff.bin'},
    {'type': 'file'},
]

DP20_LISTING = [
    _entry('duckypad_v1.9.0.dfu'),
    _entry('duckypad_v1.10.0.dfu'),
    _entry('duckypad_v1.2.3.dfu'),
    _entry('duckypad_v9.9.9.dfu', kind='dir'),
    _entry('duckypad_v99.0.0.bin'),
    _entry('notes.txt'),
]


def _install(monkeypatch: pytest.MonkeyPatch, fake: Recorder) -> Recorder:
    monkeypatch.setattr(urllib.request, 'urlopen', fake)
    return fake


@pytest.mark.parametrize(
    ('fw_version', 'expected'), [('3.9.0', 1), ('3.10.0', 0), ('3.10.1', 0), ('v3.2.1', 1), ('3.10.0-beta', 2)]
)
def test_dpp_firmware_status(monkeypatch: pytest.MonkeyPatch, fw_version: str, expected: int) -> None:
    # Newest DPP file is 3.10.0: numeric sort, dirs/non-.bin/untyped entries ignored.
    # The '3.10.0-beta' row is B44: an unparseable version reports "unknown".
    _install(monkeypatch, Recorder.json_body(DPP_LISTING))
    info = {'dp_model': DPP, 'fw_version': fw_version}
    assert check_update.get_firmware_update_status(info) == expected


@pytest.mark.parametrize(
    ('fw_version', 'expected'), [('1.9.0', 1), ('1.10.0', 0), ('2.0.0', 0), ('v1.2.3', 1), ('1.10.0rc1', 2)]
)
def test_dp20_firmware_status(monkeypatch: pytest.MonkeyPatch, fw_version: str, expected: int) -> None:
    # Newest DP20 file is 1.10.0. The '1.10.0rc1' row is B44.
    _install(monkeypatch, Recorder.json_body(DP20_LISTING))
    info = {'dp_model': DP20, 'fw_version': fw_version}
    assert check_update.get_firmware_update_status(info) == expected


def test_update_check_timeout_is_2s() -> None:
    assert check_update.UPDATE_CHECK_TIMEOUT_S == 2


def test_dpp_check_uses_2s_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _install(monkeypatch, Recorder.json_body(DPP_LISTING))
    check_update.get_firmware_update_status({'dp_model': DPP, 'fw_version': '3.0.0'})
    assert [(c.args, c.kwargs) for c in fake.calls] == [((check_update.firmware_url_dpp,), {'timeout': 2})]


def test_dp20_check_uses_2s_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    # B20 (fixed in step 2): the 2020 firmware check now passes the same 2 s timeout as the Pro check.
    fake = _install(monkeypatch, Recorder.json_body(DP20_LISTING))
    check_update.get_firmware_update_status({'dp_model': DP20, 'fw_version': '1.0.0'})
    assert [(c.args, c.kwargs) for c in fake.calls] == [((check_update.firmware_url_dp20,), {'timeout': 2})]


@pytest.mark.parametrize(
    'error',
    [
        TimeoutError('timed out'),
        urllib.error.URLError(TimeoutError('timed out')),
        http.client.RemoteDisconnected('closed'),
    ],
    ids=['timeout', 'url-error-timeout', 'http-exception'],
)
def test_dp20_check_timeout_reports_unknown(monkeypatch: pytest.MonkeyPatch, error: Exception) -> None:
    # A slow GitHub API ends the 2020 check with "unknown" (2), not a hang or a crash.
    # RemoteDisconnected is an HTTPException (and an OSError); the 2020 check names the errors it catches.
    _install(monkeypatch, Recorder(error=error))
    assert check_update.get_firmware_update_status({'dp_model': DP20, 'fw_version': '1.0.0'}) == 2


@pytest.mark.parametrize('model', [DP20, DPP])
@pytest.mark.parametrize(
    'fake',
    [
        Recorder(error=urllib.error.URLError('offline')),
        Recorder(error=TimeoutError('timed out')),
        Recorder.json_body([]),
        Recorder.json_body({'message': 'API rate limit exceeded'}),
        Recorder.json_body([_entry('DPP_FW_x.y.z_a.bin'), _entry('duckypad_vx.y.dfu')]),
    ],
    ids=['url-error', 'timeout', 'empty-listing', 'rate-limit-dict', 'bad-version-name'],
)
def test_firmware_errors_return_unknown(monkeypatch: pytest.MonkeyPatch, model: int, fake: Recorder) -> None:
    fresh = Recorder(result=fake.result, error=fake.error)
    _install(monkeypatch, fresh)
    assert check_update.get_firmware_update_status({'dp_model': model, 'fw_version': '1.0.0'}) == 2


@pytest.mark.parametrize('model', [DP20, DPP])
def test_missing_fw_version_returns_unknown_without_network(monkeypatch: pytest.MonkeyPatch, model: int) -> None:
    fake = _install(monkeypatch, Recorder.json_body([]))
    assert check_update.get_firmware_update_status({'dp_model': model}) == 2
    assert fake.calls == []


@pytest.mark.parametrize('model', [0, 21, 23, 25, None])
def test_unknown_model_returns_unknown_without_network(monkeypatch: pytest.MonkeyPatch, model: object) -> None:
    fake = _install(monkeypatch, Recorder.json_body([]))
    assert check_update.get_firmware_update_status({'dp_model': model, 'fw_version': '1.0.0'}) == 2
    assert fake.calls == []


def test_missing_model_key_raises_keyerror() -> None:
    # The dispatcher does not catch a missing 'dp_model' key.
    with pytest.raises(KeyError, match='dp_model'):
        check_update.get_firmware_update_status({'fw_version': '1.0.0'})


def test_model_constants() -> None:
    assert (DP20, DPP) == (20, 24)
