"""Copy the device's current profile tree into app data before Save changes it.

Guardrail added in the data-loss pass. Save already writes the new model tree
to ``profile_backups/<name>/``; before the sync touches the device it now also
copies the tree the sync is about to change to ``<name>_device_before_save/``
next to it. The source is the sync's device root: the mounted drive of a
duckyPad Pro, the ``hid_dump`` mirror of a duckyPad 2020 (the card as dumped
at Connect or as left by the last Save), or the local folder.

Only the top-level names the sync may touch are copied
(``sync_plan.is_duckypad_file``: profile folders, ``profile_info.txt``,
``user_header.txt``, ``dpkm_*``...), each with everything inside it, so the
paths a load skipped (B4) are in the copy too. System folders and files an OS
puts at a drive root (``System Volume Information``, ``$RECYCLE.BIN``,
``.Trashes``, ``.Spotlight-V100``, ``.fseventsd``, dotfiles) and the
``keymaps`` folder are never whitelisted, so they are never copied.

Files whose content is unknown since a Save to a 2020 stopped are placeholders
in the mirror (``stopped_save``) and are left out (B148); the copy that the stopped Save made has the old ones.

A failed copy raises ``DeviceBackupError``; Save shows it and stops before any
device write. Old copies are deleted with their model backup after a finished Save (``backup_retention``).
"""

import os
import shutil
from dataclasses import dataclass
from pathlib import Path

from dpconfig.adapters.stopped_save import is_placeholder
from dpconfig.domain.domain_errors import DeviceBackupError
from dpconfig.domain.sync_plan import is_duckypad_file


__all__ = [
    'DEVICE_BACKUP_SUFFIX',
    'MAX_NAME_TRIES',
    'DeviceBackup',
    'back_up_device_tree',
    'backup_failed_text',
    'device_backup_path',
    'free_device_backup_path',
    'is_device_backup_name',
]

DEVICE_BACKUP_SUFFIX = '_device_before_save'
MAX_NAME_TRIES = 100


@dataclass(frozen=True)
class DeviceBackup:
    """A finished copy of ``source`` at ``destination``; ``entries`` are the top-level names copied, sorted."""

    source: str
    destination: str
    entries: tuple[str, ...]


def device_backup_path(new_backup_path: str) -> str:
    """Where the device's tree goes: next to the new backup, same name plus ``_device_before_save``."""
    return new_backup_path + DEVICE_BACKUP_SUFFIX


def free_device_backup_path(new_backup_path: str) -> str:
    """``device_backup_path``, or ``<name>_<n>_device_before_save`` (n = 2, 3...) when that is taken.

    Backup names have one-second resolution and Save writes into an existing
    backup folder, so two Saves in the same second share ``new_backup_path``.
    The device copy never merges into an older one, so the second Save gets a
    free name instead of failing. Past ``MAX_NAME_TRIES`` the plain path comes
    back and ``back_up_device_tree`` reports it as taken.
    """
    first = device_backup_path(new_backup_path)
    candidates = (f'{new_backup_path}_{n}{DEVICE_BACKUP_SUFFIX}' for n in range(2, MAX_NAME_TRIES + 2))
    return next((path for path in (first, *candidates) if not os.path.lexists(path)), first)


def is_device_backup_name(name: str) -> bool:
    """True for a backup folder name made by ``device_backup_path``."""
    return name.endswith(DEVICE_BACKUP_SUFFIX)


def _preposition(target: str) -> str:
    return 'in' if target == 'folder' else 'on'


def backup_failed_text(error: BaseException | None, target: str = 'duckyPad') -> str:
    """Dialog text when the copy failed (``target``: 'duckyPad' or 'folder')."""
    return (
        f'Could not back up the {target} before saving:\n\n{error}\n\n'
        f'Save stopped. Nothing {_preposition(target)} the {target} was changed; '
        'your edits stay in the app and in the new backup.'
    )


def _no_name_left_text(target: str) -> str:
    """Dialog text when every backup name is taken: Save makes one more copy each time a file changes meanwhile."""
    place = f'{_preposition(target)} the {target}'
    return (
        f'Save stopped: the files {place} kept changing while Save backed them up.\n\n'
        f'Nothing {place} was changed; your edits stay in the app and in the new backup.'
    )


def _top_level_entries(root: Path) -> list[Path]:
    return sorted((entry for entry in root.iterdir() if is_duckypad_file(entry.name)), key=lambda p: p.name)


def _copy_file(source: str | os.PathLike[str], destination: str | os.PathLike[str]) -> None:
    if not is_placeholder(Path(source)):
        shutil.copy2(source, destination)


def _copy_entry(entry: Path, destination: Path) -> None:
    if entry.is_dir():
        shutil.copytree(entry, destination / entry.name, copy_function=_copy_file)
    else:
        _copy_file(entry, destination / entry.name)


def back_up_device_tree(device_root: str, destination: str, target: str = 'duckyPad') -> DeviceBackup:
    """Copy the profile tree under ``device_root`` to the new folder ``destination``; reads the device only.

    Raises ``DeviceBackupError`` (dialog text) when ``device_root`` cannot be
    read, ``destination`` already exists (it is never merged into), or any copy
    fails. A partial copy is left in place.
    """
    root = Path(device_root)
    out = Path(destination)
    try:
        entries = _top_level_entries(root)
        out.mkdir(parents=True)
        for entry in entries:
            _copy_entry(entry, out)
    except (OSError, shutil.Error) as e:
        is_taken = isinstance(e, FileExistsError) and e.filename == str(out)
        raise DeviceBackupError(_no_name_left_text(target) if is_taken else backup_failed_text(e, target)) from e
    return DeviceBackup(source=device_root, destination=destination, entries=tuple(e.name for e in entries))
