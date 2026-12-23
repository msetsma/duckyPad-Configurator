"""Run a list of planned ``DpFileOp`` sync ops (from ``sync_plan``).

Two executors, one per connection type:

- ``apply_ops_msc``: plain filesystem ops, for a duckyPad Pro mounted as USB
  mass storage and for a local folder.
- ``apply_ops_hid``: HID file commands, for a duckyPad 2020 (one handle for the
  whole list).

Both run the ops in list order and stop at the first error. Neither rolls back
(the planner puts writes before removals, B10). The HID executor checks every
reply (B9) and closes its handle when an op raises (step 5); the MSC executor
raises ``SyncDeleteError`` when a delete fails (B56).

B113: the 2020 answers ERROR for every failed ``CREATE_DIR``, an existing folder
included, so the HID executor then looks on the card (``_reuse_folder``). B119:
it also answers ERROR for every failed ``DELETE_DIR``, a missing folder included
(``_require_gone``). Each op also runs in the local mirror of the card, so the
plan of a Save after a stopped one starts from what is on the card.
"""

import logging
import os
import shutil
import tempfile
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import replace
from functools import partial
from itertools import islice
from pathlib import Path

import hid

from dpconfig.adapters import dp20_dumpsd, hid_op, hid_open, hid_transport, stopped_save
from dpconfig.adapters.link_check import is_link
from dpconfig.adapters.progress_report import ProgressCallback, report_progress
from dpconfig.domain.domain_errors import (
    DeviceError,
    DeviceReplyError,
    DeviceUnreachableError,
    FolderTakenError,
    MirrorUpdateError,
    NameTakenError,
    SyncDeleteError,
)
from dpconfig.domain.dp_constants import MAX_KEY_COUNT
from dpconfig.domain.file_op import DpFileOp, FileAction
from dpconfig.domain.profile_names import name_key
from dpconfig.domain.sync_plan import CONFIG_FILE_NAME, STATE_SPS_NAME, op_rel_path


__all__ = ['apply_ops_hid', 'apply_ops_msc', 'delete_tree']

logger = logging.getLogger(__name__)

# FatFs results of OPEN_FILE_FOR_READING; a missing folder answers FR_NO_PATH (5) instead.
_FR_OK = 0
_FR_NO_FILE = 4
_FR_NO_PATH = 5
_KEY_FILE_SUFFIXES = ('.txt', '.dsb', '-release.txt', '-release.dsb')


def _delete_failed(path: Path, error: OSError) -> SyncDeleteError:
    return SyncDeleteError(f'Could not delete {path}\n\n{error}')


def _remove_dir_or_link(path: Path) -> None:
    """Remove an empty folder, or a symlink or junction to a folder without following it."""
    if path.is_symlink():
        path.unlink()
    else:
        path.rmdir()


def _unlink_listed(path: Path) -> None:
    """Remove the file ``path`` that a listing of its folder found; one already gone is fine while the folder is there.

    B181 (fixed): macOS removes a file's AppleDouble ``._<name>`` file on a FAT card together with
    the file, after the listing named both. A folder that is gone too (a drive unplugged) still fails (B56).
    """
    try:
        path.unlink()
    except FileNotFoundError:
        if not path.parent.is_dir():
            raise


def _try_delete(path: Path, remove: Callable[[Path], None], errors: list[OSError]) -> None:
    try:
        remove(path)
    except OSError as e:
        errors.append(e)


def _delete_content(path: Path, errors: list[OSError]) -> None:
    """Delete everything inside the folder ``path``, sub-folders first; a link has no content of its own.

    ``os.walk`` lists one level per call: its own bottom-up walk enters junctions (B101).
    """
    try:
        if is_link(path):
            return
    except OSError as e:
        errors.append(e)
        return
    for folder, dirs, files in islice(os.walk(path, onerror=errors.append), 1):
        for name in dirs:
            _delete_content(Path(folder) / name, errors)
        for name in files:
            _try_delete(Path(folder) / name, _unlink_listed, errors)
        for name in dirs:
            _try_delete(Path(folder) / name, _remove_dir_or_link, errors)


def delete_tree(path: Path) -> None:
    """Remove the folder ``path``, going on past entries the OS refuses, then raise for the first one.

    B101 (fixed): a symlink or junction, ``path`` itself or inside it, is removed
    as a link; nothing outside ``path`` is deleted. Not ``shutil.rmtree``: it
    drops FileNotFoundError before ``onexc``, so a drive that vanishes
    mid-delete could end in "Done!" (B56).
    """
    errors: list[OSError] = []
    _delete_content(path, errors)
    _try_delete(path, _remove_dir_or_link, errors)
    if errors:
        raise _delete_failed(path, errors[0]) from errors[0]


