"""Characterize the PC app update check with a mocked urlopen.

Return codes: 0 no update, 1 has update, 2 unknown (any error).
"""

import urllib.error
import urllib.request

import pytest

from dpconfig.adapters import check_update
from dpconfig.adapters.check_update import UpdateStatus
from services.fakes import FakeHttpResponse, Recorder


def _install(monkeypatch: pytest.MonkeyPatch, fake: Recorder) -> Recorder:
    monkeypatch.setattr(urllib.request, 'urlopen', fake)
    return fake


@pytest.mark.parametrize(
    ('this_version', 'tag_name', 'expected'),
    [
        ('4.0.2', 'v4.0.3', 1),
        ('4.0.2', '4.1.0', 1),
        ('4.0.2', 'v4.0.2', 0),
        ('4.0.2', 'v4.0.1', 0),
        ('4.0.2', 'v4.0.2.1', 1),
        ('4.0.2', 'v4.0', 0),
        ('v4.0.2', 'v10.0.0', 1),
        ('4.0.2', 'v4.1.0-beta', 1),
        ('4.0.2-dev', 'v4.0.3', 1),
        ('4.1.0-beta', 'v4.1.0', 1),
        ('4.1.0', 'v4.1.0-beta', 0),
        ('4.1.0-beta.1', 'v4.1.0-beta.2', 1),
        ('4.1.0rc2', 'v4.1.0rc10', 1),
        ('4.1.0-beta', 'v4.1.0-beta', 0),
    ],
)
def test_app_update_status(monkeypatch: pytest.MonkeyPatch, this_version: str, tag_name: str, expected: int) -> None:
    _install(monkeypatch, Recorder.json_body([{'tag_name': tag_name}]))
    assert check_update.get_pc_app_update(this_version).status == expected


def test_app_update_calls_release_url_with_2s_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _install(monkeypatch, Recorder.json_body([{'tag_name': 'v1.0.0'}]))
    check_update.get_pc_app_update('1.0.0')
    assert len(fake.calls) == 1
    assert fake.calls[0].args == (check_update.pc_app_release_url,)
    assert fake.calls[0].kwargs == {'timeout': 2}


def test_app_update_takes_the_highest_tag_pre_releases_included(monkeypatch: pytest.MonkeyPatch) -> None:
    """B176: the alpha and beta builds are pre-releases; the API lists them newest first."""
    tags = [{'tag_name': 'v5.0.0-alpha.2'}, {'tag_name': 'v5.0.0-alpha.10'}, {'tag_name': 'v4.0.3'}]
    _install(monkeypatch, Recorder.json_body(tags))
    assert check_update.get_pc_app_update('5.0.0-alpha.9') == check_update.AppUpdateCheck(UpdateStatus.UPDATE_AVAILABLE, 'v5.0.0-alpha.10')
    _install(monkeypatch, Recorder.json_body(tags))
    assert check_update.get_pc_app_update('5.0.0-alpha.10') == check_update.AppUpdateCheck(UpdateStatus.NO_UPDATE, 'v5.0.0-alpha.10')


@pytest.mark.parametrize(
    'error',
    [urllib.error.URLError('offline'), TimeoutError('timed out'), ConnectionResetError('reset'), OSError('generic')],
)
def test_app_update_network_errors_return_unknown(monkeypatch: pytest.MonkeyPatch, error: BaseException) -> None:
    _install(monkeypatch, Recorder(error=error))
    assert check_update.get_pc_app_update('4.0.2') == check_update.AppUpdateCheck(UpdateStatus.UNKNOWN, None)


@pytest.mark.parametrize('body', [b'not json', b'{}', b'[]', b'[{}]', b'[{"tag_name": null}]', b'[{"tag_name": 4}]', b''])
def test_app_update_bad_payload_returns_unknown(monkeypatch: pytest.MonkeyPatch, body: bytes) -> None:
    _install(monkeypatch, Recorder(result=FakeHttpResponse(body)))
    assert check_update.get_pc_app_update('4.0.2') == check_update.AppUpdateCheck(UpdateStatus.UNKNOWN, None)
