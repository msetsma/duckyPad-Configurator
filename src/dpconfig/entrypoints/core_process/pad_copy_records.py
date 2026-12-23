"""F8's commands and views: pad copies, Deploy, the Deploy line and the unsaved marks.

Part of the message contract: ``protocol`` re-exports every name here, and the
TypeScript types are generated from ``protocol``. Kept apart only to keep ``protocol`` short.
"""

from typing import Annotated, ClassVar, Literal

from pydantic import Field

from dpconfig.entrypoints.core_process.records import CommandKind, Record


__all__ = [
    'ConnectDiff',
    'Deploy',
    'DeployLineView',
    'LibraryCopyView',
    'NewPadCopy',
    'OpenPadCopy',
    'PadCopyView',
    'ProfileMarksView',
    'RenamePadCopy',
    'SetDeployPreview',
    'SetLibraryRoot',
    'UnsavedMarksView',
]

PadName = Annotated[str, Field(min_length=1, max_length=64)]


class Deploy(Record):
    """Write the open pad copy to its duckyPad (F8 §4), through every check and question of Save.

    Unsaved edits are saved into the copy first; a Save that fails or is cancelled stops Deploy. The
    scan looks only for the copy's pad: none found shows "Connect failed" and writes nothing. Then
    the questions of a Save to a duckyPad (``Delete profiles?``, the stale key files, ``save_preview``
    with ``SavePreview.pad_changed``), the device backup, the sync, the reboot. The editor stays on the
    copy. Refused with a ``showerror`` when no linked copy is open, or its files did not load after a pull.
    """

    kind: ClassVar[CommandKind] = CommandKind.OPERATION
    name: Literal['deploy'] = 'deploy'


class OpenPadCopy(Record):
    """Open the pad copy whose folder under ``pads/`` is ``folder`` (F8 §6); asks about unsaved edits first."""

    kind: ClassVar[CommandKind] = CommandKind.OPERATION
    name: Literal['open_pad_copy'] = 'open_pad_copy'
    folder: str


class NewPadCopy(Record):
    """ "New pad copy": an empty copy of ``model`` named ``name`` (the model's name when null), then open it."""

    kind: ClassVar[CommandKind] = CommandKind.OPERATION
    name: Literal['new_pad_copy'] = 'new_pad_copy'
    model: Literal['pro', '2020']
    pad_name: PadName | None = None


class RenamePadCopy(Record):
    """ "Rename pad copy": the open copy's name (``pad.json``); its folder keeps its name."""

    kind: ClassVar[CommandKind] = CommandKind.OPERATION
    name: Literal['rename_pad_copy'] = 'rename_pad_copy'
    pad_name: PadName


class SetLibraryRoot(Record):
    """Settings "Profile library folder" (F8 §1): the folder of the pad copies; null for the default.

    The page sends it at every start. While nothing is open, the core then reopens the copy that
    ``last_open.json`` names under that folder (F8 §8). It moves and deletes nothing.
    """

    kind: ClassVar[CommandKind] = CommandKind.OPERATION
    name: Literal['set_library_root'] = 'set_library_root'
    path: str | None = None


class SetDeployPreview(Record):
    """Settings "Show Deploy preview" (F8 S4): whether Deploy shows what it will change and waits for an OK.

    The core starts with it on; this replaces it for every later Deploy until the core ends
    (``State.settings``). Off, Deploy still shows the preview when the pad changed since the last
    Deploy. It needs nothing loaded.
    """

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['set_deploy_preview'] = 'set_deploy_preview'
    on: bool


class LibraryCopyView(Record):
    """One row of the pad list (F8 §6): a copy under ``<library>/pads/``. ``pad_name`` and ``model`` are null
    when its ``pad.json`` is missing or unreadable; ``serial`` is null until a pad is linked, and
    ``last_deploy`` (ISO 8601) until a Deploy finished."""

    folder: str
    pad_name: str | None
    model: Literal['pro', '2020'] | None
    serial: str | None
    last_deploy: str | None


class PadCopyView(Record):
    """The open pad copy: its ``folder`` name under ``pads/``, ``pad_name``, ``model``, the pad's ``serial``
    (null until its first Connect links it) and when it was last deployed (ISO 8601, null for never)."""

    folder: str
    pad_name: str
    model: Literal['pro', '2020']
    serial: str | None
    last_deploy: str | None


class DeployLineView(Record):
    """The status bar's Deploy line (F8 §7): ``on_pad``, ``not_deployed`` (``profiles`` differ from the pad as
    the last Deploy left it), ``pad_changed`` (since the last Deploy) or ``never_deployed``."""

    state: Literal['on_pad', 'not_deployed', 'pad_changed', 'never_deployed']
    profiles: int


class ProfileMarksView(Record):
    """One row of the profile list: ``changed`` since the copy was saved, and its changed key ``slots``."""

    changed: bool
    slots: tuple[int, ...]


class UnsavedMarksView(Record):
    """The unsaved marks (F8 §7): a row per ``State.profile_names`` row, the ``removed`` profiles, an edited
    ``header``, and ``count`` ("N unsaved": marked rows, removed profiles and the header)."""

    profiles: tuple[ProfileMarksView, ...]
    removed: int
    header: bool
    count: int


class ConnectDiff(Record):
    """Connect's ``connect_diff`` question (F8 §3, case D): the profiles changed on the duckyPad and in the copy
    since the last Deploy, and the ones only on one side; each list is cut at 12 with "and N more"."""

    changed_on_pad: tuple[str, ...]
    only_on_pad: tuple[str, ...]
    only_in_copy: tuple[str, ...]
    changed_in_copy: tuple[str, ...]
