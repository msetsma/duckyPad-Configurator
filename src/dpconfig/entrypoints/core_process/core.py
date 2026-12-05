"""The core process: the app's model and flows without a window, driven by ``protocol`` messages (F2 phase 3).

Threads. The main thread reads stdin and answers what needs no model change at
once: ``Hello``, queries such as ``GetState``, and refusals. One flow thread runs
every edit and operation in the order they came, so every read and write of the
model (the ``Session`` and the ``AppState`` UI fields) happens on that thread.
The one exception is ``AppState.operation``: the main thread sets it when it
accepts an operation, the flow thread clears it at the end, both under ``_lock``.
Blocking device and file calls keep using the ``AppState.jobs`` worker, as in Tk.

The gate (rule 3 of docs/f2-new-ui/README.md). An operation sets
``AppState.operation`` when the main thread accepts it, before it reaches the
flow thread; until the flow thread ends it, every edit and operation is refused
with ``ErrorCode.REFUSED``, never queued. So a client waits for each
operation's ``Reply`` before it sends the next command.

States. After each edit or operation the flow thread builds a fresh ``State``
and sends it, then the ``Reply``. Accepting an operation sends the last state
again with the operation set. ``version`` grows by one with each state sent;
``_lock`` keeps the versions in order on the wire.

End of file on stdin means the UI is gone: the flow thread finishes the
command it runs and the ones already queued, then the process exits (rule 4:
a Save in its writes completes).
"""

import json
import os
import queue
import sys
import threading
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError

from dpconfig.adapters.console_log import console
from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.domain.duck_objs import dp_global_settings
from dpconfig.entrypoints.common import app_bootstrap
from dpconfig.entrypoints.core_process import transport
from dpconfig.entrypoints.core_process.protocol import (
    PROTOCOL,
    CommandKind,
    ConnectionKind,
    DeviceModel,
    ErrorCode,
    ErrorInfo,
    ErrorMessage,
    GetState,
    Hello,
    HelloReply,
    Record,
    Reply,
    State,
    parse_client_message,
)
from dpconfig.service_layer.app_state import AppState
from dpconfig.service_layer.load_notice import SkippedOnLoad
from dpconfig.service_layer.session import Session


__all__ = ['Core', 'Handler', 'main', 'new_app_state', 'take_state']

Handler = Callable[[Any], object]
logger = console  # the name ruff knows for a logger: a logged catch-all is not a blind one


@dataclass(frozen=True)
class _Job:
    cid: int
    command: Record
    kind: CommandKind


def new_app_state() -> AppState:
    """The state at start: no device, no profiles, nothing loaded, as ``tk_gui.APP_STATE`` starts."""
    session = Session(
        device=DuckyPadDevice(),
        settings=dp_global_settings(),
        profiles=[],
        root_path='',
        skipped_on_load=SkippedOnLoad(),
    )
    return AppState(session=session)


def _device_model(device: DuckyPadDevice) -> DeviceModel:
    return {device.dp24: DeviceModel.PRO, device.dp20: DeviceModel.DP20}.get(device.device_type, DeviceModel.UNKNOWN)


def _connection(device: DuckyPadDevice) -> ConnectionKind:
    kinds = {
        device.local_dir: ConnectionKind.LOCAL_DIR,
        device.usbmsc: ConnectionKind.USB_DRIVE,
        device.hidmsg: ConnectionKind.HID,
    }
    return kinds.get(device.connection_type, ConnectionKind.NONE)


def take_state(app: AppState, version: int) -> State:
    """``app`` as a ``State`` record. Reads the model, so only the flow thread (or the start) calls it."""
    session = app.session
    return State(
        version=version,
        operation=app.operation,
        unsaved=session.has_unsaved_changes(),
        root_path=session.root_path,
        device_model=_device_model(session.device),
        connection=_connection(session.device),
        profile_names=tuple(str(profile.name) for profile in session.profiles),
    )


def _command_kind(command: Record) -> CommandKind:
    kind = getattr(type(command), 'kind', None)
    if not isinstance(kind, CommandKind):
        message = f'{type(command).__name__} has no CommandKind'
        raise TypeError(message)
    return kind


def _command_name(command: Record) -> str:
    return str(getattr(command, 'name', type(command).__name__))


