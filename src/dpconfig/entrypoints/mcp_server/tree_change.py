"""One tool call's file changes, made as one: all of them, or none (F4, docs/mcp-server.md §3).

``write_key``, ``clear_key`` and ``create_profile`` change several files. They hand ``apply`` the changes as a list
in a safe order. ``apply`` checks every path (``paths.writable``) and encodes every text before the first change, so
a refusal changes nothing. It then makes the changes in order, keeping on disk what takes each one back:

- ``Put`` writes the content to a new hidden file next to the target and flushes it to disk, copies the target's
  old content to a second one, then renames the new file onto the target: one atomic step per file.
- ``Remove`` renames the entry (a link itself, not its target) to a hidden name in its folder.
- ``MakeFolder`` makes one folder.

When a change fails, the ones before it are taken back in reverse order and the error is raised as it was: the tree
is as the call found it. When taking one back fails too, ``PartialChangeError`` names what each change left. Once
every change is in, the hidden files are deleted. A hidden file (``.<name>.<random>.tmp``) is never read by the load
(``sync_plan.is_duckypad_file``), so one left behind changes nothing the app reads.

Every change to the disk goes through ``_new_file``, ``_rename``, ``_delete``, ``_make_folder`` and
``_delete_folder``; ``tests/mcp_server/test_write_faults.py`` fails each call in turn.
"""

import logging
import os
import shutil
import stat
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from dpconfig.adapters.text_io import TEXT_ENCODING
from dpconfig.entrypoints.mcp_server import paths
from dpconfig.entrypoints.mcp_server.paths import Workspace


__all__ = ['Applied', 'Change', 'MakeFolder', 'PartialChangeError', 'Put', 'Remove', 'apply']

logger = logging.getLogger(__name__)

# The process umask, read once at import (single-threaded then): a written file gets the mode open() would give it.
_UMASK = os.umask(0)
os.umask(_UMASK)


@dataclass(frozen=True)
class Put:
    """Write ``content`` to the file ``path``, through its links; text as UTF-8 with every ``\\n`` kept (B54)."""

    path: Path
    content: str | bytes


@dataclass(frozen=True)
class Remove:
    """Delete the entry ``path``: a link goes, not the file it leads to."""

    path: Path


@dataclass(frozen=True)
class MakeFolder:
    """Make the folder ``path``; its parent exists, or an earlier change makes it."""

    path: Path


type Change = Put | Remove | MakeFolder


@dataclass(frozen=True)
class Applied:
    """The paths under the root that ``apply`` wrote (``Put``) and deleted (``Remove``), in the order given."""

    written: tuple[str, ...]
    deleted: tuple[str, ...]


class PartialChangeError(OSError):
    """A change that failed part way and could not all be taken back; the message names what each change left."""


@dataclass(frozen=True)
class _Step:
    """A checked change: its path as refusals name it, the path it acts on, and a ``Put``'s bytes."""

    change: Change
    shown: str
    target: Path
    data: bytes = b''


@dataclass(frozen=True)
class _Done:
    """A change made, and the hidden file that takes it back.

    ``kept`` is the old content of a ``Put`` over a file, or a ``Remove``'s moved entry; None for a new file or
    folder, which is taken back by deleting it.
    """

    step: _Step
    kept: Path | None


def apply(ws: Workspace, changes: Sequence[Change]) -> Applied:
    """Make ``changes`` in order, all of them or none (module docstring)."""
    steps = [_checked(ws, change) for change in changes]
    _discard(*(item.kept for item in _make_all(ws, steps) if item.kept is not None))
    return Applied(
        written=tuple(step.shown for step in steps if isinstance(step.change, Put)),
        deleted=tuple(step.shown for step in steps if isinstance(step.change, Remove)),
    )


def _make_all(ws: Workspace, steps: Sequence[_Step]) -> list[_Done]:
    """Make every step in order; when one fails, take back those made before it and raise."""
    done: list[_Done] = []
    for step in steps:
        try:
            item = _make(step)
        except BaseException as e:
            _take_back(ws, done, step, e)
            raise
        done.append(item)
    return done


def _checked(ws: Workspace, change: Change) -> _Step:
    """The step for ``change`` after the root, drive and app-data checks; a refusal raises ``RefusedError``."""
    shown = paths.relative(ws, change.path)
    real = paths.writable(ws, change.path, shown)
    if isinstance(change, Put):
        content = change.content
        return _Step(change, shown, real, content.encode(TEXT_ENCODING) if isinstance(content, str) else content)
    return _Step(change, shown, change.path if isinstance(change, Remove) else real)


