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

The records live in four modules, all re-exported here: ``records`` (the base, the command kinds and the
editor's commands), ``state_records`` (``State`` and its views), ``save_records`` (what a running Save
sends) and this one (the rest). A new record goes in the module of its kind and into ``__all__`` here.

``PROTOCOL`` changes whenever a message changes in a way an older peer cannot read.
"""

import json
from enum import StrEnum
from typing import Annotated, Any, ClassVar, Literal

from pydantic import Field, TypeAdapter

from dpconfig.entrypoints.core_process.git_records import (
    GitCommit,
    GitInit,
    GitPull,
    GitPush,
    GitRefresh,
    GitSync,
    GitView,
)
from dpconfig.entrypoints.core_process.pad_copy_records import (
    ConnectDiff,
    Deploy,
    DeployLineView,
    LibraryCopyView,
    NewPadCopy,
    OpenPadCopy,
    PadCopyView,
    ProfileMarksView,
    RenamePadCopy,
    SetDeployPreview,
    SetLibraryRoot,
    UnsavedMarksView,
)
from dpconfig.entrypoints.core_process.records import (
    CheckScript,
    CommandKind,
    CopyKey,
    DuplicateKey,
    DuplicateProfile,
    FetchStdlib,
    HexColor,
    MoveKey,
    MoveProfile,
    MoveProfileTo,
    NewProfile,
    OpenAppFolder,
    OpenLink,
    PasteKey,
    Record,
    Redo,
    RemoveKey,
    RemoveProfile,
    RenameKey,
    RenameProfile,
    SelectKey,
    SelectProfile,
    SelectTab,
    SetAllowAbort,
    SetBackupKeep,
    SetDimUnused,
    SetDontRepeat,
    SetHalfstep,
    SetKeyColor,
    SetKeyCustomColor,
    SetKeydownColor,
    SetKeydownColorEnabled,
    SetLandscape,
    SetProfileColor,
    SetSavePreview,
    StoreHeader,
    StoreScript,
    TurnPage,
    Undo,
)
from dpconfig.entrypoints.core_process.save_records import SavePreview, SaveResult, SaveStep, SaveStepName
from dpconfig.entrypoints.core_process.snippet_records import (
    InsertSnippet,
    RemoveSnippet,
    RenameSnippet,
    SaveSnippet,
    SnippetView,
)
from dpconfig.entrypoints.core_process.state_records import (
    AppSettings,
    AppUpdate,
    ConnectHint,
    ConnectionKind,
    DeviceModel,
    EditHistory,
    EditorCheck,
    FirmwareUpdate,
    KeyClipView,
    KeyEditor,
    KeyNameLimitKind,
    KeyView,
    ProfileSummary,
    ProfileView,
    ScriptTab,
    State,
    StdlibFetch,
)


__all__ = [
    'NO_ANSWER',
    'OTHER_SESSION',
    'PROTOCOL',
    'Answer',
    'AnswerValue',
    'AppSettings',
    'AppUpdate',
    'CheckScript',
    'ClientMessage',
    'CloseRequest',
    'Command',
    'CommandKind',
    'CommandMessage',
    'Connect',
    'ConnectDiff',
    'ConnectHint',
    'ConnectionKind',
    'CopyKey',
    'CoreMessage',
    'Deploy',
    'DeployLineView',
    'DeviceChoice',
    'DeviceModel',
    'DuplicateKey',
    'DuplicateProfile',
    'EditHistory',
    'EditorCheck',
    'ErrorCode',
    'ErrorInfo',
    'ErrorMessage',
    'ExportProfiles',
    'FetchStdlib',
    'FirmwareUpdate',
    'FlashFirmware',
    'FlushEdit',
    'FlushRequest',
    'Flushed',
    'GetState',
    'GitCommit',
    'GitInit',
    'GitPull',
    'GitPush',
    'GitRefresh',
    'GitSync',
    'GitView',
    'Hello',
    'HelloReply',
    'HexColor',
    'ImportProfile',
    'InsertSnippet',
    'KeyClipView',
    'KeyEditor',
    'KeyNameLimitKind',
    'KeyView',
    'Keywords',
    'LibraryCopyView',
    'MoveKey',
    'MoveProfile',
    'MoveProfileTo',
    'NewPadCopy',
    'NewProfile',
    'OpenAppFolder',
    'OpenFolder',
    'OpenLink',
    'OpenPadCopy',
    'PadCopyView',
    'PasteKey',
    'ProfileMarksView',
    'ProfileSummary',
    'ProfileView',
    'Progress',
    'Question',
    'QuestionButtons',
    'QuestionKind',
    'Record',
    'Redo',
    'RemoveKey',
    'RemoveProfile',
    'RemoveSnippet',
    'RenameKey',
    'RenamePadCopy',
    'RenameProfile',
    'RenameSnippet',
    'Reply',
    'Save',
    'SavePreview',
    'SaveResult',
    'SaveSnippet',
    'SaveStep',
    'SaveStepName',
    'ScriptTab',
    'SelectKey',
    'SelectProfile',
    'SelectTab',
    'SetAllowAbort',
    'SetBackupKeep',
    'SetDeployPreview',
    'SetDimUnused',
    'SetDontRepeat',
    'SetHalfstep',
    'SetKeyColor',
    'SetKeyCustomColor',
    'SetKeydownColor',
    'SetKeydownColorEnabled',
    'SetLandscape',
    'SetLibraryRoot',
    'SetProfileColor',
    'SetSavePreview',
    'SnippetView',
    'State',
    'Status',
    'StdlibFetch',
    'StoreHeader',
    'StoreScript',
    'TurnPage',
    'Undo',
    'UnsavedMarksView',
    'parse_client_message',
]

PROTOCOL = 17

# ``State.operation`` while another core holds the one-core lock (phase 6.1): the gate refuses every edit and
# operation, ``close_request`` is ``ok`` at once, and the gate opens when this core gets the lock.
OTHER_SESSION = 'other_session'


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

    Waits for a running stdlib fetch first, so the compile uses the fetched stdlib.
    """

    kind: ClassVar[CommandKind] = CommandKind.OPERATION
    name: Literal['save'] = 'save'


