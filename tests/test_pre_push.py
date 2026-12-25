"""``tools/pre-push`` runs its checks once for the same files, and again as soon as a file changes or a check fails."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parent.parent


def _bash() -> str:
    """Git's own bash: the ``bash`` on a Windows PATH can be the one of WSL."""
    git = shutil.which('git')
    beside = [Path(git).resolve().parents[up] / 'bin' / 'bash.exe' for up in (1, 2)] if git else []
    found = next((str(path) for path in beside if path.is_file()), None) or shutil.which('bash')
    if found is None:
        pytest.skip('no bash')
    return found


class Checkout:
    """A small repository with the script, and a stub ``uv`` that logs each run of the checks."""

    def __init__(self, root: Path) -> None:
        self.repo = root / 'repo'
        self.log = root / 'runs.log'
        tools = root / 'bin'
        for folder in (self.repo / 'tools', self.repo / 'docs', tools):
            folder.mkdir(parents=True)
        shutil.copyfile(ROOT / 'tools' / 'pre-push', self.repo / 'tools' / 'pre-push')
        stub = tools / 'uv'
        stub.write_text('#!/bin/sh\necho run >>"$RUNS_LOG"\nexit "${CHECKS_EXIT:-0}"\n', encoding='utf-8', newline='\n')
        stub.chmod(0o755)
        self.env = {**os.environ, 'PATH': f'{tools}{os.pathsep}{os.environ["PATH"]}', 'RUNS_LOG': self.log.as_posix()}
        self.git('init', '-q', '-b', 'master')
        self.write('first')
        self.commit()
        self.git('update-ref', 'refs/remotes/origin/master', 'HEAD')

    def git(self, *args: str) -> None:
        command = [
            shutil.which('git') or 'git',
            '-c',
            'core.hooksPath=',
            '-c',
            'user.name=t',
            '-c',
            'user.email=t@t',
            *args,
        ]
        subprocess.run(command, cwd=self.repo, check=True, capture_output=True, env=self.env)

    def write(self, text: str) -> None:
        (self.repo / 'docs' / 'a.md').write_text(f'{text}\n', encoding='utf-8', newline='\n')

    def commit(self) -> None:
        self.git('add', '-A')
        self.git('commit', '-q', '-m', 'change')

    def check(self, **env: str) -> int:
        """Run the script; returns its exit code."""
        command = [_bash(), 'tools/pre-push']
        return subprocess.run(
            command, cwd=self.repo, env={**self.env, **env}, check=False, capture_output=True
        ).returncode

    @property
    def runs(self) -> int:
        return len(self.log.read_text(encoding='utf-8').splitlines()) if self.log.exists() else 0


@pytest.fixture
def checkout(tmp_path: Path) -> Checkout:
    return Checkout(tmp_path)


def test_a_passed_run_counts_for_the_commit_of_the_same_files(checkout: Checkout) -> None:
    checkout.write('second')
    assert checkout.check() == 0
    checkout.commit()
    assert checkout.check() == 0
    assert checkout.runs == 1


def test_changed_files_are_checked_again(checkout: Checkout) -> None:
    checkout.write('second')
    checkout.check()
    checkout.write('third')
    checkout.check()
    assert checkout.runs == 2


def test_a_failed_run_is_not_remembered(checkout: Checkout) -> None:
    checkout.write('second')
    assert checkout.check(CHECKS_EXIT='1') != 0
    assert checkout.check() == 0
    assert checkout.runs == 2


def test_the_checks_can_be_run_again_on_request(checkout: Checkout) -> None:
    checkout.write('second')
    checkout.check()
    checkout.check(PREPUSH_AGAIN='1')
    assert checkout.runs == 2