def _delete_planned(root: Path, path: Path) -> None:
    """Delete the file or folder ``path`` under ``root`` for an ``rmf``/``rmdir`` op.

    A ``path`` already gone is fine; a ``root`` that is gone (a Pro drive
    unplugged or unmounted mid-sync, a local folder removed) is not.

    B56 (fixed): was the old ``shared.delete_path``, which ignored every error, so a
    file the OS refused to delete (read-only, locked, drive gone) stayed and
    Save still ended in "Done!". A failure now raises ``SyncDeleteError``.
    """
    if not root.is_dir():
        raise SyncDeleteError(f'Could not delete {path}\n\n{root} is no longer there.')
    if path.is_dir():
        delete_tree(path)
        return
    try:
        path.unlink(missing_ok=True)
    except OSError as e:
        raise _delete_failed(path, e) from e


def _rename_dir(old: Path, new: Path) -> None:
    """Rename a folder whose files are all written; only its spelling changes (B118).

    Not fatal while the folder is there: the firmware and the load find it under
    both spellings (the load only when no other folder has that ``folder_key``),
    and the next Save plans the rename again. Linux ignores a rename only in case
    on a mounted FAT drive.
    """
    try:
        old.rename(new)
    except OSError as e:
        if not old.is_dir():
            raise
        logger.warning('%s keeps its name, %s: %s', old, new.name, e)


def _copy_file(source: Path, target: Path) -> None:
    """Copy ``source`` over ``target``; ``shutil.copy`` would write into a folder of that name (dpc-vnk).

    The plan had no folder there: it came after the plan, for example while a question of Save was open.
    """
    if target.is_dir():
        raise NameTakenError(
            f'{target} is a folder now, so its file was not written. The Save stopped part way.\n\n'
            'Move or rename that folder.'
        )
    shutil.copy(source, target)


def _apply_op_msc(item: DpFileOp) -> None:
    source = Path(item.source_parent) / item.source_path
    if item.action == FileAction.MKDIR:
        source.mkdir(parents=True, exist_ok=True)
    elif item.action == FileAction.DELETE_FILE and source.is_dir() and not is_link(source):
        logger.warning('%s is a folder now, so there is no file to delete', source)  # dpc-vnk: not the app's folder
    elif item.action in {FileAction.RMDIR, FileAction.DELETE_FILE}:
        _delete_planned(Path(item.source_parent), source)
    elif item.action == FileAction.RENAME_DIR:
        _rename_dir(source, Path(item.device_parent) / item.device_path)
    elif item.action == FileAction.COPY_FILE:
        _copy_file(source, Path(item.device_parent) / item.device_path)


def apply_ops_msc(op_list: Sequence[DpFileOp], progress: ProgressCallback | None = None) -> None:
    """Apply ``op_list`` with direct file operations, reporting ``Saving: <path>`` per op. Unknown actions do nothing."""
    for item in op_list:
        logger.debug('%s', item)
        report_progress(progress, f'Saving: {item.source_path}')
        _apply_op_msc(item)


def _new_folder_files(folder: str, op_list: Sequence[DpFileOp]) -> dict[str, Path]:
    """The card path (``/profile_X/key1.txt``) and the local file of each copy into ``folder``."""
    copies = {
        hid_op.make_hid_file_path(op): Path(op.source_parent) / op.source_path
        for op in op_list
        if op.action == FileAction.COPY_FILE
    }
    return {path: source for path, source in copies.items() if path.startswith(f'{folder}/')}


def _open_result(path: str, myh: hid_transport.HidHandle) -> int:
    """The FatFs result of opening ``path`` for reading; BUSY looks like ``FR_INT_ERR`` (2)."""
    frame = hid_transport.make_frame(hid_transport.HID_COMMAND_OPEN_FILE_FOR_READING, hid_transport.text_payload(path))
    return hid_transport.exchange(myh, frame, f'looking for {path}')[2]


