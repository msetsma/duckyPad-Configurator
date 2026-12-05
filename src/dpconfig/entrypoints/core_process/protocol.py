"""The message contract between the core process and its UI shell (F2 phase 3): Pydantic records.

One JSON object per line on stdin (``ClientMessage``) and stdout (``CoreMessage``);
``type`` tells them apart. These records are the boundary: the mutable domain
classes (``dp_key``, ``dp_profile``) never cross it. The TypeScript types of the
new UI are generated from them. The rules a client must keep are in
docs/f2-new-ui/core-protocol.md.

Incoming lines are parsed with ``json.loads`` and then validated in Python mode
(``parse_client_message``): pydantic's JSON parser rejects a lone-surrogate
escape (``\\udcxx``), which a path that is not UTF-8 needs. Strict Python mode
takes no ``StrEnum`` value from a string and no tuple from a JSON array, so a
record the UI sends uses ``Literal`` and ``list`` fields instead
(``tests/core_process/test_bridge.py`` checks this).

``PROTOCOL`` changes whenever a message changes in a way an older peer cannot read.
"""

import json
from enum import StrEnum
from typing import Annotated, Any, ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter


__all__ = [
    'NO_ANSWER',
    'PROTOCOL',
    'Answer',
    'AnswerValue',
    'CheckScript',
    'ClientMessage',
    'Command',
    'CommandKind',
    'CommandMessage',
    'Connect',
    'ConnectionKind',
    'CoreMessage',
    'DeviceModel',
    'DuplicateProfile',
    'EditorCheck',
    'ErrorCode',
    'ErrorInfo',
    'ErrorMessage',
    'GetState',
    'Hello',
    'HelloReply',
    'HexColor',
    'KeyEditor',
    'KeyNameLimitKind',
    'KeyView',
    'MoveKey',
    'MoveProfile',
    'NewProfile',
    'OpenFolder',
    'ProfileView',
    'Progress',
    'Question',
    'QuestionKind',
    'Record',
    'RemoveKey',
    'RemoveProfile',
    'RenameKey',
    'RenameProfile',
    'Reply',
    'Save',
    'ScriptTab',
    'SelectKey',
    'SelectProfile',
    'SelectTab',
    'SetAllowAbort',
    'SetDimUnused',
    'SetDontRepeat',
    'SetHalfstep',
    'SetKeyColor',
    'SetKeyCustomColor',
    'SetKeydownColor',
    'SetKeydownColorEnabled',
    'SetLandscape',
    'SetProfileColor',
    'State',
    'Status',
    'StoreHeader',
    'StoreScript',
    'TurnPage',
    'parse_client_message',
]

PROTOCOL = 2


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


class GetState(Record):
    """Send the current ``State`` again, operation included. A UI sends it on every page load."""

    kind: ClassVar[CommandKind] = CommandKind.QUERY
    name: Literal['get_state'] = 'get_state'


class OpenFolder(Record):
    """Load a local profile folder as the target, as Connect's "not found" path does after its OK.

    ``path`` None asks the UI for a folder (an ``askdirectory`` question). It may hold
    lone surrogates (a non-UTF-8 name on Linux, sent back as the core sent it).
    The unsaved-changes question comes first; a load that fails or is cancelled
    keeps the previous target (``connect_flow.open_folder``).
    """

    kind: ClassVar[CommandKind] = CommandKind.OPERATION
    name: Literal['open_folder'] = 'open_folder'
    path: str | None = None


class Connect(Record):
    """Scan for a duckyPad and load its profiles (``connect_flow.connect_button_click``)."""

    kind: ClassVar[CommandKind] = CommandKind.OPERATION
    name: Literal['connect'] = 'connect'


class Save(Record):
    """Write a backup of the model, then make the target equal to it (``save_flow.save_click``).

    Waits for a running stdlib fetch first, as Tk's Save does.
    """

    kind: ClassVar[CommandKind] = CommandKind.OPERATION
    name: Literal['save'] = 'save'


