"""The base of every message record, the command kinds and the editor's commands (F2 phase 3).

Part of the message contract: ``protocol`` re-exports every name here, and the
TypeScript types are generated from ``protocol``. Kept apart only to keep ``protocol`` short.
"""

from enum import StrEnum
from typing import Annotated, ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field


__all__ = [
    'CheckScript',
    'CommandKind',
    'CopyKey',
    'DuplicateKey',
    'DuplicateProfile',
    'FetchStdlib',
    'HexColor',
    'MoveKey',
    'MoveProfile',
    'MoveProfileTo',
    'NewProfile',
    'OpenAppFolder',
    'OpenLink',
    'PasteKey',
    'Record',
    'Redo',
    'RemoveKey',
    'RemoveProfile',
    'RenameKey',
    'RenameProfile',
    'SelectKey',
    'SelectProfile',
    'SelectTab',
    'SetAllowAbort',
    'SetBackupKeep',
    'SetDimUnused',
    'SetDontRepeat',
    'SetHalfstep',
    'SetKeyColor',
    'SetKeyCustomColor',
    'SetKeydownColor',
    'SetKeydownColorEnabled',
    'SetLandscape',
    'SetProfileColor',
    'SetSavePreview',
    'StoreHeader',
    'StoreScript',
    'TurnPage',
    'Undo',
]


class Record(BaseModel):
    """Every message and part of one: frozen and strict; an unknown field or a coerced value (``true`` as an id) is an error."""

    model_config = ConfigDict(frozen=True, extra='forbid', strict=True)


class CommandKind(StrEnum):
    """How the core runs a command.

    ``QUERY`` is answered at once, also during an operation. ``EDIT`` changes the
    model on the flow thread and is refused while an operation runs.
    ``OPERATION`` (Connect, Save, ...) runs on the flow thread, one at a time; while
    it runs, every edit and operation is refused, never queued.
    """

    QUERY = 'query'
    EDIT = 'edit'
    OPERATION = 'operation'


# --- editor commands (kind EDIT) -------------------------------------------------------
# Each runs one editor handler (``profile_list_flow``, ``key_grid_flow``,
# ``key_config_flow``, ``script_editor_flow``, the header editor) on the selected
# profile and key of the core (``State.selected_profile``, ``State.selected_key``),
# with the value the UI holds taken from the command. A command that
# names a profile or slot that does not exist, or any edit while nothing is
# editable (``State.editable``), gets ``ErrorCode.INVALID`` and changes nothing.

HexColor = Annotated[str, Field(pattern=r'^#[0-9a-fA-F]{6}$')]
"""A colour as ``#rrggbb``."""


class SelectProfile(Record):
    """Select profile ``index`` (0-based): expansion module 1, no key selected (``key_grid_flow.select_profile``)."""

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['select_profile'] = 'select_profile'
    index: int


class NewProfile(Record):
    """New: insert an empty profile after the selected one (or at the end) and select it (``add_profile``).

    ``new_name`` is cleaned by ``profile_store.clean_input`` (15 bytes); a name
    that cleans to nothing or clashes with another profile, or a full list, changes nothing.
    """

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['new_profile'] = 'new_profile'
    new_name: str


class DuplicateProfile(Record):
    """Duplicate: copy the selected profile under ``new_name`` right after it, and select the copy (``duplicate_selected``)."""

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['duplicate_profile'] = 'duplicate_profile'
    new_name: str


class RenameProfile(Record):
    """Rename the selected profile (``rename_selected``); a clash with another profile changes nothing."""

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['rename_profile'] = 'rename_profile'
    new_name: str


class RemoveProfile(Record):
    """Remove the selected profile after an ``askyesno_warning`` question (``remove_selected``).

    The row that took its place is selected; after removing the last row the new last row is
    selected (owner decision, edge case PR-7). Removing the only profile selects nothing.
    """

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['remove_profile'] = 'remove_profile'


class MoveProfile(Record):
    """Move the selected profile one row up or down, keeping it selected (``shift_up``, ``shift_down``)."""

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['move_profile'] = 'move_profile'
    direction: Literal['up', 'down']


class MoveProfileTo(Record):
    """Select profile ``source``, then move it to row ``target`` one row at a time (``shift_up``, ``shift_down``).

    The drag reorder, "Move to position" and the keyboard move of the new UI (edge case PR-17).
    Both rows are 0-based and must exist; the moved profile stays selected.
    """

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['move_profile_to'] = 'move_profile_to'
    source: int
    target: int


