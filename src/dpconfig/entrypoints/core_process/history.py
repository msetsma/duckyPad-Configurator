"""Undo and redo of the editor's model edits (owner round 2, items 20 and 35).

The core keeps the history: before a command that can change the profiles in place the editor takes a ``Snapshot``
(a deep copy of every profile, with the selection); after it, the step is kept when the model changed
(``model_snapshot.take_snapshot`` differs). ``undo`` puts the step's copy back and selects where the edit was;
``redo`` does the reverse. A new edit clears the redo list. ``LABELS`` must name every such command, the operation
Import too: an undo puts the whole list back, so it would also take away a change that made no step (dpc-1gy).

Text typed into one key coalesces: a name or script edit of the same slot right after another one (a key made on an
empty slot by its first letters is one) joins the step before it, so one undo outside the code editor takes a new
key away whole. Inside the code editor Ctrl+Z stays the editor's own text undo.

A load (another folder, a pad, a pad copy, a pull) replaces the list ``Session.profiles``; an edit, an undo and a
Save change that list in place, and a load that fails puts it back. So the history belongs to that list: ``follow``
drops the steps once another list is the model, and no load has to clear them (dpc-5be).
``State.history`` tells the page what Undo and Redo would do.
"""

import copy
from dataclasses import dataclass, replace

from dpconfig.domain.duck_objs import dp_profile
from dpconfig.entrypoints.core_process.protocol import (
    DuplicateKey,
    DuplicateProfile,
    EditHistory,
    ImportProfile,
    MoveKey,
    MoveProfile,
    MoveProfileTo,
    NewProfile,
    PasteKey,
    Record,
    RemoveKey,
    RemoveProfile,
    RenameKey,
    RenameProfile,
    ScriptTab,
    SetAllowAbort,
    SetDimUnused,
    SetDontRepeat,
    SetHalfstep,
    SetKeyColor,
    SetKeyCustomColor,
    SetKeydownColor,
    SetKeydownColorEnabled,
    SetLandscape,
    SetProfileColor,
    StoreScript,
)
from dpconfig.entrypoints.core_process.snippet_records import InsertSnippet
from dpconfig.service_layer.model_snapshot import ModelSnapshot


__all__ = ['LABELS', 'MAX_STEPS', 'NEW_KEY_LABEL', 'History', 'Snapshot', 'Step', 'Where', 'text_slot']

MAX_STEPS = 100

LABELS: dict[type[Record], str] = {
    NewProfile: 'new profile',
    DuplicateProfile: 'duplicate profile',
    ImportProfile: 'import profile',
    RenameProfile: 'rename profile',
    RemoveProfile: 'remove profile',
    MoveProfile: 'move profile',
    MoveProfileTo: 'move profile',
    SetProfileColor: 'profile color',
    SetKeydownColor: 'key-down color',
    SetKeydownColorEnabled: 'key-down color',
    SetDimUnused: 'dim unused keys',
    SetHalfstep: 'knob sensitivity',
    SetLandscape: 'rotate',
    MoveKey: 'move key',
    RenameKey: 'rename key',
    RemoveKey: 'remove key',
    PasteKey: 'paste key',
    DuplicateKey: 'duplicate key',
    InsertSnippet: 'insert snippet',
    SetKeyColor: 'key color',
    SetKeyCustomColor: 'key color',
    SetAllowAbort: 'allow abort',
    SetDontRepeat: "don't repeat",
    StoreScript: 'edit script',
}
NEW_KEY_LABEL = 'new key'


@dataclass(frozen=True)
class Where:
    """The selection to show after an undo or redo: the profile row, the key slot, the script tab and module page."""

    row: int | None
    slot: int | None
    tab: ScriptTab
    page: int


@dataclass(frozen=True)
class Snapshot:
    """Every profile (deep copies nobody else holds) and where the selection was."""

    profiles: tuple[dp_profile, ...]
    where: Where

    @staticmethod
    def take(profiles: list[dp_profile], where: Where) -> 'Snapshot':
        return Snapshot(profiles=tuple(copy.deepcopy(profiles)), where=where)


@dataclass(frozen=True)
class Step:
    """One edit: its label, the model before it, the selection after it, and the text slot it may coalesce with.

    ``before`` is None only for a text edit that joins the step before it (``History.joins``): no copy is taken.
    """

    label: str
    before: Snapshot | None
    after: Where
    text_slot: tuple[int, int] | None


def text_slot(command: Record) -> tuple[int, int] | None:
    """The (row, slot) a name or script edit types into; None for any other edit."""
    if isinstance(command, RenameKey | StoreScript):
        return command.profile, command.slot
    return None


class History:  # gate: mutable: the undo and redo lists of the loaded model; flow thread only
    """The undo and redo steps of one loaded model: the list ``Session.profiles`` as the last load made it."""

    __slots__ = ('_profiles', '_redo', '_undo')

    def __init__(self) -> None:
        self._profiles: list[dp_profile] | None = None
        self._undo: list[Step] = []
        self._redo: list[Step] = []

    def follow(self, profiles: list[dp_profile]) -> None:
        """Drop the steps of another list than ``profiles``, the model now: a load replaced it."""
        if profiles is not self._profiles:
            self._profiles = profiles
            self._undo.clear()
            self._redo.clear()

    def joins(self, slot: tuple[int, int] | None) -> bool:
        """A text edit of ``slot`` would join the last step: no redo waits and the last step typed into ``slot``."""
        return slot is not None and not self._redo and bool(self._undo) and self._undo[-1].text_slot == slot

    def record(self, step: Step, *, before: ModelSnapshot, after: ModelSnapshot) -> None:
        """Keep ``step`` when the model changed; a text edit of the slot the last step typed into joins it."""
        if before == after:
            return
        self._redo.clear()
        last = self._undo[-1] if self._undo else None
        if last is not None and step.text_slot is not None and last.text_slot == step.text_slot:
            self._undo[-1] = replace(last, after=step.after)
            return
        if step.before is None:
            return
        self._undo.append(step)
        del self._undo[:-MAX_STEPS]

    def pop_undo(self) -> Step | None:
        return self._undo.pop() if self._undo else None

    def pop_redo(self) -> Step | None:
        return self._redo.pop() if self._redo else None

    def push_redo(self, step: Step) -> None:
        self._redo.append(step)

    def push_undo(self, step: Step) -> None:
        self._undo.append(step)

    def view(self, profiles: list[dp_profile]) -> EditHistory:
        """``State.history`` while ``profiles`` is the model."""
        self.follow(profiles)
        return EditHistory(
            undo=self._undo[-1].label if self._undo else None, redo=self._redo[-1].label if self._redo else None
        )