def _require_gone(item: DpFileOp, myh: hid_transport.HidHandle, failure: DeviceReplyError) -> None:
    """Raise ``failure`` of rmdir ``item`` unless the card says that the folder does not exist (B119).

    A Save that stopped may have removed it. Only ``FR_NO_PATH`` for a file in it
    proves that; the firmware cuts a longer path, so its answer proves nothing.
    """
    folder = hid_op.make_hid_file_path(item)
    path = f'{folder}/{CONFIG_FILE_NAME}'
    if len(path) > hid_transport.HID_READ_FILE_PATH_SIZE_MAX or _open_result(path, myh) != _FR_NO_PATH:
        raise failure
    logger.info('%s is not on the card any more', folder)


def _is_on_card(path: str, myh: hid_transport.HidHandle, failure: DeviceReplyError) -> bool:
    """Whether the file ``path`` exists; raises ``failure`` when its folder does not, or the card cannot tell."""
    result = _open_result(path, myh)
    if result not in {_FR_OK, _FR_NO_FILE}:
        raise failure
    return result == _FR_OK


def _holds_other_files(
    folder: str, files: Mapping[str, Path], myh: hid_transport.HidHandle, failure: DeviceReplyError
) -> bool:
    """Whether ``folder`` is another profile, or has a key file that the copies ``files`` would leave there.

    The firmware runs any ``.dsb`` it finds. ``config.txt`` is this profile's when
    it equals the new one or is the start of it (a Save stopped inside the file).
    """
    config_path = f'{folder}/{CONFIG_FILE_NAME}'
    if _is_on_card(config_path, myh, failure):
        try:
            on_card = dp20_dumpsd.hid_dump_file(config_path, myh)
        except DeviceUnreachableError:
            raise
        except DeviceError as e:
            raise failure from e
        if config_path not in files or not files[config_path].read_bytes().startswith(on_card):
            return True
    key_files = (f'{folder}/key{n}{suffix}' for n in range(1, MAX_KEY_COUNT + 1) for suffix in _KEY_FILE_SUFFIXES)
    return any(_is_on_card(path, myh, failure) for path in key_files if path not in files)


def _is_live_folder(item: DpFileOp, op_list: Sequence[DpFileOp]) -> bool:
    """Whether the card takes the folder of mkdir ``item`` for one the mirror holds or the plan deletes (in).

    FatFs ignores case, and dots and spaces after a name (``name_key``), so a rename
    of ``Work`` to ``Work.`` creates the old folder, and the plan then removes it.
    """
    mirrored = {entry.name for entry in Path(item.source_parent).iterdir()}
    deletes = (op for op in op_list if op.action in {FileAction.RMDIR, FileAction.DELETE_FILE})
    deleted_in = {op_rel_path(op).partition('/')[0] for op in deletes}
    return name_key(item.source_path) in {name_key(name) for name in mirrored | deleted_in}


def _reuse_folder(
    item: DpFileOp, op_list: Sequence[DpFileOp], myh: hid_transport.HidHandle, failure: DeviceReplyError
) -> None:
    """Go on after ``CREATE_DIR`` failed when the folder is what a stopped Save left; else raise (B113).

    The mirror does not have this folder, so nobody saw its files and no backup
    may hold them (B4): nothing is deleted but the firmware's state file, and a
    folder that holds anything the copies would not replace is left alone.
    A folder the mirror does have, under another spelling, is never reused.
    """
    try:
        is_live = _is_live_folder(item, op_list)
    except OSError as e:
        raise failure from e
    if is_live:
        raise failure
    folder = hid_op.make_hid_file_path(item)
    if _holds_other_files(folder, _new_folder_files(folder, op_list), myh, failure):
        raise FolderTakenError(
            f'The SD card already has a folder {folder} with other files in it, which were not loaded. '
            'Save did not change that folder.'
        ) from failure
    logger.info('%s is on the card already; writing the profile into it', folder)
    hid_op.do_hid_fileop(
        replace(item, action=FileAction.DELETE_FILE, source_path=f'{item.source_path}/{STATE_SPS_NAME}'), myh
    )


def _apply_op_hid(item: DpFileOp, op_list: Sequence[DpFileOp], myh: hid_transport.HidHandle) -> bool:
    """Send ``item``; True when its folder was on the card already, with files of a stopped Save (``_reuse_folder``)."""
    target = Path(item.device_parent) / item.device_path
    try:
        hid_op.do_hid_fileop(item, myh, partial(stopped_save.mark_opened, target))
    except DeviceReplyError as e:
        if item.action == FileAction.MKDIR:
            _reuse_folder(item, op_list, myh, e)
            return True
        if item.action != FileAction.RMDIR:
            raise
        _require_gone(item, myh, e)
    return False