class SetProfileColor(Record):
    """The selected profile's background colour (``pick_bg_color``); it becomes the colour "Custom Key Color" uses."""

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['set_profile_color'] = 'set_profile_color'
    color: HexColor


class SetKeydownColor(Record):
    """The selected profile's key-down colour (``pick_kd_color``); nothing while the custom key-down colour is off."""

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['set_keydown_color'] = 'set_keydown_color'
    color: HexColor


class SetKeydownColorEnabled(Record):
    """ "Custom Key-down Color": on takes the last picked colour, off the firmware default (``set_kd_color_enabled``)."""

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['set_keydown_color_enabled'] = 'set_keydown_color_enabled'
    enabled: bool


class SetDimUnused(Record):
    """ "Dim Unused Keys" of the selected profile (``set_dim_unused``)."""

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['set_dim_unused'] = 'set_dim_unused'
    value: bool


class SetHalfstep(Record):
    """Both half-step boxes of the selected profile (``set_halfstep``); the first one asks a one-time ``showinfo``."""

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['set_halfstep'] = 'set_halfstep'
    upper: bool
    lower: bool


class SetLandscape(Record):
    """Rotate: the selected profile's layout, then the selected key is clicked again (``key_grid_flow.rotate``)."""

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['set_landscape'] = 'set_landscape'
    value: bool


class SelectKey(Record):
    """Click slot ``slot`` (``key_grid_flow.click_key``): select it, the On Press tab, and check its script.

    ``slot`` is one of ``State.visible_slots``. An empty slot is selected too: a ``rename_key`` then makes a key.
    """

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['select_key'] = 'select_key'
    slot: int


class MoveKey(Record):
    """Drag the key in ``source`` onto ``destination`` (both in ``State.visible_slots``): the two slots swap.

    ``destination`` is then selected (``key_grid_flow.start_drag`` and ``release_drag``).
    """

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['move_key'] = 'move_key'
    source: int
    destination: int


class TurnPage(Record):
    """The expansion module's + and - buttons; after the last module comes the first (``next_page``, ``previous_page``)."""

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['turn_page'] = 'turn_page'
    direction: Literal['next', 'previous']


class RenameKey(Record):
    """The key name box's text: name the selected key, or make a key in an empty slot (``key_config_flow.rename_key``).

    Two lines, each cleaned and cut to 7 characters; line 2 is ignored on a 2020; an
    empty line 1 changes nothing (use ``remove_key``). ``profile`` and ``slot`` are the
    selection the text was typed for: when it changed since, the command is ``invalid``
    and changes nothing (a late debounced text never lands on another key).
    """

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['rename_key'] = 'rename_key'
    profile: int
    slot: int
    text: str


class RemoveKey(Record):
    """Empty the selected slot, without a question (``key_config_flow.remove_key``)."""

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['remove_key'] = 'remove_key'


class Undo(Record):
    """Undo the last model edit, shown as ``State.history.undo`` (owner round 2, items 20 and 35; ``history``).

    Every profile and key edit is undoable: a key made on an empty slot (with the text typed into it), Remove key,
    a rename, a colour, the options, a key moved or pasted, a profile added, imported, duplicated, renamed, moved or
    removed, and the profile settings. The model goes back as it was and the selection goes where the edit was.
    ``invalid`` when ``State.history.undo`` is None.
    """

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['undo'] = 'undo'


class Redo(Record):
    """Redo the last undone edit, shown as ``State.history.redo``; a new edit clears it. ``invalid`` when None."""

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['redo'] = 'redo'


class CopyKey(Record):
    """Put the key in ``slot`` (one of ``State.visible_slots``) of the selected profile on the in-app clipboard (F22b).

    The key's label lines, colour, options and both scripts; ``State.clipboard`` then shows it.
    Nothing goes on the OS clipboard. ``invalid`` for an empty slot; the model does not change.
    """

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['copy_key'] = 'copy_key'
    slot: int


class DuplicateKey(Record):
    """Copy the key in ``slot`` of the selected profile into the next empty shown key slot after it (owner round 2, 36).

    The copy has the key's label lines, colour, options and both scripts; it is selected and ``undo`` takes it back.
    The clipboard does not change. Knob slots are skipped. ``invalid`` for an empty slot or with no empty slot left.
    """

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['duplicate_key'] = 'duplicate_key'
    slot: int


class PasteKey(Record):
    """Put the clipboard's key in ``slot`` (one of ``State.visible_slots``) of the selected profile, then select it (F22b).

    A key in ``slot`` is replaced; ``undo`` brings it back.
    The pasted key compiles and saves as its new slot's key. ``invalid`` while ``State.clipboard`` is None.
    """

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['paste_key'] = 'paste_key'
    slot: int


