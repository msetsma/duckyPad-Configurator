"""Environment, repository-discovery, and macOS stub checks for system Git."""

import os
import posixpath
import subprocess
import sys
from collections.abc import Mapping, Sequence
from contextlib import suppress
from pathlib import Path
from typing import Protocol


__all__ = ['MACOS_MISSING_GIT', 'CommandRunner', 'is_macos_git_stub', 'may_be_in_git_repo']

MACOS_MISSING_GIT = (
    'Git is not installed. Run "xcode-select --install" in Terminal or install Git '
    '(for example with Homebrew), then refresh.'
)
_XCODE_SELECT_TIMEOUT_S = 5.0
_TRUTHY_GIT_VALUES = frozenset({'1', 'true', 'yes', 'on'})


class CommandRunner(Protocol):
    def __call__(
        self,
        args: Sequence[str],
        *,
        env: Mapping[str, str],
        input_bytes: bytes | None = None,
        timeout: float | None = None,
    ) -> subprocess.CompletedProcess[bytes]: ...


def _is_apple_usr_bin_git(binary: str) -> bool:
    if posixpath.normpath(binary.replace('\\', '/')) == '/usr/bin/git':
        return True
    if sys.platform == 'darwin':
        try:
            return os.path.realpath(binary) == '/usr/bin/git'
        except OSError:
            return False
    return False


def is_macos_git_stub(
    binary: str, *, platform: str, runner: CommandRunner, env: Mapping[str, str], timeout: float
) -> bool:
    """True on macOS when ``binary`` is Apple's ``/usr/bin/git`` shim and developer tools are absent."""
    if platform != 'darwin' or not _is_apple_usr_bin_git(binary):
        return False
    try:
        result = runner(['xcode-select', '-p'], env=env, timeout=min(timeout, _XCODE_SELECT_TIMEOUT_S))
    except (OSError, subprocess.TimeoutExpired):
        return True
    return result.returncode != 0 or not result.stdout.strip()


def _ceiling_dirs(env: Mapping[str, str]) -> frozenset[str]:
    raw = env.get('GIT_CEILING_DIRECTORIES', '')
    if not raw:
        return frozenset()
    dirs: set[str] = set()
    for entry in raw.split(os.pathsep):
        if not entry:
            break
        path = Path(entry)
        dirs.add(os.path.normcase(str(path.absolute())))
        with suppress(OSError):
            dirs.add(os.path.normcase(str(path.resolve())))
    return frozenset(dirs)


def _dir_has_git_marker(directory: Path) -> bool:
    if os.path.lexists(directory / '.git'):
        return True
    return (directory / 'HEAD').is_file() and (directory / 'objects').is_dir()


def _is_ceiling(directory: Path, ceilings: frozenset[str]) -> bool:
    if not ceilings:
        return False
    if os.path.normcase(str(directory)) in ceilings:
        return True
    with suppress(OSError):
        return os.path.normcase(str(directory.resolve())) in ceilings
    return False


def may_be_in_git_repo(folder: str, *, env: Mapping[str, str]) -> bool:
    """True when ``folder`` or an allowed ancestor has a ``.git`` entry (dir or file) or bare-repo markers.

    ``GIT_DIR`` is ignored because ``SystemGit._env`` strips it before launching Git.
    Any ``OSError`` while probing returns True so Git reports the real access error.
    """
    try:
        current = Path(folder).absolute()
        start_dev = current.stat().st_dev
        if _dir_has_git_marker(current):
            return True
    except OSError:
        return True
    ceilings = _ceiling_dirs(env)
    across_fs = env.get('GIT_DISCOVERY_ACROSS_FILESYSTEM', '').strip().lower() in _TRUTHY_GIT_VALUES
    while True:
        parent = current.parent
        if parent == current or _is_ceiling(parent, ceilings):
            return False
        try:
            if not across_fs and parent.stat().st_dev != start_dev:
                return False
            if _dir_has_git_marker(parent):
                return True
        except OSError:
            return True
        current = parent
