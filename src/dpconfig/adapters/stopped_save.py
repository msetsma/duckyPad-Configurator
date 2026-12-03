"""What a Save that stopped left: placeholders in the mirror of a 2020's card, and protected files it wrote over (B148).

``sync_exec`` gives every file it is about to change on the card placeholder
content in the local mirror (B119), so the next plan writes or deletes there
again. Once the card has opened the file for writing, its old content is gone;
``mark_opened`` notes that. A placeholder is no file of the card: it is never
copied into a backup (``device_backup``).

A Save may write over a file that the load left out (B4). When it then stops,
``is_written_over`` tells from the content on the target whether the write
began. Without that proof the file may still be the user's, and stays protected.
"""

import logging
from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path

from dpconfig.domain.file_op import FileAction
from dpconfig.domain.sync_plan import SyncPlan, op_rel_path, respell_path


__all__ = ['ProtectedWrite', 'is_placeholder', 'is_written_over', 'mark_opened', 'mark_unknown', 'protected_writes']

_logger = logging.getLogger(__name__)

_UNKNOWN_CONTENT = b'\x00 A Save stopped while it changed this file on the card.'
_OPENED_CONTENT = _UNKNOWN_CONTENT + b' Its old content is gone.'


@dataclass(frozen=True)
class ProtectedWrite:
    """A planned copy over the protected file ``path`` (as the load named it): the content before it and the new one."""

    path: str
    old: bytes
    new: bytes


def mark_unknown(path: Path) -> None:
    """Give the mirror's file ``path`` content that no model has: the card's version is about to change."""
    path.write_bytes(_UNKNOWN_CONTENT)


def mark_opened(path: Path) -> None:
    """Note in the placeholder ``path`` that the card truncated the file.

    Only appends, so when it fails the file is still a placeholder; then nothing is released.
    """
    try:
        with path.open('ab') as placeholder:
            placeholder.write(_OPENED_CONTENT.removeprefix(_UNKNOWN_CONTENT))
    except OSError as e:
        _logger.warning('%s is not marked as opened: %s', path, e)


def is_placeholder(path: Path) -> bool:
    """Whether the file ``path`` holds placeholder content; ``OSError`` when it cannot be read."""
    with path.open('rb') as file:
        return file.read(len(_UNKNOWN_CONTENT)) == _UNKNOWN_CONTENT


def _names(root: Path) -> list[str]:
    return [entry.name for entry in root.iterdir()]


def protected_writes(plan: SyncPlan, protected: Collection[str]) -> tuple[ProtectedWrite, ...]:
    """The copies of ``plan`` over a ``protected`` file; empty when the target cannot be read."""
    copies = {
        op_rel_path(op): Path(op.source_parent) / op.source_path for op in plan.ops if op.action == FileAction.COPY_FILE
    }
    root = Path(plan.device_root)
    found: list[ProtectedWrite] = []
    try:
        names = _names(root) if protected else []
        for path in sorted(protected):
            on_target = respell_path(path, names)
            if on_target in copies and (root / on_target).is_file():
                old, new = (root / on_target).read_bytes(), copies[on_target].read_bytes()
                found.append(ProtectedWrite(path, old=old, new=new))
    except OSError as e:
        _logger.warning('the protected files of %s stay protected: %s', root, e)
        return ()
    return tuple(found)


def is_written_over(root_path: str, write: ProtectedWrite) -> bool:
    """Whether the target at ``root_path`` proves that ``write`` began: its file holds the new content or the start of it.

    A drive that was unplugged may hold anything else there. That, like a file
    the user put there since, is no proof.
    """
    root = Path(root_path)
    try:
        path = root / respell_path(write.path, _names(root))
        if path.is_symlink():
            return False
        current = path.read_bytes()
    except OSError as e:
        _logger.info('no proof that %s was written over: %s', write.path, e)
        return False
    return current == _OPENED_CONTENT or (current != write.old and write.new.startswith(current))
