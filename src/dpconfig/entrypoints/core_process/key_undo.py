"""Undo of the last key swap, Remove key or paste (F2 slice 4.10, checklist K10, edge cases KY-7 and KY-17; F22b).

One step, held by the core: ``move_key``, ``remove_key`` and ``paste_key`` record the edit, ``undo_key_edit``
reverses it, and ``State.key_undo`` tells the UI what Ctrl+Z would undo. A removed key keeps
its scripts here, which the UI never holds.

An edit stays undoable while its profile (the same object: a load or a duplicate makes new
ones) is selected, its slots are shown (B82: the core edits only shown slots) and its slots
hold what the edit left: after a swap the same key objects in both slots (a key made in an
emptied source ends it), after a removal the emptied slot still empty, after a paste the
pasted key object still in its slot and still as pasted (an edit of it ends the undo, so an undo
never throws away a name or script typed since).
The editor drops one that is no longer undoable after each command, so a page turn or
another profile ends it for good.
"""

from collections.abc import Collection
from dataclasses import dataclass

from dpconfig.domain.duck_objs import dp_key, dp_profile
from dpconfig.domain.key_clip import KeyClip, copy_key
from dpconfig.entrypoints.core_process.protocol import KeyUndo


__all__ = ['KeyEdit', 'KeyPaste', 'KeyRemoval', 'KeySwap', 'undo_view', 'undoable']


@dataclass(frozen=True)
class KeySwap:
    """``move_key`` moved the key in ``source`` of ``profile`` to ``destination``.

    ``at_source`` and ``at_destination`` are the keys the move left in the two slots (``at_source`` None for an
    empty slot); the swap stays undoable only while both slots hold exactly these.
    """

    profile: dp_profile
    source: int
    destination: int
    at_source: dp_key | None
    at_destination: dp_key


@dataclass(frozen=True)
class KeyRemoval:
    """``remove_key`` emptied ``slot`` of ``profile``; ``key`` is the removed key, scripts included."""

    profile: dp_profile
    slot: int
    key: dp_key


@dataclass(frozen=True)
class KeyPaste:
    """``paste_key`` put ``pasted``, made from ``clip``, in ``slot`` of ``profile``; ``replaced`` is the key it replaced.

    ``replaced`` is None for an empty slot.
    """

    profile: dp_profile
    slot: int
    clip: KeyClip
    pasted: dp_key
    replaced: dp_key | None


KeyEdit = KeySwap | KeyRemoval | KeyPaste


def undoable(edit: KeyEdit | None, profile: dp_profile | None, shown: Collection[int]) -> KeyEdit | None:
    """``edit`` while it can still be undone in ``profile`` (the selected one) with ``shown`` slots, else None."""
    if edit is None or profile is not edit.profile:
        return None
    match edit:
        case KeySwap(source=source, destination=destination, at_source=at_source, at_destination=at_destination):
            still = (
                source in shown
                and destination in shown
                and profile.keylist[source] is at_source
                and profile.keylist[destination] is at_destination
            )
        case KeyRemoval(slot=slot):
            still = slot in shown and profile.keylist[slot] is None
        case KeyPaste(slot=slot, clip=clip, pasted=pasted):
            still = slot in shown and profile.keylist[slot] is pasted and copy_key(profile, slot) == clip
    return edit if still else None


def undo_view(edit: KeyEdit | None) -> KeyUndo | None:
    """``State.key_undo`` for an undoable ``edit``."""
    match edit:
        case KeySwap(destination=destination):
            return KeyUndo(kind='swap', slot=destination)
        case KeyRemoval(slot=slot):
            return KeyUndo(kind='remove', slot=slot)
        case KeyPaste(slot=slot):
            return KeyUndo(kind='paste', slot=slot)
        case None:
            return None
