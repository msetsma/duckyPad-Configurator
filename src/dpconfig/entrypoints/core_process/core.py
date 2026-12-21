"""The core process: the app's model and flows without a window, driven by ``protocol`` messages (F2 phase 3).

Threads. The main thread reads stdin and answers what needs no model change at
once: ``Hello``, queries such as ``GetState``, and refusals. One flow thread runs
every edit and operation in the order they came, so every read and write of the
model (the ``Session`` and the ``AppState`` UI fields) happens on that thread.
The one exception is ``AppState.operation``: the main thread sets it when it
accepts an operation, the flow thread clears it at the end, both under ``_lock``.
Blocking device and file calls run on the ``AppState.jobs`` worker.

The gate (F2 rule 3). An operation sets
``AppState.operation`` when the main thread accepts it, before it reaches the
flow thread; until the flow thread ends it, every edit and operation is refused
with ``ErrorCode.REFUSED``, never queued. So a client waits for each
operation's ``Reply`` before it sends the next command.

States. After each edit or operation the flow thread builds a fresh ``State``
and sends it, then the ``Reply``. Accepting an operation sends the last state
again with the operation set. ``version`` grows by one with each state sent;
``_lock`` keeps the versions in order on the wire.

Questions. A flow's dialog is a ``Question`` the flow thread waits on
(``bridge.Questions``); the main thread hands in each ``Answer``. A UI that is
gone answers No: end of file, a failed write to stdout and every ``hello``
(a new page detaches the old one) answer the open question No.

End of file on stdin means the UI is gone: the flow thread finishes the
command it runs and the ones already queued, then the process exits (rule 4:
a Save in its writes completes). Questions and flush requests asked meanwhile
get their no-answer result at once, which cancels where No would go on (D17).

Background results. While the flow thread waits for a command it runs the
``idle`` hook every ``IDLE_S``: it applies the
finished background calls (the stdlib fetches, the app update check),
re-checks the shown script and compiles a slice of the scripts whose problem
counts the profile list still lacks (B202); no operation runs then, since
operations run on that thread. When the hook changed something, the flow thread
sends a new state; while it has work left, it runs again as soon as no command waits.
Save and Export wait for a running fetch themselves (``startup_checks.finish_stdlib_fetch``).

One core per app-data folder (phase 6.1). ``serve_stdio`` holds ``session_lock.SessionLock``
on ``operations.CORE_LOCK_PATH`` while it serves. A core that finds it taken (a core whose shell
crashed, still finishing its Save) starts with ``AppState.operation`` set to
``OTHER_SESSION``: the gate refuses every edit and operation, queries answer, and
``close_request`` is ``ok`` at once, since nothing was loaded or edited. The flow thread
tries the lock again on every idle tick and opens the gate when it gets it.
"""

import argparse
import json
import math
import os
import queue
import sys
import threading
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from functools import cache
from typing import Any, cast

from dpconfig.adapters import session_lock
from dpconfig.adapters.console_log import console
from dpconfig.adapters.shared import backup_path
from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.domain.duck_objs import dp_global_settings, dp_key, dp_profile
from dpconfig.entrypoints.common import app_bootstrap, log_setup
from dpconfig.entrypoints.core_process import fw_label, operations, pad_copy_state, transport
from dpconfig.entrypoints.core_process.bridge import BridgeDialogs, CoreStatus, Questions
from dpconfig.entrypoints.core_process.editor import (
    CommandCancelledError,
    Editor,
    EditorView,
    InvalidCommandError,
    state_fields,
)
from dpconfig.entrypoints.core_process.git_ops import GitOps
from dpconfig.entrypoints.core_process.pad_copies import PadCopies
from dpconfig.entrypoints.core_process.protocol import (
    OTHER_SESSION,
    PROTOCOL,
    Answer,
    AppSettings,
    CloseRequest,
    CommandKind,
    ConnectionKind,
    DeviceModel,
    ErrorCode,
    ErrorInfo,
    ErrorMessage,
    Flushed,
    GetState,
    Hello,
    HelloReply,
    Keywords,
    ProfileSummary,
    Record,
    Reply,
    State,
    parse_client_message,
)
from dpconfig.entrypoints.core_process.snippets import SnippetCommands, load_library, snippet_views
from dpconfig.service_layer.app_config import AppConfig
from dpconfig.service_layer.app_state import AppState
from dpconfig.service_layer.compiler_names import combo_chars, keyword_groups
from dpconfig.service_layer.load_notice import SkippedOnLoad
from dpconfig.service_layer.script_problems import Checked, Imports, check_some, known_key_problems
from dpconfig.service_layer.session import Session, TargetUnknown
from dpconfig.service_layer.ui_ports import ChoiceUnansweredError
from dpconfig.service_layer.ui_text import rgb_to_hex


