"""Undo of the last key swap or Remove key (F2 slice 4.10, checklist K10, edge cases KY-7 and KY-17).

One step, held by the core: ``move_key`` and ``remove_key`` record the edit, ``undo_key_edit``
reverses it, and ``State.key_undo`` tells the UI what Ctrl+Z would undo. A removed key keeps
its scripts here, which the UI never holds.

An edit stays undoable while its profile (the same object: a load or a duplicate makes new
ones) is selected, its slots are shown (B82: the core edits only shown slots) and its slot is
as the edit left it: the moved key still in the destination, the emptied slot still empty.
The editor drops one that is no longer undoable after each command, so a page turn or
another profile ends it for good.
"""

from collections.abc import Collection
from dataclasses import dataclass

from dpconfig.domain.duck_objs import dp_key, dp_profile
from dpconfig.entrypoints.core_process.protocol import KeyUndo


__all__ = ['KeyEdit', 'KeyRemoval', 'KeySwap', 'undo_view', 'undoable']


@dataclass(frozen=True)
class KeySwap:
    """``move_key`` moved the key in ``source`` of ``profile`` to ``destination``."""

    profile: dp_profile
    source: int
    destination: int


@dataclass(frozen=True)
class KeyRemoval:
    """``remove_key`` emptied ``slot`` of ``profile``; ``key`` is the removed key, scripts included."""

    profile: dp_profile
    slot: int
    key: dp_key


KeyEdit = KeySwap | KeyRemoval


def undoable(edit: KeyEdit | None, profile: dp_profile | None, shown: Collection[int]) -> KeyEdit | None:
    """``edit`` while it can still be undone in ``profile`` (the selected one) with ``shown`` slots, else None."""
    if edit is None or profile is not edit.profile:
        return None
    match edit:
        case KeySwap(source=source, destination=destination):
            still = source in shown and destination in shown and profile.keylist[destination] is not None
        case KeyRemoval(slot=slot):
            still = slot in shown and profile.keylist[slot] is None
    return edit if still else None


def undo_view(edit: KeyEdit | None) -> KeyUndo | None:
    """``State.key_undo`` for an undoable ``edit``."""
    match edit:
        case KeySwap(destination=destination):
            return KeyUndo(kind='swap', slot=destination)
        case KeyRemoval(slot=slot):
            return KeyUndo(kind='remove', slot=slot)
        case None:
            return None
