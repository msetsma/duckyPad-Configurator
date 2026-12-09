"""HTTP GET for the update checks and the stdlib download, without Tk.

``HttpGet`` is the one call the services make: ``fetch(url, timeout_s)`` returns
the response body as text, or raises ``domain_errors.NetworkError`` when the
request fails (no connection, timeout, HTTP error status). The services take a
fetch as a parameter so tests (and a later worker thread, step 8) can pass
their own; the defaults below are the two the app has always used.

The defaults look ``urllib.request.urlopen`` and ``requests.get`` up on every
call, not at import, so a test that patches the library function reaches them.
"""

import http.client
import json
import urllib.request
from dataclasses import dataclass
from typing import Protocol

import requests

from dpconfig.domain.domain_errors import NetworkError


__all__ = ['HTTPS_PREFIX', 'FetchedBytes', 'HttpGet', 'requests_get', 'urllib_get', 'urllib_get_bytes']

HTTPS_PREFIX = 'https://'

# A dropped connection is an HTTPException, not an OSError.
_URLLIB_TRANSPORT_ERRORS = (OSError, http.client.HTTPException)


class HttpGet(Protocol):
    """Fetch ``url`` within ``timeout_s`` seconds and return its body as text."""

    def __call__(self, url: str, timeout_s: float, /) -> str:
        """Return the body; raise ``NetworkError`` when the request fails."""
        ...


def urllib_get(url: str, timeout_s: float, /) -> str:
    """GET with ``urllib.request.urlopen`` (the update checks); the body is decoded as JSON bytes are.

    A URL that is not https raises ``ValueError`` before anything is opened. The body
    is decoded the way ``json.loads(bytes)`` decodes it (the update checks used that
    before step 6): the encoding is detected (UTF-8, UTF-16 or UTF-32) and a BOM is
    dropped. A body that does not decode raises ``UnicodeDecodeError``: a payload
    error, not a network one.
    """
    # Rebuilt from the https literal so no other scheme can reach urlopen.
    address = url.removeprefix(HTTPS_PREFIX)
    if address == url:
        raise ValueError(f'only {HTTPS_PREFIX} URLs are fetched: {url!r}')
    try:
        body = urllib.request.urlopen(f'https://{address}', timeout=timeout_s).read()
    except _URLLIB_TRANSPORT_ERRORS as e:
        raise NetworkError(f'GET {url} failed: {e}') from e
    return body.decode(json.detect_encoding(body), 'surrogatepass')


@dataclass(frozen=True)
class FetchedBytes:
    """A body fetched as bytes, and the URL it came from after any redirect (``response.geturl()``)."""

    url: str
    body: bytes


def urllib_get_bytes(url: str, timeout_s: float, max_bytes: int, /) -> FetchedBytes:
    """GET with ``urllib.request.urlopen``, the body as bytes (F17's firmware download); https only, as ``urllib_get``.

    Reads at most ``max_bytes`` plus one byte: a longer body raises ``NetworkError``. The caller
    checks the final URL, since urllib follows redirects to any host.
    """
    address = url.removeprefix(HTTPS_PREFIX)
    if address == url:
        raise ValueError(f'only {HTTPS_PREFIX} URLs are fetched: {url!r}')
    try:
        response = urllib.request.urlopen(f'https://{address}', timeout=timeout_s)
        body = response.read(max_bytes + 1)
        final_url = response.geturl()
    except _URLLIB_TRANSPORT_ERRORS as e:
        raise NetworkError(f'GET {url} failed: {e}') from e
    if len(body) > max_bytes:
        raise NetworkError(f'GET {url}: the body is longer than {max_bytes} bytes')
    return FetchedBytes(url=final_url, body=body)


def requests_get(url: str, timeout_s: float, /) -> str:
    """GET with ``requests.get`` (the stdlib download); an HTTP error status raises ``NetworkError``.

    Returns ``response.text``, decoded by requests from the response charset.
    """
    try:
        response = requests.get(url, timeout=timeout_s)
        response.raise_for_status()
    except requests.exceptions.RequestException as e:
        raise NetworkError(f'GET {url} failed: {e}') from e
    return response.text
