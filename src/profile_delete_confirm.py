"""Find the profile folders a planned sync deletes, and the dialog text that asks first, without Tk.

Guardrail added in the data-loss pass: Save plans the sync
(``file_sync.plan_sync``), and when the plan deletes a ``profile_*`` folder
that the device has and the new backup does not (a profile deleted or renamed
in the editor), the GUI asks Yes/No before any device write. A rename is
planned as delete + create, so the text also lists the profiles the plan adds
and says that a rename looks this way.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

import sync_plan
from device_model import DuckyPadDevice
from shared import dp_file_op


__all__ = [
    'CONFIRM_TITLE',
    'MAX_LISTED',
    'PROFILE_FOLDER_PREFIX',
    'ProfileChanges',
    'confirm_delete_text',
    'profile_changes',
    'target_name',
]

CONFIRM_TITLE = 'Delete profiles?'
# Names listed per section before the rest is folded into a count.
MAX_LISTED = 12
# The sync whitelist matches this prefix case-insensitively (sync_plan.DUCKYPAD_FILE_WHITELIST).
PROFILE_FOLDER_PREFIX = 'profile_'

_ACTIONS = dp_file_op()
_DELETES = frozenset({_ACTIONS.delete_file, _ACTIONS.rmdir})
_RENAME_NOTE = (
    'A renamed profile is saved this way: the old name is removed and the new name added. '
    'If that is all you did, nothing is lost.'
)


@dataclass(frozen=True)
class ProfileChanges:
    """Profile names (folder name without ``profile_``) a plan removes from and adds to the device, sorted."""

    removed: tuple[str, ...]
    added: tuple[str, ...]

    @property
    def needs_confirm(self) -> bool:
        """True when the plan deletes at least one profile the device has."""
        return bool(self.removed)


def _profile_folder(op: dp_file_op) -> str | None:
    """The top-level ``profile_*`` folder ``op`` acts in (or is), else None.

    A root file op (``rmf PROFILE_INFO.TXT``, ``rmf profile_notes.txt``) is not
    a profile folder; only an op on a folder or inside one counts.
    """
    top, _, rest = sync_plan.op_rel_path(op).partition('/')
    if not rest and op.action not in {_ACTIONS.rmdir, _ACTIONS.mkdir}:
        return None
    return top if top.lower().startswith(PROFILE_FOLDER_PREFIX) else None


def _profile_name(folder: str) -> str:
    return folder[len(PROFILE_FOLDER_PREFIX) :]


def _names(folders: Iterable[str]) -> tuple[str, ...]:
    return tuple(_profile_name(folder) for folder in sorted(set(folders)))


def profile_changes(ops: Sequence[dp_file_op], model_root: str) -> ProfileChanges:
    """Profiles ``ops`` delete from the device (rmdir, or deletes inside), and top-level profile folders they create.

    A folder counts as removed only when the new tree at ``model_root`` has no
    entry of that exact name, so edits inside a kept profile never count. A
    profile folder emptied around a protected file (B4) counts: its keys go.
    """
    deleted_in: set[str] = set()
    added: list[str] = []
    for op in ops:
        folder = _profile_folder(op)
        if folder is None:
            continue
        if op.action in _DELETES:
            deleted_in.add(folder)
        elif op.action == _ACTIONS.mkdir and op.local_dir == '':
            added.append(folder)
    if deleted_in:
        model_names = {entry.name for entry in Path(model_root).iterdir()}
        deleted_in -= model_names
    return ProfileChanges(removed=_names(deleted_in), added=_names(added))


def _listed(names: Sequence[str], limit: int) -> list[str]:
    shown = [f'- {name}' for name in names[:limit]]
    hidden = len(names) - limit
    if hidden > 0:
        shown.append(f'...and {hidden} more')
    return shown


def confirm_delete_text(changes: ProfileChanges, target: str = 'duckyPad', limit: int = MAX_LISTED) -> str:
    """The Yes/No question for ``changes`` (``target``: 'duckyPad' or 'folder'), each list cut at ``limit``."""
    count = len(changes.removed)
    head = f'these {count} profiles' if count > 1 else 'this profile'
    sections = ['\n'.join([f'Save will delete {head} from the {target}:', *_listed(changes.removed, limit)])]
    if changes.added:
        sections.append('\n'.join(['and add:', *_listed(changes.added, limit)]))
        sections.append(_RENAME_NOTE)
    sections.append(
        'Yes: save and delete them.\n'
        f'No: cancel the save. Nothing on the {target} changes; your edits stay in the app and in the new backup.'
    )
    return '\n\n'.join(sections)


def target_name(device: DuckyPadDevice) -> str:
    """'folder' for local-folder mode, else 'duckyPad' (USB mass storage or HID)."""
    return 'folder' if device.connection_type == device.local_dir else 'duckyPad'
