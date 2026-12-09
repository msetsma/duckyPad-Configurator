"""F17: the firmware file ``flash`` writes: the newest official release, or a local file.

``newest_release`` reads the same GitHub listing as the update check (``check_update.firmware_url_dpp``,
``firmware_url_dp20``) and picks the highest version named as ``fw_image`` expects. ``download`` fetches
it only when the user asked for it (``flash --latest``); nothing is stored or redistributed. Both
take the HTTP GET as a parameter, so tests pass their own.
"""

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

from dpconfig.adapters import check_update
from dpconfig.adapters.http_fetch import FetchedBytes, HttpGet, urllib_get, urllib_get_bytes
from dpconfig.domain import fw_image
from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD
from dpconfig.domain.domain_errors import DuckypadError
from dpconfig.domain.version_order import version_key


__all__ = [
    'DOWNLOAD_HOST',
    'DOWNLOAD_TIMEOUT_S',
    'LISTING_TIMEOUT_S',
    'FirmwareFetchError',
    'FirmwareRelease',
    'HttpGet',
    'HttpGetBytes',
    'download',
    'newest_release',
    'read_local',
]

LISTING_TIMEOUT_S = 10
DOWNLOAD_TIMEOUT_S = 60
DOWNLOAD_HOST = 'https://raw.githubusercontent.com/'

HttpGetBytes = Callable[[str, float, int], FetchedBytes]  # url, timeout in s, the most bytes to accept

_LISTINGS: Mapping[int, str] = MappingProxyType(
    {DP_MODEL_DUCKYPAD_PRO: check_update.firmware_url_dpp, DP_MODEL_OG_DUCKYPAD: check_update.firmware_url_dp20}
)
_PARSE_ERRORS = (ValueError, LookupError, TypeError, AttributeError)


class FirmwareFetchError(DuckypadError):
    """No firmware file to flash: the listing has none, does not parse, or a file cannot be read."""


@dataclass(frozen=True)
class FirmwareRelease:
    """An official firmware file in upstream's ``firmware`` folder: its name, version, address and listed size."""

    model: int
    name: str
    version: str
    url: str
    size: int


def _release(model: int, entry: Mapping[str, object]) -> FirmwareRelease | None:
    name = entry['name']
    if not isinstance(name, str):
        raise TypeError(f'listing entry without a name: {entry!r}')
    if entry.get('type') != 'file':
        return None
    version = fw_image.version_in_name(model, name)
    if version is None:
        return None
    url = entry.get('download_url')
    if not isinstance(url, str) or not url.startswith(DOWNLOAD_HOST):
        raise FirmwareFetchError(f'{name} has a download address off {DOWNLOAD_HOST}: {url!r}')
    size = entry['size']
    if not isinstance(size, int):
        raise TypeError(f'{name} has no size in the listing')
    return FirmwareRelease(model=model, name=name, version=version, url=url, size=size)


def newest_release(model: int, fetch: HttpGet = urllib_get) -> FirmwareRelease:
    """The highest official firmware version of ``model``; a ``NetworkError`` from ``fetch`` propagates."""
    listing_url = _LISTINGS.get(model)
    if listing_url is None:
        raise FirmwareFetchError(f'unknown duckyPad model {model}: no official firmware folder')
    body = fetch(listing_url, LISTING_TIMEOUT_S)
    try:
        entries = json.loads(body)
        found = [release for entry in entries if (release := _release(model, entry)) is not None]
    except _PARSE_ERRORS as e:
        raise FirmwareFetchError(f'the firmware listing {listing_url} does not parse: {e}') from e
    if not found:
        raise FirmwareFetchError(f'the firmware listing {listing_url} has no firmware file')
    return max(found, key=lambda release: version_key(release.version))


def download(release: FirmwareRelease, fetch_bytes: HttpGetBytes = urllib_get_bytes) -> bytes:
    """The bytes of ``release``, read up to its listed size plus one byte.

    A size other than the listed one is an error (a cut-off or a longer download), and so is a
    download that a redirect took off ``DOWNLOAD_HOST``.
    """
    fetched = fetch_bytes(release.url, DOWNLOAD_TIMEOUT_S, release.size)
    if not fetched.url.startswith(DOWNLOAD_HOST):
        raise FirmwareFetchError(f'{release.name}: the download was redirected off {DOWNLOAD_HOST} to {fetched.url}')
    data = fetched.body
    if len(data) != release.size:
        raise FirmwareFetchError(f'{release.name}: got {len(data)} bytes, the listing says {release.size}')
    return data


def read_local(path: str) -> tuple[str, bytes]:
    """The name and bytes of the local firmware file ``path`` (``flash --file``)."""
    file = Path(path)
    try:
        return file.name, file.read_bytes()
    except OSError as e:
        raise FirmwareFetchError(f'cannot read {path}: {e}') from e