__all__ = [
    'CHECK_SLICE_S',
    'IDLE_S',
    'Core',
    'FlowHooks',
    'Handler',
    'IdleRun',
    'TakeLock',
    'build_core',
    'main',
    'new_app_state',
    'serve_stdio',
    'start_settings',
    'take_state',
]

IDLE_S = 0.5
# How long one idle tick compiles problem counts: the most a command waits behind them.
CHECK_SLICE_S = 0.05
_MALFORMED = object()

Handler = Callable[[Any], object]
TakeLock = Callable[[], bool]
logger = console  # the name ruff knows for a logger: a logged catch-all is not a blind one


@cache
def _compiler_keywords() -> Keywords:
    """The pinned compiler's names, as ``HelloReply.keywords`` carries them."""
    groups = keyword_groups()
    return Keywords(
        modifiers=tuple(groups['modifiers']),
        keys=tuple(groups['keys']),
        media_keys=tuple(groups['media_keys']),
        mouse_buttons=tuple(groups['mouse_buttons']),
        combo_chars=tuple(combo_chars()),
        commands=tuple(groups['commands']),
        functions=tuple(groups['functions']),
    )


@dataclass(frozen=True)
class IdleRun:
    """What an ``idle`` run did: ``changed`` the state, and whether it has ``more`` work left."""

    changed: bool
    more: bool = False


Idle = Callable[[], IdleRun]


@dataclass(frozen=True)
class FlowHooks:
    """What the flow thread calls besides the commands.

    ``idle`` runs while no command waits, every ``IDLE_S``, and again at once while it has ``more``
    work left (None: apply the finished background calls). ``take_lock`` tries the one-core lock without
    waiting and returns True once this core may run: at start, and while it returned False, before
    every ``idle`` (None: no lock).
    """

    idle: Idle | None = None
    take_lock: TakeLock | None = None


@dataclass(frozen=True)
class _Job:
    cid: int
    command: Record
    kind: CommandKind


def new_app_state() -> AppState:
    """The state at start: no device, no profiles, nothing loaded."""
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


def _profile_keys(profile: dp_profile) -> list[dp_key]:
    return [cast('dp_key', key) for key in profile.keylist if key is not None]


def _summary(profile: dp_profile, imports: Imports) -> ProfileSummary:
    """The profile's row; ``problems`` is None while a script of it is not checked yet (B202)."""
    keys = _profile_keys(profile)
    counts = [known_key_problems(key, imports) for key in keys]
    known = [count for count in counts if count is not None]
    problems = sum(known) if len(known) == len(counts) else None
    return ProfileSummary(bg_color=rgb_to_hex(profile.bg_color), keys=len(keys), problems=problems)


def _check_problems(session: Session, budget_s: float, start: int) -> Checked:
    """Compile the tree's scripts not checked yet for ``budget_s``, a row per profile, from the profile ``start``."""
    rows = [_profile_keys(profile) for profile in session.profiles]
    return check_some(rows, Imports.of(session.settings), budget_s, start=start)


class _CountFill:
    """The idle slices that fill the profile list's problem counts in (B202), and when a state shows them (B206).

    A slice starts at the profile the last one stopped in. A state goes out only when a row's count became
    known, at most once every ``IDLE_S`` while the slices go on, and at once when they end: a large tree
    fills in about a row per slice, and a state per slice was about 20 a second.
    """

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._resume = 0
        self._unsent = False  # a row became known since the last state this sent
        self._sent_at = -math.inf

    def slice(self, session: Session) -> IdleRun:
        checked = _check_problems(session, CHECK_SLICE_S, self._resume)
        self._resume = checked.resume
        self._unsent = self._unsent or checked.filled > 0
        now = self._clock()
        due = self._unsent and (checked.compiled == 0 or now - self._sent_at >= IDLE_S)
        if due:
            self._unsent, self._sent_at = False, now
        return IdleRun(changed=due, more=checked.compiled > 0)


