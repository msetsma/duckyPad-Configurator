"""Network guard: no test in this directory may reach the internet.

Every test gets urlopen and requests.get replaced by a stub that fails loudly.
Tests that need a response patch these again with their own fake.
"""

import urllib.request

import pytest
import requests


class NetworkBlockedError(AssertionError):
    """Raised when a test reaches for the real network."""


def _blocked(*args: object, **kwargs: object) -> object:
    raise NetworkBlockedError(f'network access blocked in tests: {args!r} {kwargs!r}')


@pytest.fixture(autouse=True)
def block_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Replace the two network entry points the app uses."""
    monkeypatch.setattr(urllib.request, 'urlopen', _blocked)
    monkeypatch.setattr(requests, 'get', _blocked)
