"""The messages a Save sends while it runs: its steps, what its sync changes before (F21) and after (F18 R9).

Part of the message contract: ``protocol`` re-exports every name here, and the
TypeScript types are generated from ``protocol``. Kept apart only to keep ``protocol`` short.
"""

from enum import StrEnum
from typing import Literal

from dpconfig.entrypoints.core_process.records import Record


__all__ = ['SavePreview', 'SaveResult', 'SaveStep', 'SaveStepName']


class SaveStepName(StrEnum):
    """A step of Save the UI shows (F18 R9). ``backup`` writes the new backup and copies the target's files next to
    it, ``write`` makes the target equal to the backup, ``eject`` and ``reboot`` follow on a duckyPad."""

    COMPILE = 'compile'
    BACKUP = 'backup'
    WRITE = 'write'
    EJECT = 'eject'
    REBOOT = 'reboot'


class SaveStep(Record):
    """Save started ``step``. ``steps`` are the steps a Save to this target runs when it ends well, in order."""

    type: Literal['save_step'] = 'save_step'
    step: SaveStepName
    steps: tuple[SaveStepName, ...]


class SaveResult(Record):
    """What Save's sync changed on the target, sent once it ended: the profile names it added, changed and removed,
    each sorted; ``other``: it also changed files outside the profile folders (the profile list, the user header)."""

    type: Literal['save_result'] = 'save_result'
    added: tuple[str, ...]
    changed: tuple[str, ...]
    removed: tuple[str, ...]
    other: bool


class SavePreview(Record):
    """What Save's sync will change on the target, shown before it writes (F21, ``QuestionKind.SAVE_PREVIEW``): the
    profile names it adds, changes and removes, each sorted; ``other``: it also changes files outside the profile
    folders (the profile list, the user header). ``pad_changed``: at Deploy (F8), the profiles changed on the
    duckyPad since the last Deploy, which Deploy replaces (the device backup keeps them); empty for a Save."""

    added: tuple[str, ...]
    changed: tuple[str, ...]
    removed: tuple[str, ...]
    other: bool
    pad_changed: tuple[str, ...] = ()