# --- editor commands (kind EDIT) -------------------------------------------------------
# Each runs one Tk editor handler (``profile_list_flow``, ``key_grid_flow``,
# ``key_config_flow``, ``script_editor_flow``, the header editor) on the selected
# profile and key of the core (``State.selected_profile``, ``State.selected_key``),
# with the value the Tk widget would hold taken from the command. A command that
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

    ``new_name`` is cleaned as Tk cleans it (``profile_store.clean_input``, 15 bytes); a name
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

    The row that took its place is selected; removing the last row selects nothing.
    """

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['remove_profile'] = 'remove_profile'


class MoveProfile(Record):
    """Move the selected profile one row up or down, keeping it selected (``shift_up``, ``shift_down``)."""

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['move_profile'] = 'move_profile'
    direction: Literal['up', 'down']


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

    It runs no check: send ``check_script`` after it, as Tk's timer checks the shown script.
    """

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['select_tab'] = 'select_tab'
    tab: Literal['press', 'release']


class StoreScript(Record):
    """The script box's text, as CodeMirror gives it, into the shown script of the selected key (``store_edit``).

    The core adds the one line break a Tk text box ends with, so the model is the one Tk keeps.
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
    again; send ``force`` after the user header changed (Tk: the header window's Save & Close).
    """

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['check_script'] = 'check_script'
    force: bool = False


class StoreHeader(Record):
    """The header editor's text: store it as the user header and check it (``header_check.store_and_check``)."""

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['store_header'] = 'store_header'
    text: str


Command = Annotated[
    GetState
    | OpenFolder
    | Connect
    | Save
    | SelectProfile
    | NewProfile
    | DuplicateProfile
    | RenameProfile
    | RemoveProfile
    | MoveProfile
    | SetProfileColor
    | SetKeydownColor
    | SetKeydownColorEnabled
    | SetDimUnused
    | SetHalfstep
    | SetLandscape
    | SelectKey
    | MoveKey
    | TurnPage
    | RenameKey
    | RemoveKey
    | SetKeyColor
    | SetKeyCustomColor
    | SetAllowAbort
    | SetDontRepeat
    | SelectTab
    | StoreScript
    | CheckScript
    | StoreHeader,
    Field(discriminator='name'),
]


class Hello(Record):
    """First message of a UI: the protocol it speaks. Commands before an accepted hello are refused."""

    type: Literal['hello'] = 'hello'
    protocol: int


class CommandMessage(Record):
    """A command with the id its ``Reply`` carries. Send the next one only after that reply."""

    type: Literal['cmd'] = 'cmd'
    id: int
    command: Command


AnswerValue = bool | int | str | None


class Answer(Record):
    """The UI's answer to ``Question`` ``id``: see ``QuestionKind`` for the value each kind takes.

    An answer to a question that is not open is ignored; a value of the wrong type counts as No.
    """

    type: Literal['answer'] = 'answer'
    id: int
    value: AnswerValue


ClientMessage = Annotated[Hello | CommandMessage | Answer, Field(discriminator='type')]


class DeviceModel(StrEnum):
    UNKNOWN = 'unknown'
    PRO = 'pro'
    DP20 = 'dp20'


class ConnectionKind(StrEnum):
    """How the loaded profiles reach their target: none yet, a local folder, the Pro's drive, or 2020 HID files."""

    NONE = 'none'
    LOCAL_DIR = 'local_dir'
    USB_DRIVE = 'usb_drive'
    HID = 'hid'


class HelloReply(Record):
    """The core's answer to ``Hello``. ``accepted`` is False when the protocols differ; the UI then stays detached."""

    type: Literal['hello'] = 'hello'
    protocol: int
    accepted: bool
    pid: int
    frozen: bool


class ScriptTab(StrEnum):
    """The script editor's tab: the On Press or the On Release script."""

    PRESS = 'press'
    RELEASE = 'release'