def take_state(app: AppState, view: EditorView, version: int) -> State:
    """``app`` and the editor's ``view`` as a ``State`` record. Reads the model, so only the flow thread (or the start) calls it."""
    session = app.session
    imports = Imports.of(session.settings)
    fields = state_fields(app, view)  # first: it compiles the shown profile, whose row then counts its problems
    return State(
        version=version,
        operation=app.operation,
        unsaved=session.has_unsaved_changes(),
        target_unknown=isinstance(session.saved, TargetUnknown),
        root_path=session.root_path,
        device_model=_device_model(session.device),
        connection=_connection(session.device),
        profile_names=tuple(str(profile.name) for profile in session.profiles),
        profile_summaries=tuple(_summary(profile, imports) for profile in session.profiles),
        **fields,
        fw_update=fw_label.fw_update_view(view.fw_label, session.device, session.pad),
        connect_hint=view.connect_hint,
        snippets=snippet_views(view.snippets),
        backups_dir=backup_path,
        settings=view.settings,
        **pad_copy_state.state_fields(session),
        pad_copies=view.pad_copies,
        git=view.git,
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
    runs it on the flow thread; queries are answered here. A handler that raises
    ``editor.InvalidCommandError`` gets an ``invalid`` reply. ``questions`` are the
    handlers' dialogs; the core attaches and detaches them with the UI. ``view``
    is the editor state the ``State`` shows besides the model. ``hooks`` are what the
    flow thread calls besides the commands (``FlowHooks``); while ``hooks.take_lock``
    returns False the core stays behind the ``OTHER_SESSION`` gate.
    """

    def __init__(
        self,
        writer: transport.LineWriter,
        app: AppState,
        *,
        handlers: Mapping[type[Record], Handler] | None = None,
        questions: Questions | None = None,
        view: EditorView | None = None,
        hooks: FlowHooks | None = None,
    ) -> None:
        self._writer = writer
        self.app = app
        self.view = view or EditorView()
        self.questions = questions or Questions(writer)
        self._handlers: dict[type[Record], Handler] = dict(handlers or {})
        hooks = hooks or FlowHooks()
        self._idle: Idle = hooks.idle or (lambda: IdleRun(changed=app.background.apply_finished()))
        self._lock = threading.Lock()  # guards app.operation, _state, _attached, and keeps state versions in order
        self._attached = False
        self._jobs: queue.SimpleQueue[_Job | None] = queue.SimpleQueue()
        self._take_lock = hooks.take_lock
        if self._take_lock is not None and not self._take_lock():
            console.info('another core holds the one-core lock: waiting until it ends')
            app.operation = OTHER_SESSION
        self._state = take_state(app, self.view, 0)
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
            self.questions.reset(attached=False, reason='end of input')
            self._jobs.put(None)
            self._flow.join()

    def handle_line(self, line: bytes) -> None:
        try:
            message = parse_client_message(line)
        except (ValueError, RecursionError) as e:  # RecursionError: a line nested too deep, such as '[' * 100000
            self._bad_message(line, e)
            return
        if isinstance(message, Hello):
            self._hello(message)
        elif isinstance(message, Answer):
            self.questions.answer(message.id, message.value)
        elif isinstance(message, Flushed):
            self.questions.flushed(message.id, message.edits)
        else:
            self.submit(message.id, message.command)

    def _bad_message(self, line: bytes, error: Exception) -> None:
        info = ErrorInfo(code=ErrorCode.BAD_MESSAGE, message=str(error))
        try:
            raw = json.loads(line)
        except (ValueError, RecursionError):  # RecursionError: a line nested too deep, such as '[' * 100000
            raw = None
        kind = raw.get('type') if isinstance(raw, dict) else None
        rid = raw.get('id') if isinstance(raw, dict) else None
        has_id = isinstance(rid, int) and not isinstance(rid, bool)
        if kind == 'cmd' and has_id:
            self._writer.send(Reply(id=rid, ok=False, error=info))
            return
        self._writer.send(ErrorMessage(error=info))
        if kind == 'answer' and has_id:
            self.questions.answer(rid, _MALFORMED)  # fits no question: the open one counts as No, never stays open
        elif kind == 'flushed' and has_id:
            self.questions.answer(rid, _MALFORMED)  # the flush request counts as unanswered, never stays open

    def _hello(self, hello: Hello) -> None:
        accepted = hello.protocol == PROTOCOL
        if not accepted:
            console.info('hello refused: the UI speaks protocol %s, the core %s', hello.protocol, PROTOCOL)

        def reply() -> None:
            self._writer.send(
                HelloReply(
                    protocol=PROTOCOL,
                    accepted=accepted,
                    pid=os.getpid(),
                    frozen=bool(getattr(sys, 'frozen', False)),
                    keywords=_compiler_keywords(),
                )
            )
            if accepted:
                self._writer.send(self._state)

        with self._lock:
            self._attached = accepted  # the last hello decides: a refused one detaches the UI
            # The open question was the old page's: No. The replies go out before the next question can.
            self.questions.reset(attached=accepted, reason='hello', then=reply)

    def submit(self, cid: int, command: Record) -> None:
        """Gate command ``cid``: answer a query or a refusal now, queue an edit or an operation for the flow thread."""
        kind = _command_kind(command)
        refusal = None
        with self._lock:
            if not self._attached and not isinstance(command, CloseRequest):  # the shell's close needs no page
                refusal = ErrorInfo(code=ErrorCode.NO_HELLO, message='send hello first')
            elif kind is CommandKind.QUERY:
                self._query(cid, command)
                return
            elif self.app.operation == OTHER_SESSION and isinstance(command, CloseRequest):
                self._writer.send(Reply(id=cid, ok=True))  # nothing was loaded or edited: close at once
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
        more = False
        while True:
            try:
                job = self._jobs.get(timeout=0 if more else IDLE_S)
            except queue.Empty:
                self._open_gate()
                more = self._run_idle()
                continue
            if job is None:
                return
            self._finish(job, self._run(job))

    def _open_gate(self) -> None:
        """Behind the ``OTHER_SESSION`` gate, try the lock again; once this core has it, open the gate and send the state."""
        with self._lock:
            gated = self.app.operation == OTHER_SESSION
        if not gated or self._take_lock is None or not self._take_lock():
            return
        console.info('the one-core lock is free: the gate opens')
        with self._lock:
            self.app.operation = None
            self._publish(take_state(self.app, self.view, 0))  # anew: the lock may have brought more (the snippets)

    def _run_idle(self) -> bool:
        """Run the idle hook; send a new state when it changed something. True: it has more work left."""
        try:
            run = self._idle()
        except Exception:  # gate: catch-all: a failed result must not end the flow thread
            logger.exception('a background result could not be applied')
            run = IdleRun(changed=True)  # it may have applied part of it
        if not run.changed:
            return run.more
        with self._lock:
            try:
                state = take_state(self.app, self.view, 0)
            except Exception:  # gate: catch-all: a broken model must not end the flow thread
                logger.exception('the state after a background result could not be built')
                return False
            self._publish(state.model_copy(update={'operation': self.app.operation}))
        return run.more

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
                state = take_state(self.app, self.view, 0)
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
        except InvalidCommandError as e:
            return ErrorInfo(code=ErrorCode.INVALID, message=str(e))
        except CommandCancelledError as e:
            return ErrorInfo(code=ErrorCode.CANCELLED, message=str(e))
        except ChoiceUnansweredError:
            console.info('%s cancelled: no UI answered', _command_name(job.command))
            return ErrorInfo(code=ErrorCode.CANCELLED, message='no UI answered')
        except Exception as e:  # gate: catch-all: a command bug must not end the flow thread
            logger.exception('%s failed', _command_name(job.command))
            return ErrorInfo(code=ErrorCode.INTERNAL, message=f'{type(e).__name__}: {e}')
        return None


def build_core(
    writer: transport.LineWriter,
    app: AppState,
    adapters: operations.Adapters,
    app_version: str | None = None,
    settings: AppSettings | None = None,
    *,
    take_lock: TakeLock | None = None,
) -> Core:
    """A core whose operations (Open folder, Connect, Save, Import, Export, close) call ``adapters`` and whose editor
    commands edit ``app``.

    The dialog bridge is their UI. On every idle tick it applies the background results, re-checks
    the shown script and compiles a ``CHECK_SLICE_S`` slice of the problem counts (B202), and sends a
    state when any of them changed something; the counts only as ``_CountFill`` says (B206).
    With ``app_version`` the app update check starts, so the first state shows "Checking...".
    ``settings`` are the app settings at start (``DUCKYPAD_BACKUP_KEEP``, ``DUCKYPAD_UI_SCALE``), else the defaults.
    ``take_lock`` is the one-core lock (``Core``); None runs without one.
    """
    questions = Questions(writer)
    dialogs = BridgeDialogs(questions)
    editor = Editor(app, EditorView(), dialogs)
    editor.view.settings = settings or editor.view.settings.model_copy(
        update={'library_root': str(adapters.library_root)}
    )
    if app_version:
        operations.start_app_update_check(app, editor.view, app_version)
    status = CoreStatus(writer)
    ops = operations.Operations(app, dialogs, status, adapters, editor)
    pad_copies = PadCopies(ops, app, (dialogs, status), adapters, editor)
    git_ops = GitOps(app, editor, ops, pad_copies, dialogs, status, adapters.git)
    handlers = {
        **ops.handlers(),
        **git_ops.handlers(),
        **pad_copies.handlers(),
        **editor.handlers(),
        **SnippetCommands(editor, adapters.snippets).handlers(),
    }

    git_ops.observe_tree_handlers(handlers)
    fill = _CountFill()

    def idle() -> IdleRun:
        applied = app.background.apply_finished()
        script_check = editor.view.script_check
        editor.recheck()  # unforced, so it compiles only a listing not checked last
        counted = fill.slice(app.session)
        changed = applied or editor.view.script_check is not script_check or counted.changed
        return IdleRun(changed=changed, more=counted.more)

    def take_lock_then_library() -> bool:
        """The lock first: a core behind the gate reads the library the core that held the lock left."""
        if take_lock is not None and not take_lock():
            return False
        editor.view.snippets = load_library(adapters.snippets)
        return True

    if take_lock is None:
        take_lock_then_library()
    hooks = FlowHooks(idle=idle, take_lock=None if take_lock is None else take_lock_then_library)
    return Core(writer, app, handlers=handlers, questions=questions, view=editor.view, hooks=hooks)


def serve_stdio(
    out: transport.OutStream,
    adapters: operations.Adapters,
    *,
    app_version: str | None = None,
    settings: AppSettings | None = None,
    log_tag: log_setup.OperationTag | None = None,
) -> None:
    """Make the app-data folders, load the cached stdlib (its fetch starts), start the app update check for
    ``app_version`` (none without one), then serve stdin until end of file with ``settings`` (else the defaults).
    ``log_tag`` (F16), when given, names ``AppState.operation`` in each log line.

    The core holds the one-core lock (``operations.CORE_LOCK_PATH``) until it ends; when another core holds it, this one
    serves behind the ``OTHER_SESSION`` gate until it gets the lock.
    """
    operations.prepare_app_data()
    with session_lock.SessionLock(operations.CORE_LOCK_PATH) as lock:
        app = new_app_state()
        if log_tag is not None:
            log_tag.follow(lambda: app.operation)
        adapters.load_stdlib(app)
        core = build_core(transport.LineWriter(out), app, adapters, app_version, settings, take_lock=lock.try_acquire)
        core.serve(transport.read_lines(sys.stdin.buffer))


def start_settings(config: AppConfig) -> AppSettings:
    """The app settings at start, from the ``DUCKYPAD_*`` variables (``AppConfig.from_env``)."""
    return AppSettings(
        backup_keep=config.backup_keep,
        ui_scale=config.ui_scale,
        save_preview=True,
        deploy_preview=True,
        library_root=str(config.library_root),
    )


def _app_version(argv: Sequence[str]) -> str | None:
    """``--app-version <v>`` (the shell passes its own version), else None."""
    parser = argparse.ArgumentParser(prog='duckypad_core', add_help=False)
    parser.add_argument('--app-version')
    known, _rest = parser.parse_known_args(argv)
    return known.app_version


def main() -> None:
    """Run the core over stdio until end of file on stdin; ``--app-version <v>`` turns on the app update check.

    The log (F16, ``log_setup``) starts after stdout is claimed, so no line reaches the protocol stream.
    """
    out = transport.claim_stdout()
    log_tag = log_setup.configure(log_setup.CORE, os.environ)
    app_bootstrap.configure_process()
    config = AppConfig.from_env(os.environ)
    adapters = operations.Adapters.real(config)
    serve_stdio(out, adapters, app_version=_app_version(sys.argv[1:]), settings=start_settings(config), log_tag=log_tag)
