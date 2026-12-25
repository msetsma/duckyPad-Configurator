"""Git's time limit in the tests: it runs out when Git has reached the slow step, however busy the computer is."""

import subprocess
import time
from pathlib import Path

import pytest

from dpconfig.adapters import git_cli


__all__ = ['LIMIT_S', 'run_out_once_there']

LIMIT_S = 3  # only named in the message: the marker file decides when it is over
_GIVE_UP_S = 60


def run_out_once_there(monkeypatch: pytest.MonkeyPatch, marker: Path) -> None:
    """The limit of a commit or merge is over as soon as its hook or filter has made ``marker``."""

    class Limited(subprocess.Popen[bytes]):
        def wait(self, timeout: float | None = None) -> int:
            if timeout != LIMIT_S:
                return super().wait(timeout)
            give_up = time.monotonic() + _GIVE_UP_S
            while not marker.exists() and self.poll() is None and time.monotonic() < give_up:
                time.sleep(0.02)
            return super().wait(0.1)

    monkeypatch.setattr(git_cli, '_HOOK_TIMEOUT_S', LIMIT_S)
    monkeypatch.setattr(subprocess, 'Popen', Limited)