class Core:
    """Reads client lines, gates commands, runs edits and operations on the flow thread, sends states and replies.

    ``handlers`` maps each edit and operation record type to the function that
    runs it on the flow thread; queries are answered here.
    """

    def __init__(
        self,
        writer: transport.LineWriter,
        app: AppState,
        *,
        handlers: Mapping[type[Record], Handler] | None = None,
        frozen: bool = False,
    ) -> None:
        self._writer = writer
        self.app = app
        self._handlers: dict[type[Record], Handler] = dict(handlers or {})
        self._frozen = frozen
        self._lock = threading.Lock()  # guards app.operation, _state, _attached, and keeps state versions in order
        self._attached = False
        self._jobs: queue.SimpleQueue[_Job | None] = queue.SimpleQueue()
        self._state = take_state(app, 0)
        self._flow = threading.Thread(target=self._flow_loop, name='core-flow')

    # --- the main thread --------------------------------------------------------

    def serve(self, lines: Iterable[bytes]) -> None:
        """Handle every line until end of file, then let the flow thread finish its queue and return."""
        self._flow.start()
        try:
            for line in lines:
                self.handle_line(line)
        finally:
            console.info('end of input: finishing the queued commands')
            self._jobs.put(None)
            self._flow.join()

    def handle_line(self, line: bytes) -> None:
        try:
            message = parse_client_message(line)
        except ValidationError as e:
            self._bad_message(line, e)
            return
        if isinstance(message, Hello):
            self._hello(message)
        else:
            self.submit(message.id, message.command)

    def _bad_message(self, line: bytes, error: ValidationError) -> None:
        info = ErrorInfo(code=ErrorCode.BAD_MESSAGE, message=str(error))
        try:
            raw = json.loads(line)
        except (ValueError, RecursionError):  # RecursionError: a line nested too deep, such as '[' * 100000
            raw = None
        cid = raw.get('id') if isinstance(raw, dict) else None
        if isinstance(cid, int) and not isinstance(cid, bool):
            self._writer.send(Reply(id=cid, ok=False, error=info))
        else:
            self._writer.send(ErrorMessage(error=info))

    def _hello(self, hello: Hello) -> None:
        accepted = hello.protocol == PROTOCOL
        if not accepted:
            console.info('hello refused: the UI speaks protocol %s, the core %s', hello.protocol, PROTOCOL)
        with self._lock:
            self._attached = accepted  # the last hello decides: a refused one detaches the UI
            self._writer.send(HelloReply(protocol=PROTOCOL, accepted=accepted, pid=os.getpid(), frozen=self._frozen))
            if accepted:
                self._writer.send(self._state)

    def submit(self, cid: int, command: Record) -> None:
        """Gate command ``cid``: answer a query or a refusal now, queue an edit or an operation for the flow thread."""
        kind = _command_kind(command)
        refusal = None
        with self._lock:
            if not self._attached:
                refusal = ErrorInfo(code=ErrorCode.NO_HELLO, message='send hello first')
            elif kind is CommandKind.QUERY:
                self._query(cid, command)
                return
            elif self.app.operation is not None:
                refusal = ErrorInfo(code=ErrorCode.REFUSED, message=f'{self.app.operation} is running')
            elif kind is CommandKind.OPERATION:
                self.app.operation = _command_name(command)
                self._publish(self._state.model_copy(update={'operation': self.app.operation}))
        if refusal is not None:
            self._writer.send(Reply(id=cid, ok=False, error=refusal))
            return
        self._jobs.put(_Job(cid, command, kind))

    def _query(self, cid: int, command: Record) -> None:
        """Answer a query at once. Holds ``_lock``; reads only the last state, never the live model."""
        if isinstance(command, GetState):
            self._writer.send(self._state)
        self._writer.send(Reply(id=cid, ok=True))

    def _publish(self, state: State) -> None:
        """Send ``state`` as the next version. Holds ``_lock``."""
        self._state = state.model_copy(update={'version': self._state.version + 1})
        self._writer.send(self._state)

    # --- the flow thread --------------------------------------------------------

    def _flow_loop(self) -> None:
        while (job := self._jobs.get()) is not None:
            self._finish(job, self._run(job))

    def _finish(self, job: _Job, error: ErrorInfo | None) -> None:
        """End ``job``: clear the gate, send the new state and the reply, whatever fails on the way.

        If the state cannot be built, the last state goes out again with the gate
        cleared, and the reply is an ``internal`` error: a client never waits for a
        reply that does not come, and the gate never stays shut.
        """
        with self._lock:
            if job.kind is CommandKind.OPERATION:
                self.app.operation = None
            try:
                state = take_state(self.app, 0)
            except Exception as e:  # gate: catch-all: a broken model must not end the flow thread
                logger.exception('the state after %s could not be built', _command_name(job.command))
                state = self._state.model_copy(update={'operation': self.app.operation})
                error = error or ErrorInfo(code=ErrorCode.INTERNAL, message=f'state: {type(e).__name__}: {e}')
            self._publish(state)
            self._writer.send(Reply(id=job.cid, ok=error is None, error=error))

    def _run(self, job: _Job) -> ErrorInfo | None:
        handler = self._handlers.get(type(job.command))
        if handler is None:
            return ErrorInfo(code=ErrorCode.INTERNAL, message=f'no handler for {_command_name(job.command)}')
        try:
            handler(job.command)
        except Exception as e:  # gate: catch-all: a command bug must not end the flow thread
            logger.exception('%s failed', _command_name(job.command))
            return ErrorInfo(code=ErrorCode.INTERNAL, message=f'{type(e).__name__}: {e}')
        return None


def main() -> None:
    """Run the core over stdio until end of file on stdin."""
    out = transport.claim_stdout()
    app_bootstrap.configure_process()
    core = Core(transport.LineWriter(out), new_app_state(), frozen=bool(getattr(sys, 'frozen', False)))
    core.serve(transport.read_lines(sys.stdin.buffer))
