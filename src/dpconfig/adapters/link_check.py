"""Find symlinks and junctions: for the folder deletes (B101) and for what Save refuses (folders B108, files B110)."""

import os
from collections.abc import Iterator
from pathlib import Path

from dpconfig.domain.dp_constants import profile_info_dot_txt
from dpconfig.domain.save_scope import SaveScope
from dpconfig.domain.sync_plan import is_duckypad_file


__all__ = ['is_link', 'linked_files', 'linked_profile_dirs']

_PROFILE_FOLDER_PREFIX = 'profile_'


def is_link(path: Path) -> bool:
    """True for a symlink or a Windows junction; raises OSError when the OS does not say.

    ``is_symlink`` and ``is_junction`` may answer False on an error, so ``lstat`` runs first.
    """
    path.lstat()
    return path.is_symlink() or path.is_junction()


def _is_profile_folder_name(name: str) -> bool:
    folded = name.lower().strip()
    return is_duckypad_file(name) and folded.startswith(_PROFILE_FOLDER_PREFIX) and folded != profile_info_dot_txt


def linked_profile_dirs(device_root: str) -> tuple[str, ...]:
    """Sorted names of the ``profile_*`` folders in ``device_root`` that are symlinks or junctions (B108).

    The sync reads, deletes and writes through such a link. A link whose target
    is gone counts; a link to a file and ``profile_info.txt`` do not. Empty when ``device_root`` is not
    a folder; raises OSError when it cannot be read.
    """
    root = Path(device_root)
    if not device_root or not root.is_dir():
        return ()
    entries = [entry for entry in root.iterdir() if _is_profile_folder_name(entry.name)]
    return tuple(sorted(entry.name for entry in entries if is_link(entry) and not entry.is_file()))


def _file_links(folder: Path, prefix: str, scope: SaveScope) -> Iterator[str]:
    """``scandir`` answers from the listing, so a Pro's card is not asked about every file."""
    with os.scandir(folder) as entries:
        for entry in entries:
            rel_path = prefix + entry.name
            if entry.is_symlink() or entry.is_junction():
                if scope.may_touch(rel_path) and not Path(entry).is_dir():
                    yield rel_path
            elif entry.is_dir() and scope.may_enter(rel_path):
                yield from _file_links(Path(entry), rel_path + '/', scope)


def linked_files(device_root: str, scope: SaveScope) -> tuple[str, ...]:
    """Sorted '/' paths of the files in ``device_root`` that are links and that Save could write or delete (B110).

    A link whose target is gone counts; a link to a folder does not, and is
    never entered. Empty when ``device_root`` is not a folder; raises OSError
    when it or a folder Save changes cannot be read.
    """
    root = Path(device_root)
    if not device_root or not root.is_dir():
        return ()
    return tuple(sorted(_file_links(root, '', scope)))
