"""What a planned sync changes, by profile: the preview before a Save writes (F21) and the result line after it (F18 R9).

Read from the same plan Save applies (``domain.sync_plan``). ``profile_delete_confirm.profile_changes`` decides which
profiles the plan adds and removes, as for Save's delete question; every other profile folder the plan writes in,
deletes in or renames counts as changed.
"""

from dataclasses import dataclass

from dpconfig.domain.file_op import FileAction
from dpconfig.domain.sync_plan import SyncPlan, renamed_dirs
from dpconfig.service_layer.profile_delete_confirm import PROFILE_FOLDER_PREFIX, profile_changes, profile_folder
from dpconfig.service_layer.ui_ports import Buttons


__all__ = ['PREVIEW_TITLE', 'SaveChanges', 'preview_buttons', 'preview_text', 'save_changes']

PREVIEW_TITLE = 'Save these changes?'


@dataclass(frozen=True)
class SaveChanges:
    """Profile names a sync adds, changes and removes, each sorted; ``other``: it also writes or deletes files outside
    the profile folders (the profile list, the user header)."""

    added: tuple[str, ...]
    changed: tuple[str, ...]
    removed: tuple[str, ...]
    other: bool


def save_changes(plan: SyncPlan) -> SaveChanges:
    """What ``plan`` changes on the target. Lists the new backup's folder (``plan.model_root``) when it deletes."""
    profiles = profile_changes(plan.ops, plan.model_root)
    renamed = renamed_dirs(plan.ops)
    touched: set[str] = set()
    other = False
    for op in plan.ops:
        folder = _renamed_profile(op.device_path) if op.action == FileAction.RENAME_DIR else profile_folder(op)
        if folder is None:
            other = True
        else:
            touched.add(renamed.get(folder, folder)[len(PROFILE_FOLDER_PREFIX) :])
    changed = touched - set(profiles.added) - set(profiles.removed)
    return SaveChanges(added=profiles.added, changed=tuple(sorted(changed)), removed=profiles.removed, other=other)


def _renamed_profile(new_name: str) -> str | None:
    """The new name of a renamed top-level folder when it is a profile folder (as ``profile_folder``), else None."""
    return new_name if new_name.lower().startswith(PROFILE_FOLDER_PREFIX) else None


def preview_text(target: str) -> str:
    """The preview's line above its lists (F21); ``target``: 'duckyPad' or 'folder' (``target_name``)."""
    return f'Save makes the {target} match the app. Nothing is written until you press Save.'


def preview_buttons(changes: SaveChanges) -> Buttons:
    """Save and Cancel; Save is a danger button when the sync removes a profile."""
    return Buttons(yes='Save', no='Cancel', danger=bool(changes.removed))
