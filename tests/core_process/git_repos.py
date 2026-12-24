"""Fast real-Git set-up for the core tests: the real ``git.exe``, and a published folder copied from a template.

A process start is the cost of a Git test on Windows, and the app runs about eight for each button. Making and
publishing the first commit with the buttons took 64 of them before each test that only needs the result.
"""

import functools
import os
import shutil
import subprocess
import sys
from pathlib import Path

from dpconfig.adapters.git_cli import SystemGit


__all__ = ['copy_published', 'git', 'make_published', 'path_with_real_git', 'repo_variables', 'write_settings']

PRO_TREE = Path(__file__).resolve().parents[1] / 'fixtures/profile/trees/pro_small'  # what ``rig`` opens
SETTINGS = """[user]
\tname = Test
\temail = test@example.invalid
[core]
\tautocrlf = false
[commit]
\tgpgsign = false
[init]
\tdefaultBranch = main
"""


def git(folder: Path, *args: str) -> str:
    done = subprocess.run(['git', *args], cwd=folder, check=True, capture_output=True, text=True, encoding='utf-8')
    return done.stdout.strip()


@functools.cache
def repo_variables() -> tuple[str, ...]:
    """The variables that point Git at a repository, as in a hook."""
    return tuple(git(Path.cwd(), 'rev-parse', '--local-env-vars').split())


@functools.cache
def _program_folder() -> str | None:
    """The folder of the real ``git.exe`` on Windows, where the one on PATH only starts it as a second process."""
    if sys.platform != 'win32':
        return None
    folder = Path(git(Path.cwd(), '--exec-path')).parents[1] / 'bin'
    return str(folder) if (folder / 'git.exe').is_file() else None


def write_settings(path: Path) -> None:
    path.write_text(SETTINGS, encoding='utf-8', newline='')


def make_published(root: Path) -> None:
    """What Create, Commit and Push make of a Pro's folder: ``target``, its ``remote.git`` and a second clone, ``other``."""
    target = root / 'target'
    shutil.copytree(PRO_TREE, target)
    app_git = SystemGit()
    git(root, 'init', '--bare', 'remote.git')
    app_git.init(str(target))
    git(target, 'remote', 'add', 'origin', str(root / 'remote.git'))
    app_git.commit(str(target), 'First')
    app_git.push(str(target), 'origin')
    git(root, 'clone', 'remote.git', 'other')


def copy_published(template: Path, target: Path, root: Path) -> Path:
    """Give the open folder ``target`` the template's repository, with the remote and the clone in ``root``; the clone."""
    other = root / 'other'
    shutil.copytree(template / 'remote.git', root / 'remote.git')
    shutil.copytree(template / 'other', other)
    shutil.copytree(template / 'target' / '.git', target / '.git')
    shutil.copy2(template / 'target' / '.gitignore', target)
    for folder in (target, other):
        git(folder, 'remote', 'set-url', 'origin', str(root / 'remote.git'))
        git(folder, 'update-index', '--refresh')  # the copied files have other times than the index holds
    return other


def path_with_real_git() -> str:
    folder = _program_folder()
    return os.pathsep.join((folder, os.environ['PATH'])) if folder else os.environ['PATH']