class KeyNameLimitKind(StrEnum):
    """Which key-name hint to show: 5 letters on a Pro upright, 4 rotated, 7 and one line on a 2020 (KY-4)."""

    PORTRAIT = 'portrait'
    LANDSCAPE = 'landscape'
    DP20 = 'dp20'


class KeyView(Record):
    """A slot of the selected profile that holds a key, without its scripts.

    ``number`` is the key's file number on the target (``key<number>.txt``): the slot plus one
    on a Pro, the 2020 number on a 2020 (Pro key 5 is 2020 key 4), None when the target has
    no such key (KY-24). ``name`` and ``name_line2`` are the label lines as loaded (None when
    the file has none); ``label``, ``background`` and ``foreground`` are what the grid shows
    (``key_grid_flow.key_face``: cleaned text, the key's or the profile's colour, ``black`` or
    ``white`` text). ``color`` is the key's own colour, None for the profile's background.
    """

    slot: int
    number: int | None
    name: str | None
    name_line2: str | None
    label: str
    background: str
    foreground: str
    color: str | None
    allow_abort: bool
    dont_repeat: bool
    has_release_script: bool


class ProfileView(Record):
    """The selected profile: its settings and every slot that holds a key.

    ``kd_color`` None means the custom key-down colour is off. An empty slot is drawn in
    ``bg_color``, or in the UI's own dim colour when ``dim_unused`` (``key_grid_flow.redraw_keys``).
    """

    name: str
    bg_color: str
    kd_color: str | None
    dim_unused: bool
    landscape: bool
    upper_halfstep: bool
    lower_halfstep: bool
    keys: tuple[KeyView, ...]


class EditorCheck(Record):
    """A syntax check's result: ``text`` under the box, ``ok``, and ``line`` (from 1) to mark, None for none."""

    ok: bool
    text: str
    line: int | None


class KeyEditor(Record):
    """The selected slot: the name box's text and the shown tab's script, as Tk shows them.

    ``exists`` is False for an empty slot (Tk then shows the hint instead of the scripts).
    ``check`` is the last syntax check of the shown script: None before one and for an empty slot.
    """

    slot: int
    exists: bool
    name_text: str
    script: str
    check: EditorCheck | None


class State(Record):
    """What the UI shows. ``version`` grows with every state the core sends; a lower one is stale.

    ``operation`` names the running operation, None when idle. ``unsaved`` is
    ``Session.has_unsaved_changes``. ``editable`` is False until a load and after a failed
    Connect (Tk disables its edit controls and Save then); every edit is refused meanwhile.
    ``max_profiles`` is the target model's profile limit (63 on a Pro, 31 on a 2020).
    ``visible_slots`` are the slots the grid shows: the model's (B13) and the shown expansion
    module's (``expansion_page``, 0 to 3). ``key_name_limit`` is None while no profile is selected.
    ``user_header`` is the user header as the header editor shows it; ``header_check`` the
    result of the last ``store_header``.
    """

    type: Literal['state'] = 'state'
    version: int
    operation: str | None
    unsaved: bool
    root_path: str
    device_model: DeviceModel
    connection: ConnectionKind
    profile_names: tuple[str, ...]
    editable: bool
    max_profiles: int
    selected_profile: int | None
    profile: ProfileView | None
    expansion_page: int
    visible_slots: tuple[int, ...]
    key_name_limit: KeyNameLimitKind | None
    selected_key: int | None
    tab: ScriptTab
    key_editor: KeyEditor | None
    user_header: str
    header_check: EditorCheck | None


