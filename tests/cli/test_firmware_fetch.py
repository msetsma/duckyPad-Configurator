"""F17: finding and downloading the newest official firmware (``firmware_fetch``), over a fake HTTP GET."""

import json
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pytest

from dpconfig.adapters import check_update, firmware_fetch, http_fetch
from dpconfig.adapters.firmware_fetch import FirmwareFetchError, FirmwareRelease
from dpconfig.adapters.http_fetch import FetchedBytes
from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD
from dpconfig.domain.domain_errors import NetworkError


RAW = 'https://raw.githubusercontent.com/dekuNukem/duckyPad-Pro/master/firmware/'


def _entry(name: str, size: int = 10, kind: str = 'file', url: str | None = None) -> dict[str, object]:
    return {'name': name, 'type': kind, 'size': size, 'download_url': url if url is not None else RAW + name}


def _listing(*entries: dict[str, object]) -> tuple[list[str], firmware_fetch.HttpGet]:
    asked: list[str] = []

    def fetch(url: str, timeout_s: float, /) -> str:
        asked.append(f'{url} {timeout_s}')
        return json.dumps(list(entries))

    return asked, fetch


def test_the_newest_pro_file_of_the_listing_check_update_reads_is_picked() -> None:
    asked, fetch = _listing(
        _entry('DPP_FW_3.3.5_7e717835.bin', 864560),
        _entry('DPP_FW_3.10.0_abc.bin', 900000),
        _entry('DPP_FW_9.9.9_abc.bin', kind='dir'),
        _entry('flash_fw.py'),
    )
    release = firmware_fetch.newest_release(DP_MODEL_DUCKYPAD_PRO, fetch)
    assert release == FirmwareRelease(
        model=DP_MODEL_DUCKYPAD_PRO,
        name='DPP_FW_3.10.0_abc.bin',
        version='3.10.0',
        url=RAW + 'DPP_FW_3.10.0_abc.bin',
        size=900000,
    )
    assert asked == [f'{check_update.firmware_url_dpp} {firmware_fetch.LISTING_TIMEOUT_S}']


def test_the_2020_reads_its_own_folder() -> None:
    asked, fetch = _listing(_entry('duckypad_v3.0.4.dfu'), _entry('duckypad_v2.3.2.dfu'))
    assert firmware_fetch.newest_release(DP_MODEL_OG_DUCKYPAD, fetch).name == 'duckypad_v3.0.4.dfu'
    assert asked[0].startswith(check_update.firmware_url_dp20)


def test_a_listing_without_a_firmware_file_is_an_error() -> None:
    _asked, fetch = _listing(_entry('README.md'))
    with pytest.raises(FirmwareFetchError, match='no firmware file'):
        firmware_fetch.newest_release(DP_MODEL_DUCKYPAD_PRO, fetch)


@pytest.mark.parametrize(
    'url', ['http://raw.githubusercontent.com/x/DPP_FW_3.3.5_1.bin', 'https://example.com/DPP_FW_3.3.5_1.bin', '']
)
def test_a_download_address_off_githubs_raw_host_is_refused(url: str) -> None:
    _asked, fetch = _listing(_entry('DPP_FW_3.3.5_1.bin', url=url))
    with pytest.raises(FirmwareFetchError, match='download address'):
        firmware_fetch.newest_release(DP_MODEL_DUCKYPAD_PRO, fetch)


@pytest.mark.parametrize('body', ['not json', '{"message": "rate limited"}', '[{"name": 3}]'])
def test_a_listing_that_does_not_parse_is_an_error(body: str) -> None:
    def fetch(url: str, timeout_s: float, /) -> str:
        del url, timeout_s
        return body

    with pytest.raises(FirmwareFetchError):
        firmware_fetch.newest_release(DP_MODEL_DUCKYPAD_PRO, fetch)


def test_an_unknown_model_has_no_release() -> None:
    _asked, fetch = _listing()
    with pytest.raises(FirmwareFetchError, match='unknown duckyPad model'):
        firmware_fetch.newest_release(7, fetch)


