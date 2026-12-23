"""The profile files in a folder with a digest of their text, so Save can tell what changed on disk (dpc-267)."""

import hashlib
from collections.abc import Iterator, Mapping
from pathlib import Path

from dpconfig.domain.sync_plan import is_duckypad_file


__all__ = ['DiskFiles', 'read_files']

DiskFiles = Mapping[str, str]  # '/' path relative to the folder: digest

_BUILT = ('.dsb', '.sps')  # the compiler and the firmware make these: nobody's edit is lost with one
_UNREADABLE = 'unreadable'


def _digest(path: Path) -> str:
    """Equal for CRLF and LF: Git may change the line endings of a file it checks out."""
    try:
        content = path.read_bytes()
    except OSError:
        return _UNREADABLE
    return hashlib.md5(content.replace(b'\r\n', b'\n'), usedforsecurity=False).hexdigest()


def _source_files(top: Path) -> Iterator[Path]:
    """The files a sync may replace or delete, without build output and hidden files; an unreadable folder has none."""
    for folder, dirs, names in top.walk():
        if folder == top:
            dirs[:] = filter(is_duckypad_file, dirs)
        for name in names:
            is_synced = folder != top or is_duckypad_file(name)
            if is_synced and not name.startswith('.') and not name.lower().endswith(_BUILT):
                yield folder / name


def read_files(root: str) -> DiskFiles:
    """The profile files under ``root``, each with the digest of its text."""
    top = Path(root)
    return {path.relative_to(top).as_posix(): _digest(path) for path in _source_files(top)}
