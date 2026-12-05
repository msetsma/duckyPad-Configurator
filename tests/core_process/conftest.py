"""The core tests reuse the record fakes of ``tests/profile``, which is a plain folder of modules."""

import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from core_process.core_support import Peer


PROFILE_TESTS = str(Path(__file__).resolve().parents[1] / 'profile')
if PROFILE_TESTS not in sys.path:
    sys.path.insert(0, PROFILE_TESTS)


@pytest.fixture
def make_peer() -> Iterator[Callable[..., Peer]]:
    """Makes ``Peer``s and closes each one after the test."""
    peers: list[Peer] = []

    def make(**kwargs: Any) -> Peer:
        peers.append(Peer(**kwargs))
        return peers[-1]

    yield make
    for peer in peers:
        peer.close()