def test_a_network_error_propagates() -> None:
    def fetch(url: str, timeout_s: float, /) -> str:
        raise NetworkError(f'GET {url} {timeout_s} failed')

    with pytest.raises(NetworkError):
        firmware_fetch.newest_release(DP_MODEL_DUCKYPAD_PRO, fetch)


def _release_of(size: int) -> FirmwareRelease:
    return FirmwareRelease(DP_MODEL_DUCKYPAD_PRO, 'DPP_FW_3.3.5_1.bin', '3.3.5', RAW + 'DPP_FW_3.3.5_1.bin', size)


def test_a_download_returns_the_bytes_of_the_listed_size_and_reads_no_more_than_that() -> None:
    release = _release_of(4)
    asked: list[str] = []

    def fetch_bytes(url: str, timeout_s: float, max_bytes: int, /) -> FetchedBytes:
        asked.append(f'{url} {timeout_s} {max_bytes}')
        return FetchedBytes(url, b'abcd')

    assert firmware_fetch.download(release, fetch_bytes) == b'abcd'
    assert asked == [f'{release.url} {firmware_fetch.DOWNLOAD_TIMEOUT_S} 4']


def test_a_download_of_another_size_is_an_error() -> None:
    release = _release_of(5)
    with pytest.raises(FirmwareFetchError, match='4 bytes, the listing says 5'):
        firmware_fetch.download(release, lambda url, timeout_s, max_bytes, /: FetchedBytes(url, b'abcd'))


@pytest.mark.parametrize(
    'final', ['https://example.com/DPP_FW_3.3.5_1.bin', 'http://raw.githubusercontent.com/x/DPP_FW_3.3.5_1.bin']
)
def test_a_download_redirected_off_githubs_raw_host_is_refused(final: str) -> None:
    with pytest.raises(FirmwareFetchError, match='redirected'):
        firmware_fetch.download(_release_of(4), lambda url, timeout_s, max_bytes, /: FetchedBytes(final, b'abcd'))


@dataclass(frozen=True)
class _Response:
    """What ``urlopen`` returns: ``read`` with a size and ``geturl``, the URL after any redirect."""

    body: bytes
    final_url: str
    reads: list[int]

    def read(self, size: int = -1, /) -> bytes:
        self.reads.append(size)
        return self.body if size < 0 else self.body[:size]

    def geturl(self) -> str:
        return self.final_url


def _urlopen(response: _Response) -> Callable[..., _Response]:
    def urlopen(url: str, timeout: float) -> _Response:
        del url, timeout
        return response

    return urlopen


def test_the_byte_download_reads_one_byte_past_the_limit_and_refuses_a_longer_body(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    response = _Response(b'x' * 10_000, RAW + 'f.bin', [])
    monkeypatch.setattr(urllib.request, 'urlopen', _urlopen(response))
    with pytest.raises(NetworkError, match='longer than 4 bytes'):
        http_fetch.urllib_get_bytes(RAW + 'f.bin', 1, 4)
    assert response.reads == [5]


def test_the_byte_download_gives_the_url_it_ended_at(monkeypatch: pytest.MonkeyPatch) -> None:
    response = _Response(b'abcd', 'https://example.com/elsewhere.bin', [])
    monkeypatch.setattr(urllib.request, 'urlopen', _urlopen(response))
    assert http_fetch.urllib_get_bytes(RAW + 'f.bin', 1, 4) == FetchedBytes(
        'https://example.com/elsewhere.bin', b'abcd'
    )


def test_a_local_file_is_read_with_its_name(tmp_path: Path) -> None:
    path = tmp_path / 'DPP_FW_3.3.5_1.bin'
    path.write_bytes(b'\xe9data')
    assert firmware_fetch.read_local(str(path)) == ('DPP_FW_3.3.5_1.bin', b'\xe9data')


def test_a_missing_local_file_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(FirmwareFetchError, match='cannot read'):
        firmware_fetch.read_local(str(tmp_path / 'none.bin'))


def test_the_byte_download_fetches_only_https() -> None:
    with pytest.raises(ValueError, match='only https://'):
        http_fetch.urllib_get_bytes('http://raw.githubusercontent.com/x', 1, 4)
