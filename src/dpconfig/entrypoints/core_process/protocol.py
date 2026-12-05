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
    'ClientMessage',
    'Command',
    'CommandKind',
    'CommandMessage',
    'Connect',
    'ConnectionKind',
    'CoreMessage',
    'DeviceModel',
    'ErrorCode',
    'ErrorInfo',
    'ErrorMessage',
    'GetState',
    'Hello',
    'HelloReply',
    'OpenFolder',
    'Progress',
    'Question',
    'QuestionKind',
    'Record',
    'Reply',
    'Save',
    'State',
    'Status',
    'parse_client_message',
]

PROTOCOL = 1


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


Command = Annotated[GetState | OpenFolder | Connect | Save, Field(discriminator='name')]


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


class State(Record):
    """What the UI shows. ``version`` grows with every state the core sends; a lower one is stale.

    ``operation`` names the running operation, None when idle. ``unsaved`` is
    ``Session.has_unsaved_changes``.
    """

    type: Literal['state'] = 'state'
    version: int
    operation: str | None
    unsaved: bool
    root_path: str
    device_model: DeviceModel
    connection: ConnectionKind
    profile_names: tuple[str, ...]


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
    ``bad_message``: the line is not a valid message. ``internal``: a bug in the core; the core keeps running.
    """

    REFUSED = 'refused'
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
