"""A fake UI peer for the core process: drives a ``Core`` in this process through its message lines.

``Peer`` runs ``Core.serve`` on a thread that reads the lines the test sends;
``close`` is end of file on stdin and ``break_stdout`` makes every later write
fail, as a dead UI's pipe does. Every line the core writes is checked against
``protocol.CoreMessage`` and kept as a dict. A flush request is answered at once
with ``Peer.pending`` (no edits by default) and kept in ``Peer.flushes``, not in
the messages ``recv`` gives, unless the peer was made with ``auto_flush=False``.
"""

import json
import os
import queue
import tempfile
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any, ClassVar, Literal

from pydantic import TypeAdapter

from dpconfig.adapters import shared
from dpconfig.entrypoints.core_process.core import Core, Handler, new_app_state
from dpconfig.entrypoints.core_process.protocol import PROTOCOL, CommandKind, CoreMessage, Record
from dpconfig.entrypoints.core_process.transport import LineWriter
from dpconfig.service_layer.app_state import AppState


__all__ = ['CORE_MESSAGE', 'TIMEOUT_S', 'Block', 'BuildCore', 'Edit', 'Fail', 'Peer', 'Slow', 'ensure_temp_app_data']

BuildCore = Callable[[LineWriter, AppState], Core]

TIMEOUT_S = 10
CORE_MESSAGE: TypeAdapter[Any] = TypeAdapter(CoreMessage)
_TEMP_ROOT = Path(tempfile.gettempdir()).resolve()


def ensure_temp_app_data(app_data_path: str | Path | None = None, *, temp_root: str | Path | None = None) -> None:
    """Refuse to run test helpers when app-data points outside a temporary folder."""
    target = Path(shared.app_save_path if app_data_path is None else app_data_path)
    root = _TEMP_ROOT if temp_root is None else Path(temp_root)
    target_norm = os.path.normcase(str(target.resolve()))
    root_norm = os.path.normcase(str(root.resolve()))
    try:
        inside = os.path.commonpath([root_norm, target_norm]) == root_norm and target_norm != root_norm
    except ValueError:
        inside = False
    if not inside:
        message = (
            f'Refusing to run test helper Peer against non-temporary app-data folder: {target}\n'
            'Run under pytest (tests/conftest.py sandboxes app-data) or set HOME, USERPROFILE, '
            'APPDATA, LOCALAPPDATA and XDG_DATA_HOME to a temporary folder before starting Python.'
        )
        raise RuntimeError(message)


ensure_temp_app_data(shared.app_save_path)
ensure_temp_app_data(shared.backup_path)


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
    """The protocol stream: each written line goes to ``lines``, validated as a ``CoreMessage``.

    ``on_flush`` takes a flush request instead, when set.
    """

    def __init__(self, lines: 'queue.SimpleQueue[dict[str, Any]]') -> None:
        self._lines = lines
        self.broken = False
        self.on_flush: Callable[[dict[str, Any]], None] | None = None

    def write(self, data: bytes) -> int:
        if self.broken:
            raise BrokenPipeError
        for line in data.splitlines():
            CORE_MESSAGE.validate_json(line)
            message = json.loads(line)
            if message['type'] == 'flush' and self.on_flush is not None:
                self.on_flush(message)
            else:
                self._lines.put(message)
        return len(data)

    def flush(self) -> None:
        pass


class Peer:
    """The test's side of the pipes: ``send`` a line, ``recv`` the core's next message, ``close`` stdin."""

    def __init__(
        self,
        handlers: dict[type[Record], Handler] | None = None,
        app: AppState | None = None,
        build: BuildCore | None = None,
        *,
        auto_flush: bool = True,
    ) -> None:
        """``build`` makes the core from the writer and the state; by default a ``Core`` over ``handlers``."""
        ensure_temp_app_data(shared.app_save_path)
        ensure_temp_app_data(shared.backup_path)
        self.out: queue.SimpleQueue[dict[str, Any]] = queue.SimpleQueue()
        self._lines: queue.SimpleQueue[bytes | None] = queue.SimpleQueue()
        self.release = threading.Event()
        self._closed = False
        self.edits: list[tuple[int, str]] = []
        self._sink = _Sink(self.out)
        self.pending: list[dict[str, Any]] = []  # the text edits the next flush request gets
        self.flushes: list[int] = []
        if auto_flush:
            self._sink.on_flush = self._flush
        default: dict[type[Record], Handler] = {Slow: self._slow, Block: self._slow, Edit: self._edit, Fail: _fail}
        chosen = default if handlers is None else handlers

        def plain(writer: LineWriter, state: AppState) -> Core:
            return Core(writer, state, handlers=chosen)

        self.core = (build or plain)(LineWriter(self._sink), app or new_app_state())
        self._thread = threading.Thread(target=self.core.serve, args=(iter(self._lines.get, None),), daemon=True)
        self._thread.start()

    def _flush(self, request: dict[str, Any]) -> None:
        self.flushes.append(request['id'])
        edits, self.pending = self.pending, []
        self.send({'type': 'flushed', 'id': request['id'], 'edits': edits})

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

    def answer(self, qid: int, value: object) -> None:
        self.send({'type': 'answer', 'id': qid, 'value': value})

    def break_stdout(self) -> None:
        """From now on every write to the protocol stream fails, as when the UI died."""
        self._sink.broken = True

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

    def recv_until_type(self, kind: str) -> dict[str, Any]:
        """The next message of ``type`` ``kind``; the ones before it are dropped."""
        while (message := self.recv())['type'] != kind:
            pass
        return message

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
