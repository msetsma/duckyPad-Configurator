"""A fake UI peer for the core process: drives a ``Core`` in this process through its message lines.

``Peer`` runs ``Core.serve`` on a thread that reads the lines the test sends;
``close`` is end of file on stdin. Every line the core writes is checked
against ``protocol.CoreMessage`` and kept as a dict.
"""

import json
import queue
import threading
from typing import Any, ClassVar, Literal

from pydantic import TypeAdapter

from dpconfig.entrypoints.core_process.core import Core, Handler, new_app_state
from dpconfig.entrypoints.core_process.protocol import PROTOCOL, CommandKind, CoreMessage, Record
from dpconfig.entrypoints.core_process.transport import LineWriter
from dpconfig.service_layer.app_state import AppState


__all__ = ['CORE_MESSAGE', 'TIMEOUT_S', 'Block', 'Edit', 'Fail', 'Peer', 'Slow']

TIMEOUT_S = 10
CORE_MESSAGE: TypeAdapter[Any] = TypeAdapter(CoreMessage)


class Slow(Record):
    """A test operation: its handler blocks until the test lets it go."""

    kind: ClassVar[CommandKind] = CommandKind.OPERATION
    name: Literal['slow'] = 'slow'


class Block(Record):
    """A test edit that blocks like ``Slow``, so edits can queue behind it."""

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['block'] = 'block'


class Edit(Record):
    """A test edit: its handler records ``value``."""

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['edit'] = 'edit'
    value: int = 0


class Fail(Record):
    """A test edit whose handler raises, as a bug in a command would."""

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['fail'] = 'fail'


class _Sink:
    """The protocol stream: each written line goes to ``lines``, validated as a ``CoreMessage``."""

    def __init__(self, lines: 'queue.SimpleQueue[dict[str, Any]]') -> None:
        self._lines = lines

    def write(self, data: bytes) -> int:
        for line in data.splitlines():
            CORE_MESSAGE.validate_json(line)
            self._lines.put(json.loads(line))
        return len(data)

    def flush(self) -> None:
        pass


class Peer:
    """The test's side of the pipes: ``send`` a line, ``recv`` the core's next message, ``close`` stdin."""

    def __init__(self, handlers: dict[type[Record], Handler] | None = None, app: AppState | None = None) -> None:
        self.out: queue.SimpleQueue[dict[str, Any]] = queue.SimpleQueue()
        self._lines: queue.SimpleQueue[bytes | None] = queue.SimpleQueue()
        self.release = threading.Event()
        self._closed = False
        self.edits: list[tuple[int, str]] = []
        default: dict[type[Record], Handler] = {Slow: self._slow, Block: self._slow, Edit: self._edit, Fail: _fail}
        self.core = Core(
            LineWriter(_Sink(self.out)), app or new_app_state(), handlers=default if handlers is None else handlers
        )
        self._thread = threading.Thread(target=self.core.serve, args=(iter(self._lines.get, None),), daemon=True)
        self._thread.start()

    def _slow(self, _command: Slow) -> None:
        assert self.release.wait(TIMEOUT_S), 'the test never let the slow operation go'

    def _edit(self, command: Edit) -> None:
        self.edits.append((command.value, threading.current_thread().name))

    def send(self, message: dict[str, Any]) -> None:
        self.send_line(json.dumps(message).encode())

    def send_line(self, line: bytes) -> None:
        self._lines.put(line + b'\n')

    def hello(self) -> None:
        self.send({'type': 'hello', 'protocol': PROTOCOL})
        assert self.recv()['accepted'] is True
        assert self.recv()['type'] == 'state'

    def submit(self, cid: int, command: Record) -> None:
        """Send a command that only tests define (the wire union holds the app's commands only)."""
        self.core.submit(cid, command)

    def recv(self) -> dict[str, Any]:
        return self.out.get(timeout=TIMEOUT_S)

    def recv_until_reply(self, cid: int) -> list[dict[str, Any]]:
        """Every message up to and including the reply to ``cid``."""
        got = []
        while True:
            message = self.recv()
            got.append(message)
            if message['type'] == 'reply' and message['id'] == cid:
                return got

    def close(self) -> None:
        """End of file on stdin (once); waits until ``serve`` returned."""
        if not self._closed:
            self._closed = True
            self._lines.put(None)
        self._thread.join(TIMEOUT_S)
        assert not self._thread.is_alive(), 'the core did not end after end of file'

    def drain(self) -> list[dict[str, Any]]:
        got = []
        while not self.out.empty():
            got.append(self.out.get())
        return got


def _fail(_command: Fail) -> None:
    message = 'a bug in a command'
    raise RuntimeError(message)