def _make(step: _Step) -> _Done:
    if isinstance(step.change, Put):
        return _put(step)
    if isinstance(step.change, Remove):
        return _Done(step, _move_aside(step.target))
    _make_folder(step.target)
    return _Done(step, None)


def _put(step: _Step) -> _Done:
    """Rename a new file onto the target, after keeping a copy of the old one; on failure both new files go."""
    target = step.target
    new = _new_file(target, step.data)
    kept: Path | None = None
    try:
        if target.is_file():
            kept = _new_file(target, target.read_bytes())
            shutil.copymode(target, kept)  # an undo gives the file back with the mode it had
        _rename(new, target)
    except BaseException:
        _discard(new, *([] if kept is None else [kept]))
        raise
    return _Done(step, kept)


def _move_aside(entry: Path) -> Path:
    """Rename ``entry`` to a new hidden name in its folder and return that name."""
    aside = _new_file(entry, b'')
    try:
        _rename(entry, aside)
    except BaseException:
        _discard(aside)
        raise
    return aside


def _take_back(ws: Workspace, done: Sequence[_Done], failed: _Step, error: BaseException) -> None:
    """Undo ``done`` in reverse order; raise ``PartialChangeError`` when an undo fails too."""
    left = [text for text in (_undo(ws, item) for item in reversed(done)) if text is not None]
    if left:
        raise PartialChangeError(
            f'{_verb(failed.change)} {failed.shown} failed ({paths.shorten(ws, _reason(error))}), and undoing the changes made '
            f'before it failed too. Left in the tree: {"; ".join(left)}. Every other file is as it was. Tell the '
            'user; list_profiles and read_profile show how the app reads the tree now.'
        ) from error


def _verb(change: Change) -> str:
    if isinstance(change, Put):
        return 'Writing'
    return 'Deleting' if isinstance(change, Remove) else 'Making'


def _undo(ws: Workspace, item: _Done) -> str | None:
    """Take back one change: None when done, else what it left, for ``PartialChangeError``."""
    step, kept = item.step, item.kept
    try:
        if kept is not None:
            _rename(kept, step.target)
        elif isinstance(step.change, MakeFolder):
            _delete_folder(step.target)
        else:
            _delete(step.target)
    except OSError as e:
        return f'{_left(ws, item)} ({paths.shorten(ws, _reason(e))})'
    return None


def _left(ws: Workspace, item: _Done) -> str:
    """What a change that could not be taken back left in the tree."""
    step, kept = item.step, item.kept
    if isinstance(step.change, MakeFolder):
        return f'{step.shown} is a new folder'
    if kept is None:
        return f'{step.shown} is a new file'
    held = paths.relative(ws, kept)
    if isinstance(step.change, Remove):
        return f'{step.shown} is deleted (its content is in {held})'
    return f'{step.shown} has the new content (its old content is in {held})'


def _reason(error: BaseException) -> str:
    return (error.strerror if isinstance(error, OSError) else None) or str(error) or type(error).__name__


def _discard(*hidden: Path) -> None:
    """Delete the server's own hidden files.

    One that cannot be deleted is logged and left: the load never reads it, and failing the call for it would
    report a change as failed that is in, or hide the error that stopped one.
    """
    for path in hidden:
        _discard_one(path)


def _discard_one(path: Path) -> None:
    try:
        _delete_hidden(path)
    except OSError as e:
        logger.warning('could not delete the hidden file %s: %s', path, e)


def _delete_hidden(path: Path) -> None:
    """Delete a hidden file, a read-only one too (Windows refuses to delete one until it is writable)."""
    try:
        _delete(path)
    except PermissionError:
        path.chmod(stat.S_IREAD | stat.S_IWRITE)
        _delete(path)


# --- the disk changes; the tests fail each call in turn ---


def _new_file(beside: Path, data: bytes) -> Path:
    """A new hidden file ``.<name>.<random>.tmp`` next to ``beside`` holding ``data``, on disk before it returns.

    The data is flushed (``fsync``) so a rename onto a target leaves the old file or the new one, whole, even after
    a crash. The file gets the mode ``open()`` would give a new file. On failure no file is left.
    """
    fd, name = tempfile.mkstemp(prefix=f'.{beside.name}.', suffix='.tmp', dir=beside.parent)
    path = Path(name)
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        path.chmod(0o666 & ~_UMASK)
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return path


def _rename(source: Path, target: Path) -> None:
    """Rename ``source`` onto ``target`` in one step, replacing a file there (``os.replace``)."""
    source.replace(target)


def _delete(path: Path) -> None:
    path.unlink()


def _make_folder(path: Path) -> None:
    path.mkdir()


def _delete_folder(path: Path) -> None:
    """Delete an empty folder; one that is not empty stays (``os.rmdir``)."""
    path.rmdir()
