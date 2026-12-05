"""The message contract between the core process and its UI shell (F2 phase 3): Pydantic records.

One JSON object per line on stdin (``ClientMessage``) and stdout (``CoreMessage``);
``type`` tells them apart. These records are the boundary: the mutable domain
classes (``dp_key``, ``dp_profile``) never cross it. The TypeScript types of the
new UI are generated from them. The rules a client must keep are in
docs/f2-new-ui/core-protocol.md.

``PROTOCOL`` changes whenever a message changes in a way an older peer cannot read.
"""

from enum import StrEnum
from typing import Annotated, ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter


__all__ = [
    'PROTOCOL',
    'ClientMessage',
    'Command',
    'CommandKind',
    'CommandMessage',
    'ConnectionKind',
    'CoreMessage',
    'DeviceModel',
    'ErrorCode',
    'ErrorInfo',
    'ErrorMessage',
    'GetState',
    'Hello',
    'HelloReply',
    'Record',
    'Reply',
    'State',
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


Command = Annotated[GetState, Field(discriminator='name')]


class Hello(Record):
    """First message of a UI: the protocol it speaks. Commands before an accepted hello are refused."""

    type: Literal['hello'] = 'hello'
    protocol: int


class CommandMessage(Record):
    """A command with the id its ``Reply`` carries. Send the next one only after that reply."""

    type: Literal['cmd'] = 'cmd'
    id: int
    command: Command


ClientMessage = Annotated[Hello | CommandMessage, Field(discriminator='type')]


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


CoreMessage = Annotated[HelloReply | State | Reply | ErrorMessage, Field(discriminator='type')]

_CLIENT = TypeAdapter[Hello | CommandMessage](ClientMessage)


def parse_client_message(line: str | bytes) -> Hello | CommandMessage:
    """One line from the UI as its record; raises ``pydantic.ValidationError`` when it is none."""
    return _CLIENT.validate_json(line)
