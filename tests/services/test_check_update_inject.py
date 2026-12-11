"""The update checks with an injected HTTP GET (step 6): UpdateStatus, timeout, errors.

``update_label`` compares the result with the ``UpdateStatus`` members; their int values are pinned here.
"""

import json

import pytest

from dpconfig.adapters import check_update
from dpconfig.adapters.check_update import UpdateStatus
from dpconfig.domain.domain_errors import NetworkError
from services.fakes import FakeFetch, FakeHttpResponse, Recorder


DP20 = check_update.DP_MODEL_OG_DUCKYPAD
DPP = check_update.DP_MODEL_DUCKYPAD_PRO


def _text(payload: object) -> FakeFetch:
    return FakeFetch(text=json.dumps(payload))


def test_update_status_values_compare_as_ints() -> None:
    assert [(m.name, int(m)) for m in UpdateStatus] == [('NO_UPDATE', 0), ('UPDATE_AVAILABLE', 1), ('UNKNOWN', 2)]
    assert UpdateStatus.NO_UPDATE == 0
    assert UpdateStatus.UPDATE_AVAILABLE == 1
    assert UpdateStatus.UNKNOWN == 2


@pytest.mark.parametrize(
    ('tag', 'expected'), [('v4.0.3', UpdateStatus.UPDATE_AVAILABLE), ('v4.0.2', UpdateStatus.NO_UPDATE)]
)
def test_app_check_uses_injected_fetch(tag: str, expected: UpdateStatus) -> None:
    fetch = _text([{'tag_name': tag}])
    result = check_update.get_pc_app_update('4.0.2', fetch=fetch)
    assert result == check_update.AppUpdateCheck(expected, tag)
    assert fetch.calls == [(check_update.pc_app_release_url, check_update.UPDATE_CHECK_TIMEOUT_S)]


def test_app_check_default_path_accepts_bom_body(monkeypatch: pytest.MonkeyPatch) -> None:
    body = b'\xef\xbb\xbf[{"tag_name": "9.0.0"}]'
    monkeypatch.setattr('urllib.request.urlopen', Recorder(result=FakeHttpResponse(body)))
    assert check_update.get_pc_app_update('4.0.2').status is UpdateStatus.UPDATE_AVAILABLE


def test_app_check_network_error_is_unknown() -> None:
    fetch = FakeFetch(error=NetworkError('offline'))
    assert check_update.get_pc_app_update('4.0.2', fetch=fetch).status is UpdateStatus.UNKNOWN


@pytest.mark.parametrize(
    ('model', 'listing', 'url'),
    [
        (DPP, [{'name': 'DPP_FW_3.10.0_aa.bin', 'type': 'file'}], check_update.firmware_url_dpp),
        (DP20, [{'name': 'duckypad_v3.10.0.dfu', 'type': 'file'}], check_update.firmware_url_dp20),
    ],
    ids=['pro', '2020'],
)
def test_firmware_check_uses_injected_fetch(model: int, listing: list[dict[str, str]], url: str) -> None:
    fetch = _text(listing)
    info = {'dp_model': model, 'fw_version': '3.9.0'}
    assert check_update.get_firmware_update_status(info, fetch=fetch) is UpdateStatus.UPDATE_AVAILABLE
    assert fetch.calls == [(url, check_update.UPDATE_CHECK_TIMEOUT_S)]


@pytest.mark.parametrize('model', [DP20, DPP])
def test_firmware_network_error_is_unknown(model: int) -> None:
    fetch = FakeFetch(error=NetworkError('offline'))
    info = {'dp_model': model, 'fw_version': '1.0.0'}
    assert check_update.get_firmware_update_status(info, fetch=fetch) is UpdateStatus.UNKNOWN


def test_unknown_model_is_unknown_without_fetch() -> None:
    fetch = _text([])
    info = {'dp_model': 0, 'fw_version': '1.0.0'}
    assert check_update.get_firmware_update_status(info, fetch=fetch) is UpdateStatus.UNKNOWN
    assert fetch.calls == []