class ImportProfile(Record):
    """Import: ask for a ``duckyPad_Profile.zip`` and add its profile at the end (``save_flow.import_profile``).

    The questions are a ``showinfo``, then an ``askopenfilename``. While ``State.editable`` is
    False it shows one ``showerror`` and changes nothing.
    """

    kind: ClassVar[CommandKind] = CommandKind.OPERATION
    name: Literal['import_profile'] = 'import_profile'


class ExportProfiles(Record):
    """Export: save every profile to the temp folder, zip the ``profiles`` rows into ``folder`` (``export_flow.save_and_zip``).

    ``profiles`` are rows of ``State.profile_names`` (the rows the user picked to export); an
    empty list does nothing. ``folder`` None asks the UI for one (an ``askdirectory`` question titled
    ``Export Location``); Cancel does nothing. Waits for a running stdlib fetch first, as Save does.
    """

    kind: ClassVar[CommandKind] = CommandKind.OPERATION
    name: Literal['export_profiles'] = 'export_profiles'
    profiles: list[int]
    folder: str | None = None


class CloseRequest(Record):
    """May the window close? The shell sends it when the user closes the window, and closes only on ``ok``.

    An operation like the others, so while one runs it is refused (``refused``). Otherwise the
    core asks the UI to flush its pending text (``FlushRequest``), then, with unsaved changes,
    asks the close question (``askyesno_warning``, No by default). ``ok`` means close now; No,
    or no answer, replies ``cancelled``. The only command taken without an accepted ``hello``:
    with no page attached there is no flush, and unsaved changes reply ``cancelled`` (reload the
    page to answer). The core does not exit: it ends at end of file on stdin.
    """

    kind: ClassVar[CommandKind] = CommandKind.OPERATION
    name: Literal['close_request'] = 'close_request'


