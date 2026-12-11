"""Find the profile folders a planned sync deletes, and the dialog text that asks first.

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

from dpconfig.domain import sync_plan
from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.domain.file_op import DpFileOp, FileAction
from dpconfig.service_layer.ui_ports import Buttons


__all__ = [
    'CONFIRM_TITLE',
    'MAX_LISTED',
    'PROFILE_FOLDER_PREFIX',
    'ProfileChanges',
    'confirm_delete_buttons',
    'confirm_delete_text',
    'listed_names',
    'profile_changes',
    'profile_folder',
    'target_name',
]

CONFIRM_TITLE = 'Delete profiles?'
MAX_LISTED = 12
PROFILE_FOLDER_PREFIX = 'profile_'
_CANCEL_SAVE = 'Cancel save'

_DELETES = frozenset({FileAction.DELETE_FILE, FileAction.RMDIR})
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


def profile_folder(op: DpFileOp) -> str | None:
    """The top-level ``profile_*`` folder ``op`` acts in (or is), else None.

    A root file op (``rmf PROFILE_INFO.TXT``, ``rmf profile_notes.txt``) is not
    a profile folder; only an op on a folder or inside one counts.
    """
    top, _, rest = sync_plan.op_rel_path(op).partition('/')
    if not rest and op.action not in {FileAction.RMDIR, FileAction.MKDIR}:
        return None
    return top if top.lower().startswith(PROFILE_FOLDER_PREFIX) else None


def _profile_name(folder: str) -> str:
    return folder[len(PROFILE_FOLDER_PREFIX) :]


def _names(folders: Iterable[str]) -> tuple[str, ...]:
    return tuple(_profile_name(folder) for folder in sorted(set(folders)))


def profile_changes(ops: Sequence[DpFileOp], model_root: str) -> ProfileChanges:
    """Profiles ``ops`` delete from the device (rmdir, or deletes inside), and top-level profile folders they create.

    A folder counts as removed only when the new tree at ``model_root`` has no
    entry of that exact name and the plan does not rename it (B118), so edits inside a kept profile never count. A
    profile folder emptied around a protected file (B4) counts: its keys go.
    """
    deleted_in: set[str] = set()
    added: list[str] = []
    for op in ops:
        folder = profile_folder(op)
        if folder is None:
            continue
        if op.action in _DELETES:
            deleted_in.add(folder)
        elif op.action == FileAction.MKDIR and op.local_dir == '':
            added.append(folder)
    if deleted_in:
        model_names = {entry.name for entry in Path(model_root).iterdir()}
        deleted_in -= model_names | set(sync_plan.renamed_dirs(ops))
    return ProfileChanges(removed=_names(deleted_in), added=_names(added))


def listed_names(names: Sequence[str], limit: int = MAX_LISTED) -> list[str]:
    """One dialog line per name, cut at ``limit`` with a line that counts the rest."""
    shown = [f'- {name}' for name in names[:limit]]
    hidden = len(names) - limit
    if hidden > 0:
        shown.append(f'...and {hidden} more')
    return shown


def confirm_delete_text(changes: ProfileChanges, target: str = 'duckyPad', limit: int = MAX_LISTED) -> str:
    """The question for ``changes`` (``target``: 'duckyPad' or 'folder'), each list cut at ``limit``."""
    count = len(changes.removed)
    head = f'these {count} profiles' if count > 1 else 'this profile'
    sections = ['\n'.join([f'Save will delete {head} from the {target}:', *listed_names(changes.removed, limit)])]
    if changes.added:
        sections.append('\n'.join(['and add:', *listed_names(changes.added, limit)]))
        sections.append(_RENAME_NOTE)
    sections.append(
        f'{confirm_delete_buttons(changes).yes}: save and delete them.\n'
        f'{_CANCEL_SAVE}: nothing on the {target} changes; your edits stay in the app and in the new backup.'
    )
    return '\n\n'.join(sections)


def confirm_delete_buttons(changes: ProfileChanges) -> Buttons:
    """The question's buttons: "Delete 3 profiles", or "Cancel save"."""
    count = len(changes.removed)
    return Buttons(yes=f'Delete {count} profile{"s" if count > 1 else ""}', no=_CANCEL_SAVE, danger=True)


def target_name(device: DuckyPadDevice) -> str:
    """'folder' for local-folder mode, else 'duckyPad' (USB mass storage or HID)."""
    return 'folder' if device.connection_type == device.local_dir else 'duckyPad'
