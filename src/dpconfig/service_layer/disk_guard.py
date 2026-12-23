"""Ask before Save replaces or deletes a file that changed on disk outside the app (dpc-267).

``Session.disk`` holds the files as the app last read or wrote them. Save compares them with the folder after its
last question, and only for the files its plan touches. The answer covers the files as they are when it is given:
a file that changes while the question is open is asked about again (dpc-fdl).
"""

from collections.abc import Mapping, Sequence
from pathlib import PurePosixPath

from dpconfig.adapters.disk_files import DiskFiles
from dpconfig.domain.file_op import DpFileOp, FileAction
from dpconfig.domain.save_scope import file_key
from dpconfig.domain.sync_plan import SyncPlan, op_rel_path
from dpconfig.service_layer.profile_delete_confirm import listed_names
from dpconfig.service_layer.session import KnownFiles, Session
from dpconfig.service_layer.ui_ports import Buttons, SavePorts


__all__ = ['DISK_CHANGED_TITLE', 'confirm_overwrite']

DISK_CHANGED_TITLE = 'Files changed on disk'
_TEXT = (
    'Another program changed these files since the app last read or saved them:\n{files}\n\n'
    'Save makes them match the app, so those changes are lost. The files as they are now go to the backup folder first.'
    '\n\nTo keep the changes on disk, cancel, then open the folder or pad copy again. '
    'That drops your unsaved edits in the app.'
)
_BUTTONS = Buttons(yes='Overwrite', no='Cancel save', danger=True)


def _paths(ops: Sequence[DpFileOp], *actions: FileAction) -> frozenset[str]:
    return frozenset(op_rel_path(op) for op in ops if op.action in actions)


def _within(path: str, places: frozenset[str]) -> bool:
    """``path`` is one of ``places`` or is inside one."""
    return path in places or any(str(parent) in places for parent in PurePosixPath(path).parents)


def _by_file(files: DiskFiles) -> Mapping[str, frozenset[str]]:
    """The digests per file. Windows and macOS keep an old spelling such as ``KEY3.TXT`` when Save writes ``key3.txt``."""
    found: dict[str, frozenset[str]] = {}
    for path, digest in files.items():
        found[file_key(path)] = found.get(file_key(path), frozenset()) | {digest}
    return found


def _same(texts: frozenset[str], known: frozenset[str]) -> bool:
    return texts <= known if texts else not known


def _outside_changes(ops: Sequence[DpFileOp], disk: DiskFiles, seen: Sequence[DiskFiles]) -> list[str]:
    """One line per file that ``ops`` replace, delete or bring back and that is on ``disk`` as in none of ``seen``."""
    deletes = _paths(ops, FileAction.DELETE_FILE, FileAction.RMDIR)
    touched = _paths(ops, FileAction.COPY_FILE) | {path for path in disk if _within(path, deletes)}
    now, *known = (_by_file(files) for files in (disk, *seen))
    lines: list[str] = []
    for path in sorted(touched):
        key = file_key(path)
        texts = now.get(key, frozenset())
        if not any(_same(texts, files.get(key, frozenset())) for files in known):
            lines.append(f'{path} ({"deleted" if not texts else "edited" if key in known[0] else "added"})')
    return lines


def _files_after(ops: Sequence[DpFileOp], known: DiskFiles, model: DiskFiles) -> DiskFiles:
    """What the app knows is on disk once ``ops`` ran; a file they leave alone stays as the app last knew it."""
    touched = _paths(ops, FileAction.COPY_FILE, FileAction.DELETE_FILE, FileAction.RMDIR)
    return {**{path: digest for path, digest in known.items() if not _within(path, touched)}, **model}


def confirm_overwrite(state: Session, ports: SavePorts, plan: SyncPlan) -> KnownFiles | None:
    """Ask when ``plan`` would lose an outside change; ``Session.disk`` for after the sync, None when cancelled.

    Only for a folder on this computer: nothing else writes a connected duckyPad while the app uses it.
    """
    if state.device.connection_type != state.device.local_dir or not state.disk:
        return ()
    model = ports.deps.read_files(plan.model_root)
    seen = (*state.disk, model)
    disk = ports.deps.read_files(plan.device_root)
    while changes := _outside_changes(plan.ops, disk, seen):
        text = _TEXT.format(files='\n'.join(listed_names(changes)))
        if not ports.dialogs.askyesno_warning(DISK_CHANGED_TITLE, text, buttons=_BUTTONS):
            ports.status.set('Save cancelled')
            return None
        seen = (*seen, disk)
        disk = ports.deps.read_files(plan.device_root)
    return (_files_after(plan.ops, state.disk[-1], model),)