class FlashFirmware(Record):
    """F17: put a firmware file on a duckyPad, with every check of the CLI's ``flash`` first (``flash.flash``).

    ``source`` ``latest`` downloads upstream's newest official file for the pad's model; ``file`` takes the
    local file ``path``, and ``path`` None asks the UI for one (an ``askopenfilename`` titled
    ``Select a firmware file``; Cancel does nothing). The pad is the connected duckyPad while one is
    connected, else the one duckyPad the scan finds, so a pad whose firmware the gate refused can be
    updated too. It flushes first, as every operation. ``flash``'s questions are ``askyesno_warning`` (no
    answer is No, which writes nothing); a Pro gets ``Update firmware`` last, before its first write, and
    before it ``Unsaved changes`` when the connected Pro is the target and the model has unsaved changes.
    A Pro then gets the file on its card and restarts; the core waits up to 300 s for a key press on the
    pad, and each step comes as a ``progress`` line. A duckyPad 2020 gets its file checked and the
    manual DFU steps in a ``showinfo``; nothing is written to it. The end is one ``showinfo`` (the new
    version answered) or ``showerror`` (it stopped, and how to recover); a question answered No ends with
    no message. Once the copy to a Pro's card started, ended well or not, the firmware label is
    "Firmware: Unknown"; when that Pro is the connected one, ``State.editable`` goes False (the model stays
    loaded) and Save is refused until the next Connect or folder load. A flash that wrote nothing leaves
    the state as it was.
    """

    kind: ClassVar[CommandKind] = CommandKind.OPERATION
    name: Literal['flash_firmware'] = 'flash_firmware'
    source: Literal['latest', 'file'] = 'latest'
    path: str | None = None