class QuestionKind(StrEnum):
    """A dialog a flow opens, and the ``Answer.value`` it takes (``NO_ANSWER`` is the value when no UI answers).

    ``askyesno``, ``askokcancel``, ``askyesno_warning`` (No is the default button): a bool.
    ``askyesno`` is a choice where No is an answer too (the duckyPad 2020 for the model questions),
    so no answer cancels the command instead; the other two are No.
    ``showinfo``, ``showerror``, ``showwarning``: null, once the user closed the message.
    ``askdirectory``, ``askopenfilename``: a path, '' for Cancel.
    ``pick_device``: the index of the chosen row of ``choices``, -1 for Cancel.
    """

    ASKYESNO = 'askyesno'
    ASKOKCANCEL = 'askokcancel'
    ASKYESNO_WARNING = 'askyesno_warning'
    SHOWINFO = 'showinfo'
    SHOWERROR = 'showerror'
    SHOWWARNING = 'showwarning'
    ASKDIRECTORY = 'askdirectory'
    ASKOPENFILENAME = 'askopenfilename'
    PICK_DEVICE = 'pick_device'


NO_ANSWER: dict[QuestionKind, AnswerValue] = {
    QuestionKind.ASKYESNO: None,  # a choice, not a refusal: no answer cancels the command
    QuestionKind.ASKOKCANCEL: False,
    QuestionKind.ASKYESNO_WARNING: False,
    QuestionKind.SHOWINFO: None,
    QuestionKind.SHOWERROR: None,
    QuestionKind.SHOWWARNING: None,
    QuestionKind.ASKDIRECTORY: '',
    QuestionKind.ASKOPENFILENAME: '',
    QuestionKind.PICK_DEVICE: -1,
}


class Question(Record):
    """A dialog of the running command. The command waits until the UI sends its ``Answer`` with this ``id``.

    Questions come one at a time. ``choices`` holds the rows of ``pick_device``, else it is empty.
    """

    type: Literal['question'] = 'question'
    id: int
    kind: QuestionKind
    title: str | None
    message: str | None
    choices: tuple[str, ...] = ()


class Status(Record):
    """The status line's new text (Tk: the line under Connect)."""

    type: Literal['status'] = 'status'
    text: str


class Progress(Record):
    """A progress line of a long device or file step: the 2020's SD dump, the sync, the wait for the Pro's drive."""

    type: Literal['progress'] = 'progress'
    text: str


class ErrorCode(StrEnum):
    """``refused``: another operation runs. ``no_hello``: no accepted ``Hello`` yet.
    ``bad_message``: the line is not a valid message. ``invalid``: an edit that does not fit the
    state (nothing editable, a profile or slot that does not exist); it changed nothing.
    ``internal``: a bug in the core; the core keeps running.
    """

    REFUSED = 'refused'
    INVALID = 'invalid'
    NO_HELLO = 'no_hello'
    BAD_MESSAGE = 'bad_message'
    INTERNAL = 'internal'


class ErrorInfo(Record):
    code: ErrorCode
    message: str


class Reply(Record):
    """The end of command ``id``. The state it caused was sent before it."""

    type: Literal['reply'] = 'reply'
    id: int
    ok: bool
    error: ErrorInfo | None = None


class ErrorMessage(Record):
    """A line the core could not tie to a command id."""

    type: Literal['error'] = 'error'
    error: ErrorInfo


CoreMessage = Annotated[
    HelloReply | State | Reply | ErrorMessage | Question | Status | Progress, Field(discriminator='type')
]

_CLIENT = TypeAdapter[Hello | CommandMessage | Answer](ClientMessage)


def parse_client_message(line: str | bytes) -> Hello | CommandMessage | Answer:
    """One line from the UI as its record.

    Raises ``ValueError`` when it is none: ``pydantic.ValidationError`` (a subclass), or the
    ``json.JSONDecodeError`` or ``UnicodeDecodeError`` of a line that is not JSON in UTF-8
    (decoded strictly first: ``json.loads`` of bytes would also take UTF-16 or a BOM);
    ``RecursionError`` for a line nested too deep.
    """
    raw: Any = json.loads(line.decode('utf-8') if isinstance(line, bytes) else line)
    return _CLIENT.validate_python(raw)