class SetKeyColor(Record):
    """The selected key's colour (``pick_key_color``); it becomes the colour "Custom Key Color" uses."""

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['set_key_color'] = 'set_key_color'
    color: HexColor


class SetKeyCustomColor(Record):
    """ "Custom Key Color": on takes the last picked colour, off the profile's background (``set_custom_color``)."""

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['set_key_custom_color'] = 'set_key_custom_color'
    enabled: bool


class SetAllowAbort(Record):
    """ "Press Any Key to Abort" of the selected key (``set_allow_abort``)."""

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['set_allow_abort'] = 'set_allow_abort'
    value: bool


class SetDontRepeat(Record):
    """ "Disable Auto-Repeat" of the selected key (``set_dont_repeat``)."""

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['set_dont_repeat'] = 'set_dont_repeat'
    value: bool


class SelectTab(Record):
    """The On Press or On Release tab (``show_press_script``, ``show_release_script``; the first release asks a ``showinfo``).

    It runs no check: send ``check_script`` after it to check the shown script.
    """

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['select_tab'] = 'select_tab'
    tab: Literal['press', 'release']


class StoreScript(Record):
    """The script box's text, as CodeMirror gives it, into the shown script of the selected key (``store_edit``).

    The core adds one line break at the end, the form the model keeps a script in.
    ``profile``, ``slot`` and ``tab`` are the selection the text was typed for: when any changed
    since (a key command clicks the key again, which shows On Press), the command is ``invalid``
    and changes nothing. Send it once per pause in typing, then ``check_script``.
    """

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['store_script'] = 'store_script'
    profile: int
    slot: int
    tab: Literal['press', 'release']
    text: str


class CheckScript(Record):
    """Compile the shown script and put the result in ``KeyEditor.check`` (``script_editor_flow.check_syntax``).

    An edit, not a query: it reads the live model and compiles on the flow thread, after the
    ``store_script`` before it. Unless ``force``, a listing that was checked last is not checked
    again; send ``force`` after the user header changed.
    """

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['check_script'] = 'check_script'
    force: bool = False


class StoreHeader(Record):
    """The header editor's text: store it as the user header and check it (``header_check.store_and_check``)."""

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['store_header'] = 'store_header'
    text: str


class FetchStdlib(Record):
    """The header editor's "Fetch Latest": download the latest stdlib in the background (``fetch_latest_stdlib``).

    Returns at once; ``State.stdlib_fetch`` shows it running, then its result. Nothing while one runs.
    It needs nothing loaded.
    """

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['fetch_stdlib'] = 'fetch_stdlib'


class OpenLink(Record):
    """Open one of the app's web pages in the browser (``web_links``): a resource link, a doc, the release list.

    On Linux as root no browser starts: the URL goes to the console and a ``showinfo`` says so (B70).
    It needs nothing loaded. ``firmware_update`` is the firmware label's click (D8): the connected
    duckyPad's update page while ``State.fw_update`` offers one, else nothing.
    """

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['open_link'] = 'open_link'
    link: Literal[
        'user_manual',
        'autoswitcher',
        'discord',
        'troubleshooting',
        'store',
        'duckypad_pro',
        'duckyscript_docs',
        'stdlib_docs',
        'releases',
        'firmware_update',
    ]


class OpenAppFolder(Record):
    """Show an app-data folder in the OS file browser: ``backups``, the ``stdlib`` cache or ``logs``.

    ``backups`` first shows a ``showinfo`` ("All your backups are here!"). ``logs`` is ``log_setup.LOG_DIR``,
    where the core writes its log (F16). It needs nothing loaded.
    """

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['open_app_folder'] = 'open_app_folder'
    folder: Literal['backups', 'stdlib', 'logs']


class SetBackupKeep(Record):
    """How many model backups a finished Save keeps (F10, an app setting).

    The core starts with ``DUCKYPAD_BACKUP_KEEP`` or its default; this replaces it for every later
    Save until the core ends (``State.settings``). It needs nothing loaded.
    """

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['set_backup_keep'] = 'set_backup_keep'
    keep: Annotated[int, Field(ge=1)]


class SetSavePreview(Record):
    """Whether Save shows what it will change and waits for an OK before it writes (F21, an app setting).

    The core starts with it on; this replaces it for every later Save until the core ends
    (``State.settings``). Off, Save asks no preview question. It needs nothing loaded.
    """

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['set_save_preview'] = 'set_save_preview'
    on: bool