Command = Annotated[
    GetState
    | GitCommit
    | GitInit
    | GitPull
    | GitPush
    | GitRefresh
    | GitSync
    | OpenFolder
    | Connect
    | Save
    | Deploy
    | OpenPadCopy
    | NewPadCopy
    | RenamePadCopy
    | SetLibraryRoot
    | ImportProfile
    | ExportProfiles
    | CloseRequest
    | FlashFirmware
    | FetchStdlib
    | OpenLink
    | OpenAppFolder
    | SetBackupKeep
    | SetSavePreview
    | SetDeployPreview
    | SelectProfile
    | NewProfile
    | DuplicateProfile
    | RenameProfile
    | RemoveProfile
    | MoveProfile
    | MoveProfileTo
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
    | Undo
    | Redo
    | CopyKey
    | PasteKey
    | DuplicateKey
    | SaveSnippet
    | InsertSnippet
    | RenameSnippet
    | RemoveSnippet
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


FlushEdit = Annotated[StoreScript | RenameKey | StoreHeader, Field(discriminator='name')]
"""A text edit the UI still holds when the core asks for it (``FlushRequest``)."""


class Flushed(Record):
    """The answer to ``FlushRequest`` ``id``: every text edit the UI has not sent yet, in order (often none).

    The core runs them before its operation goes on, as if they had come as commands; one whose
    selection changed since is dropped, as its command would be ``invalid``.
    """

    type: Literal['flushed'] = 'flushed'
    id: int
    edits: list[FlushEdit]


ClientMessage = Annotated[Hello | CommandMessage | Answer | Flushed, Field(discriminator='type')]


class Keywords(Record):
    """The names the pinned compiler knows (``compiler_names``), for the action builder (F19).

    ``modifiers``, ``keys``, ``media_keys`` and ``mouse_buttons`` are the key names a line of keys takes;
    ``combo_chars`` the characters it takes after its first name (``CTRL c``). ``commands`` and ``functions``
    are the other words that start a line (``NEXT_PROFILE``, ``OLED_PRINT``).
    """

    modifiers: tuple[str, ...]
    keys: tuple[str, ...]
    media_keys: tuple[str, ...]
    mouse_buttons: tuple[str, ...]
    combo_chars: tuple[str, ...]
    commands: tuple[str, ...]
    functions: tuple[str, ...]


class HelloReply(Record):
    """The core's answer to ``Hello``. ``accepted`` is False when the protocols differ; the UI then stays detached.

    ``keywords``: the compiler's names, sent once per hello, since they change only with the compiler pin.
    """

    type: Literal['hello'] = 'hello'
    protocol: int
    accepted: bool
    pid: int
    frozen: bool
    keywords: Keywords


class QuestionKind(StrEnum):
    """A dialog a flow opens, and the ``Answer.value`` it takes (``NO_ANSWER`` is the value when no UI answers).

    ``askyesno``, ``askokcancel``, ``askyesno_warning`` (No is the default button): a bool.
    ``askyesno`` is a choice where No is an answer too (the duckyPad 2020 for the model questions),
    so no answer cancels the command instead; the other two are No.
    ``showinfo``, ``showerror``, ``showwarning``: null, once the user closed the message.
    ``askdirectory``, ``askopenfilename``: a path, '' for Cancel.
    ``pick_device``: the index of the chosen row of ``choices``, -1 for Cancel.
    ``save_preview``: a bool, True to Save what ``Question.preview`` lists (F21); no answer is False, so Save stops.
    ``connect_diff``: the index of the chosen answer of ``choices`` (0 uses the duckyPad's profiles, 1 keeps the
    copy), -1 for Cancel, also when no UI answers; ``Question.diff`` lists the profiles (F8).
    ``askchoice``: the index of the chosen answer of ``choices``, -1 for Cancel (Cancel is first and focused).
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
    SAVE_PREVIEW = 'save_preview'
    CONNECT_DIFF = 'connect_diff'
    ASKCHOICE = 'askchoice'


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
    QuestionKind.SAVE_PREVIEW: False,
    QuestionKind.CONNECT_DIFF: -1,
    QuestionKind.ASKCHOICE: -1,
}


class DeviceChoice(Record):
    """A row of the device picker as its columns: the model's name, the serial and the firmware version."""

    model: str
    serial: str
    firmware: str


class QuestionButtons(Record):
    """What a question's buttons say (F18 R7).

    ``yes`` is the button that answers ``true`` (OK; the one button of a message), ``no`` the one that
    answers ``false`` (Cancel), null for a message. ``danger``: ``yes`` deletes or discards data.
    """

    yes: str
    no: str | None
    danger: bool


class Question(Record):
    """A dialog of the running command. The command waits until the UI sends its ``Answer`` with this ``id``.

    Questions come one at a time. ``choices`` holds the rows of ``pick_device`` as text, and
    ``devices`` the same rows as columns; both are empty for every other kind. ``buttons``: what the
    buttons say; null leaves the UI's Yes and No, OK and Cancel, or OK. ``preview``: what Save will change,
    for ``save_preview`` only (F21). ``diff``: the profile lists of ``connect_diff`` only (F8); its ``choices``
    are the answers' labels.
    """

    type: Literal['question'] = 'question'
    id: int
    kind: QuestionKind
    title: str | None
    message: str | None
    choices: tuple[str, ...] = ()
    devices: tuple[DeviceChoice, ...] = ()
    buttons: QuestionButtons | None = None
    preview: SavePreview | None = None
    diff: ConnectDiff | None = None


class FlushRequest(Record):
    """Before an operation (and a close) the core asks for the UI's pending text edits; answer with ``Flushed``.

    The operation waits for the answer. Like a question, no answer (end of file, a new ``hello``,
    a failed write) cancels the operation (D17): a Save never writes without the text the UI held.
    """

    type: Literal['flush'] = 'flush'
    id: int


class Status(Record):
    """The status line's new text."""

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
    ``cancelled``: the user said No to going on (a close with unsaved changes), or no UI answered a
    question the command could not go on without (``FlushRequest``); it changed nothing.
    ``internal``: a bug in the core; the core keeps running.
    """

    REFUSED = 'refused'
    CANCELLED = 'cancelled'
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
    HelloReply | State | Reply | ErrorMessage | Question | FlushRequest | Status | Progress | SaveStep | SaveResult,
    Field(discriminator='type'),
]

_CLIENT = TypeAdapter[Hello | CommandMessage | Answer | Flushed](ClientMessage)


def parse_client_message(line: str | bytes) -> Hello | CommandMessage | Answer | Flushed:
    """One line from the UI as its record.

    Raises ``ValueError`` when it is none: ``pydantic.ValidationError`` (a subclass), or the
    ``json.JSONDecodeError`` or ``UnicodeDecodeError`` of a line that is not JSON in UTF-8
    (decoded strictly first: ``json.loads`` of bytes would also take UTF-16 or a BOM);
    ``RecursionError`` for a line nested too deep.
    """
    raw: Any = json.loads(line.decode('utf-8') if isinstance(line, bytes) else line)
    return _CLIENT.validate_python(raw)