def _mark_unknown(item: DpFileOp) -> None:
    """Before ``item`` is sent: give the files it changes content in the mirror that no model has.

    When the op then fails, the card may hold the old state, the new one or a mix.
    The next plan writes or deletes there again, also for another model. Files keep
    their names, because a plan only deletes files that the mirror lists. A failed
    mkdir stays out of the mirror (``_reuse_folder``).
    """
    target = Path(item.device_parent) / item.device_path
    if item.action == FileAction.COPY_FILE:
        stopped_save.mark_unknown(target)
    elif item.action in {FileAction.DELETE_FILE, FileAction.RMDIR}:
        files = target.rglob('*') if target.is_dir() else [target]
        for path in [file for file in files if file.is_file()]:
            stopped_save.mark_unknown(path)


def _mirror_reused_folder(item: DpFileOp, op_list: Sequence[DpFileOp]) -> None:
    """Add the reused folder of mkdir ``item`` to the mirror: each file the plan copies there may be on the card.

    Without ``config.txt``, so the folder counts as unfinished (B114). It is renamed
    into place: when that fails the mirror has no such folder, and the next Save checks the card again.
    """
    root = Path(item.source_parent)
    names = [Path(path).name for path in _new_folder_files(hid_op.make_hid_file_path(item), op_list)]
    with tempfile.TemporaryDirectory(dir=root.parent, ignore_cleanup_errors=True) as temp_dir:
        folder = Path(temp_dir) / 'folder'
        folder.mkdir()
        for name in names:
            if name != CONFIG_FILE_NAME:
                stopped_save.mark_unknown(folder / name)
        folder.rename(root / item.source_path)


def _update_mirror(item: DpFileOp, change: Callable[[], None]) -> None:
    try:
        change()
    except (OSError, SyncDeleteError) as e:
        path = Path(item.device_parent) / item.device_path
        raise MirrorUpdateError(
            f'Could not update the local copy of the SD card:\n{path}\n\n{e}\n\n'
            'The Save stopped part way. '
            'Close any program that uses this file, check that the disk is not full, then press Save again.'
        ) from e


def _apply_op_and_mirror(item: DpFileOp, op_list: Sequence[DpFileOp], myh: hid_transport.HidHandle) -> None:
    _update_mirror(item, partial(_mark_unknown, item))
    is_reused = _apply_op_hid(item, op_list, myh)
    _update_mirror(item, partial(_mirror_reused_folder, item, op_list) if is_reused else partial(_apply_op_msc, item))


@contextmanager
def _unreachable() -> Iterator[None]:
    try:
        yield
    except OSError as e:
        raise DeviceUnreachableError(f'The computer lost the connection to the duckyPad ({e}).') from e


class _SaveHandle:
    """An open ``hid.device`` whose OS errors are ``DeviceUnreachableError``s: hidapi says only "read error" (B152)."""

    def __init__(self, handle: hid_transport.HidHandle) -> None:
        self._handle = handle

    def write(self, buff: Sequence[int], /) -> int:
        with _unreachable():
            return self._handle.write(buff)

    def read(self, max_length: int, timeout_ms: int = 0, /) -> list[int]:
        with _unreachable():
            return self._handle.read(max_length, timeout_ms)


def apply_ops_hid(hid_path: bytes, op_list: Sequence[DpFileOp], progress: ProgressCallback | None = None) -> None:
    """Send ``op_list`` to the duckyPad at ``hid_path``, reporting ``Saving: <path>`` per op.

    B9 (fixed in step 5): a reply other than OK, a silent device or a device
    that stays busy raises a ``DeviceError`` and stops the sync there. The
    handle is closed either way. A folder rename (``RENAME_DIR``) sends nothing:
    the firmware has no such command and finds the folder under both spellings.

    The ops' device paths are the local mirror of the card, and it follows every
    op (B119); when it cannot, the sync stops with ``MirrorUpdateError``. A Save after
    a stopped one would otherwise take a folder that is gone for one that is still
    there, and report success.
    """
    myh = hid.device()
    with _unreachable():
        hid_open.open_path(myh, hid_path)
    handle = _SaveHandle(myh)
    try:
        for item in op_list:
            logger.debug('%s', item)
            report_progress(progress, f'Saving: {item.source_path}')
            _apply_op_and_mirror(item, op_list, handle)
    finally:
        myh.close()
