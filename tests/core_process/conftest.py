"""The core tests reuse the record fakes of ``tests/profile``, which is a plain folder of modules."""

import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from core_process import git_repos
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


@pytest.fixture(scope='session')
def published_template(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The folders of ``git_repos.make_published``, made once: tests copy them and never write here."""
    root = tmp_path_factory.mktemp('published')
    with pytest.MonkeyPatch.context() as patch:
        for name in git_repos.repo_variables():
            patch.delenv(name, raising=False)
        patch.setenv('GIT_CONFIG_NOSYSTEM', '1')
        patch.setenv('GIT_CONFIG_GLOBAL', str(root / 'gitconfig'))
        patch.setenv('PATH', git_repos.path_with_real_git())
        git_repos.write_settings(root / 'gitconfig')
        git_repos.make_published(root)
    return root
