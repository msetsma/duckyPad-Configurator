"""The default HTTP GET implementations behind the ``http_fetch.HttpGet`` protocol.

Both look ``urllib.request.urlopen`` / ``requests.get`` up at call time, so the
network guard in ``conftest.py`` and the fakes patched here are what they call.
"""

import http.client
import json
import urllib.error
import urllib.request

import pytest
import requests

import http_fetch
from domain_errors import DuckypadError, NetworkError
from services.conftest import NetworkBlockedError
from services.fakes import FakeHttpResponse, FakeRequestsResponse, Recorder


URL = 'https://example.invalid/x'


def test_network_error_is_a_domain_error() -> None:
    assert issubclass(NetworkError, DuckypadError)


def test_urllib_get_passes_url_and_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = Recorder(result=FakeHttpResponse('{"a": "café"}'.encode()))
    monkeypatch.setattr(urllib.request, 'urlopen', fake)
    assert http_fetch.urllib_get(URL, 7) == '{"a": "café"}'
    assert [(c.args, c.kwargs) for c in fake.calls] == [((URL,), {'timeout': 7})]


@pytest.mark.parametrize(
    'error',
    [
        urllib.error.URLError('offline'),
        TimeoutError('timed out'),
        ConnectionResetError('reset'),
        http.client.RemoteDisconnected('closed'),
        http.client.IncompleteRead(b''),
    ],
    ids=['url-error', 'timeout', 'reset', 'remote-disconnected', 'incomplete-read'],
)
def test_urllib_get_wraps_transport_errors(monkeypatch: pytest.MonkeyPatch, error: Exception) -> None:
    monkeypatch.setattr(urllib.request, 'urlopen', Recorder(error=error))
    with pytest.raises(NetworkError) as info:
        http_fetch.urllib_get(URL, 2)
    assert info.value.__cause__ is error


def test_urllib_get_rejects_undecodable_body(monkeypatch: pytest.MonkeyPatch) -> None:
    # A body that does not decode is a payload error, not a network error.
    monkeypatch.setattr(urllib.request, 'urlopen', Recorder(result=FakeHttpResponse(b'{"a": "\x80"}')))
    with pytest.raises(UnicodeDecodeError):
        http_fetch.urllib_get(URL, 2)


@pytest.mark.parametrize(
    'body',
    [
        b'\xef\xbb\xbf{"tag_name": "9.0.0"}',
        '{"tag_name": "9.0.0"}'.encode('utf-16'),
        '{"tag_name": "9.0.0"}'.encode('utf-32-le'),
    ],
    ids=['utf8-bom', 'utf16-bom', 'utf32-le'],
)
def test_urllib_get_decodes_like_json_loads_bytes(monkeypatch: pytest.MonkeyPatch, body: bytes) -> None:
    # The update checks used json.loads(bytes), which detects the encoding and drops a BOM.
    monkeypatch.setattr(urllib.request, 'urlopen', Recorder(result=FakeHttpResponse(body)))
    assert json.loads(http_fetch.urllib_get(URL, 2)) == json.loads(body)


@pytest.mark.parametrize('url', ['file:///etc/passwd', 'http://example.invalid/x', 'HTTPS://example.invalid/x'])
def test_urllib_get_opens_https_only(monkeypatch: pytest.MonkeyPatch, url: str) -> None:
    fake = Recorder(result=FakeHttpResponse(b'{}'))
    monkeypatch.setattr(urllib.request, 'urlopen', fake)
    with pytest.raises(ValueError, match='only https:// URLs'):
        http_fetch.urllib_get(url, 2)
    assert fake.calls == []


def test_requests_get_passes_url_and_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = Recorder(result=FakeRequestsResponse(text='A\r\nB'))
    monkeypatch.setattr(requests, 'get', fake)
    assert http_fetch.requests_get(URL, 5) == 'A\r\nB'
    assert [(c.args, c.kwargs) for c in fake.calls] == [((URL,), {'timeout': 5})]


@pytest.mark.parametrize(
    'fake',
    [
        Recorder(error=requests.exceptions.Timeout('slow')),
        Recorder(error=requests.exceptions.ConnectionError('offline')),
        Recorder(result=FakeRequestsResponse(text='', error=requests.exceptions.HTTPError('404'))),
    ],
    ids=['timeout', 'connection', 'http-status'],
)
def test_requests_get_wraps_request_errors(monkeypatch: pytest.MonkeyPatch, fake: Recorder) -> None:
    monkeypatch.setattr(requests, 'get', Recorder(result=fake.result, error=fake.error))
    with pytest.raises(NetworkError) as info:
        http_fetch.requests_get(URL, 5)
    assert isinstance(info.value.__cause__, requests.exceptions.RequestException)


def test_requests_get_lets_other_errors_through(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(requests, 'get', Recorder(error=ValueError('boom')))
    with pytest.raises(ValueError, match='boom'):
        http_fetch.requests_get(URL, 5)


@pytest.mark.parametrize('get', [http_fetch.urllib_get, http_fetch.requests_get])
def test_defaults_hit_the_network_guard(get: http_fetch.HttpGet) -> None:
    # The guard replaces the library functions after http_fetch was imported;
    # the defaults still reach it, so they look the functions up per call.
    with pytest.raises(NetworkBlockedError):
        get(URL, 1)
