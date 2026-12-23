"""Ask before Save replaces or deletes a file that changed on disk outside the app (dpc-267).

``Session.disk`` holds the files as the app last read or wrote them. Save compares them with the folder after its
last question and again after the backup, and only for the files its plan touches. The answer covers the files as they
are when it is given: a file that changes while the question is open is asked about again (dpc-fdl). Files are compared
by ``file_key``, so each has one record whatever the case of its name.
"""

from collections.abc import Callable, Iterable, Mapping, Sequence
from pathlib import PurePosixPath

from dpconfig.adapters.disk_files import DiskFiles
from dpconfig.domain.file_op import DpFileOp, FileAction
from dpconfig.domain.save_scope import file_key
from dpconfig.domain.sync_plan import SyncPlan, op_rel_path
from dpconfig.service_layer.profile_delete_confirm import listed_names
from dpconfig.service_layer.session import KnownFiles, Session
from dpconfig.service_layer.ui_ports import Buttons, SavePorts


__all__ = ['DISK_CHANGED_TITLE', 'back_up_and_confirm']

DISK_CHANGED_TITLE = 'Files changed on disk'
_TEXT = (
    'These files changed on disk since the app last read or saved them:\n{files}\n\n'
    'Save makes them match the app, so those changes are lost. The files as they are now go to the backup folder first.'
    '\n\nTo keep the changes on disk, cancel, then open the folder or pad copy again. '
    'That drops your unsaved edits in the app.'
)
_BUTTONS = Buttons(yes='Overwrite', no='Cancel save', danger=True)


def _paths(ops: Sequence[DpFileOp], *actions: FileAction) -> frozenset[str]:
    return frozenset(op_rel_path(op) for op in ops if op.action in actions)


def _keys(paths: Iterable[str]) -> frozenset[str]:
    return frozenset(map(file_key, paths))


def _within(path: str, places: frozenset[str]) -> bool:
    """``path`` is one of ``places``, which are ``file_key`` texts, or is inside one."""
    key = file_key(path)
    return key in places or any(str(parent) in places for parent in PurePosixPath(key).parents)


def _known_texts(files: DiskFiles) -> Mapping[str, frozenset[str]]:
    """The digests per file; two only when a case-sensitive disk had two spellings of its name at a load."""
    found: dict[str, frozenset[str]] = {}
    for path, digest in files.items():
        found[file_key(path)] = found.get(file_key(path), frozenset()) | {digest}
    return found


def _touched(ops: Sequence[DpFileOp], disk: DiskFiles) -> frozenset[str]:
    """The files that ``ops`` write or delete, as ``disk`` spells them: ``key3.txt`` may land in ``KEY3.TXT``."""
    spelled = {file_key(path): path for path in disk}

    def targets(action: FileAction) -> frozenset[str]:
        return frozenset(path if path in disk else spelled.get(file_key(path), path) for path in _paths(ops, action))

    deleted = targets(FileAction.DELETE_FILE)
    removed = _keys(_paths(ops, FileAction.RMDIR))
    return targets(FileAction.COPY_FILE) | {path for path in disk if path in deleted or _within(path, removed)}


def _outside_changes(ops: Sequence[DpFileOp], disk: DiskFiles, seen: Sequence[DiskFiles]) -> list[str]:
    """One line per file that ``ops`` replace, delete or bring back and that is on ``disk`` as in none of ``seen``."""
    known = [_known_texts(files) for files in seen]
    lines: list[str] = []
    for path in sorted(_touched(ops, disk)):
        key = file_key(path)
        text = disk.get(path)
        if not any(key not in files if text is None else text in files.get(key, ()) for files in known):
            lines.append(f'{path} ({"deleted" if text is None else "edited" if key in known[0] else "added"})')
    return lines


def _files_after(ops: Sequence[DpFileOp], known: DiskFiles, model: DiskFiles) -> DiskFiles:
    """What the app knows is on disk once ``ops`` ran; a file they leave alone stays as the app last knew it.

    No old record stays under another spelling of a file: its text would pass for the app's own at the next Save.
    """
    touched = _paths(ops, FileAction.COPY_FILE, FileAction.DELETE_FILE, FileAction.RMDIR)
    replaced = _keys((*touched, *model))
    return {**{path: digest for path, digest in known.items() if not _within(path, replaced)}, **model}


def _may_overwrite(ports: SavePorts, changes: Sequence[str]) -> bool:
    text = _TEXT.format(files='\n'.join(listed_names(changes)))
    if ports.dialogs.askyesno_warning(DISK_CHANGED_TITLE, text, buttons=_BUTTONS):
        return True
    ports.status.set('Save cancelled')
    return False


def back_up_and_confirm(
    state: Session, ports: SavePorts, plan: SyncPlan, back_up: Callable[[], bool]
) -> KnownFiles | None:
    """Run ``back_up`` and ask when ``plan`` would lose an outside change; None when Save must stop.

    Else ``Session.disk`` for after the sync. The folder is read once more after the backup: Save goes on only when
    the files it touches are still as they were backed up. Only for a folder on this computer: nothing else writes a
    connected duckyPad while the app uses it.
    """
    if state.device.connection_type != state.device.local_dir or not state.disk:
        return () if back_up() else None
    model = ports.deps.read_files(plan.model_root)
    seen = (*state.disk, model)
    backed_up: DiskFiles | None = None
    disk = ports.deps.read_files(plan.device_root)
    while backed_up is None or _outside_changes(plan.ops, disk, (backed_up,)):
        if changes := _outside_changes(plan.ops, disk, seen):
            if not _may_overwrite(ports, changes):
                return None
            seen = (*seen, disk)
        elif back_up():
            backed_up = disk
        else:
            return None
        disk = ports.deps.read_files(plan.device_root)
    return (_files_after(plan.ops, state.disk[-1], model),)
