"""F2 phase 3: Open folder, Connect and Save through the core ask the questions the Tk GUI asks, in its order.

Each scenario runs twice on its own copy of a folder: once straight through the
flows as ``tk_gui`` calls them, with a scripted dialog fake; once through the
core as messages from a fake peer, with the dialog bridge. Behind both are the
same record fakes of ``tests/profile`` (no device: the scan, the firmware check
and the drive are fakes, the sync is a file copy). Both must ask the same
questions with the same texts in the same order, show the same status texts and
leave the same model and files.

Then the peer disappears at each question in turn (end of file, a failed write
to stdout, a new ``hello``): the question and every later one must count as No,
so the core ends exactly as the direct run whose answers are No from there on.
"""

import itertools
import threading
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path
from typing import Any, ClassVar, Literal, cast

import pytest
from connect_fakes import FakeGui, make_connect_run
from profile_support import STDLIB_LINES, TREES
from save_fakes import RecordingGui, make_save_run

from core_process.core_support import TIMEOUT_S, Peer
from dpconfig.adapters import hid_op, sync_exec
from dpconfig.adapters.check_update import UpdateStatus
from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO
from dpconfig.domain.duck_objs import dp_key
from dpconfig.domain.sync_plan import SyncPlan
from dpconfig.entrypoints.common import device_wiring
from dpconfig.entrypoints.core_process.bridge import BridgeDialogs, CoreStatus, Questions
from dpconfig.entrypoints.core_process.core import Core, new_app_state
from dpconfig.entrypoints.core_process.editor import Editor, EditorView
from dpconfig.entrypoints.core_process.operations import NOTHING_LOADED_TEXT, Adapters, CoreGrid, FwLabel, Operations
from dpconfig.entrypoints.core_process.protocol import (
    NO_ANSWER,
    PROTOCOL,
    CommandKind,
    Connect,
    OpenFolder,
    QuestionKind,
    Record,
    Save,
)
from dpconfig.entrypoints.core_process.transport import LineWriter
from dpconfig.service_layer import (
    connect_flow,
    connect_prompts,
    dropped_keys,
    fw_gate,
    load_notice,
    profile_delete_confirm,
    save_flow,
    stale_key_files,
    startup_checks,
)
from dpconfig.service_layer.app_config import AppConfig
from dpconfig.service_layer.app_state import AppState
from dpconfig.service_layer.connect_flow import ChoiceUnansweredError
from dpconfig.service_layer.session import Session
from dpconfig.service_layer.ui_ports import GRID_ERRORS, ConnectPorts, FwGatePorts, SavePorts
from dpconfig.service_layer.ui_text import dp_info_str
from dpconfig.service_layer.update_label import LabelColors


KEY = b'STRING hi\n'
TARGET = '<target>'  # an answer the run replaces with its own target folder
PRO = {'dp_model': DP_MODEL_DUCKYPAD_PRO, 'serial': 'P1', 'hid_path': b'p1', 'fw_version': '3.0.0'}
MADE_FROM = ('askyesno', None)
USE_ON = ('askyesno', None)
NOTICE = ('showwarning', load_notice.NOTICE_TITLE)
DROPPED = ('askyesno_warning', dropped_keys.DROPPED_TITLE)
DELETE = ('askyesno_warning', profile_delete_confirm.CONFIRM_TITLE)
STALE = ('askyesno_warning', stale_key_files.STALE_TITLE)
UNSAVED = ('askyesno_warning', connect_prompts.UNSAVED_TITLE)
PICK = ('pick_device', 'Select a duckyPad')
INFO = ('askokcancel', 'Info')
FOLDER = ('askdirectory', None)
# A key 21 a 2020 has no slot for, release files of a key with no ``z3`` line
# (skipped and protected, stale once key 3 is assigned) and a stray file the load skips.
MIXED_TREE = {
    'profile_info.txt': b'1 A\n2 B\n',
    'profile_A/config.txt': b'z1 One\nz21 Enc\n',
    'profile_A/key1.txt': KEY,
    'profile_A/key21.txt': KEY,
    'profile_A/key3-release.txt': KEY,
    'profile_A/notes.txt': b'kept\n',
    'profile_B/config.txt': b'z1 Bee\n',
    'profile_B/key1.txt': KEY,
}


def _tree(name: str) -> dict[str, bytes]:
    return _snapshot(TREES / name)


def _write(root: Path, files: Mapping[str, bytes]) -> None:
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)


def _snapshot(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob('*')) if p.is_file()}


# --- the scenarios -----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Step:
    """``open`` (the target folder), ``connect``, ``save``, ``key`` (slot, name, script), ``touch`` (a target file)."""

    action: str
    args: tuple[Any, ...] = ()


@dataclass(frozen=True)
class Scenario:
    tree: Mapping[str, bytes]
    steps: tuple[Step, ...]
    answers: tuple[object, ...]  # in question order; TARGET is the run's target folder
    order: tuple[tuple[str, str | None], ...]  # the (kind, title) of each question
    scan: list[Mapping[str, object]] | None = None
    fw_status: UpdateStatus = UpdateStatus.NO_UPDATE
    platform: str = 'win32'
    shown: tuple[str, ...] = ()  # the profile each device Save of the core switches the duckyPad to (F13)


SCENARIOS = {
    'open_and_save_every_data_loss_question': Scenario(
        tree=MIXED_TREE,
        steps=(
            Step('open'),
            Step('key', (2, 'Three', 'STRING three')),
            Step('touch', ('profile_Gone/key1.txt',)),
            Step('save'),
        ),
        answers=(True, False, True, None, True, True),
        order=(MADE_FROM, USE_ON, DROPPED, NOTICE, DELETE, STALE),
    ),
    'open_with_unsaved_edits': Scenario(
        tree=_tree('pro_typical'),
        steps=(Step('open'), Step('key', (0, 'New', 'STRING new')), Step('open')),
        answers=(True, True, True, True, True),
        order=(MADE_FROM, USE_ON, UNSAVED, MADE_FROM, USE_ON),
    ),
    'connect_pick_and_firmware_gate': Scenario(
        tree=_tree('pro_typical'),
        steps=(Step('connect'),),
        answers=(1, True),
        order=(PICK, INFO),
        scan=[{**PRO, 'serial': 'P0'}, {**PRO, 'fw_version': '99.0.0'}],
    ),
    'connect_pro_then_save': Scenario(
        tree=_tree('pro_typical'),
        steps=(Step('connect'), Step('touch', ('profile_Gone/key1.txt',)), Step('save')),
        answers=(True,),
        order=(DELETE,),
        scan=[PRO],
        fw_status=UpdateStatus.UPDATE_AVAILABLE,
        shown=('Coding',),  # the first profile, which Connect selects
    ),
    'connect_scan_fails_on_macos_and_opens_a_folder': Scenario(
        tree=_tree('pro_typical'),
        steps=(Step('connect'),),
        answers=(False, TARGET, True, True),
        order=(('askyesno', 'Info'), FOLDER, MADE_FROM, USE_ON),
        scan=None,
        platform='darwin',
    ),
    'connect_finds_nothing_and_opens_a_folder': Scenario(
        tree=_tree('pro_typical'),
        steps=(Step('connect'), Step('save')),
        answers=(True, TARGET, True, True),
        order=(INFO, FOLDER, MADE_FROM, USE_ON),
        scan=[],
    ),
}


# --- what both runs share: the fakes behind the flows --------------------------------------------


def _copy_ops(plan: SyncPlan, device: object, progress: object) -> None:
    """The sync as a file copy on the target, for every connection (``sync_exec`` is the Pro's)."""
    del device, progress
    sync_exec.apply_ops_msc(plan.ops)


@dataclass(frozen=True)
class Side:
    """One run's folder: the target, and the app-data folders under it."""

    root: Path
    scenario: Scenario
    opened_urls: list[str] = field(default_factory=list)
    shown_profiles: list[str] = field(default_factory=list)

    @property
    def target(self) -> Path:
        return self.root / 'target'

    def resolve(self, answer: object) -> object:
        return str(self.target) if answer == TARGET else answer

    def connect_deps(self, session: Session, ui: device_wiring.ConnectUi) -> Any:
        gui = FakeGui(scan=self.scenario.scan, drive=str(self.target), platform=self.scenario.platform)
        deps = make_connect_run(self.root, gui, session).ports.deps
        return replace(
            deps,
            pick=ui.pick,
            fw_compatible=ui.fw_compatible,
            progress=ui.progress,
            has_unsaved_changes=ui.has_unsaved_changes,
            open_mac_linux_instruction=ui.open_mac_linux_instruction,
        )

    def save_deps(self, session: Session, ui: device_wiring.SaveUi) -> Any:
        ticks = itertools.count()
        start = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)
        deps = make_save_run(
            self.root, RecordingGui(), session, apply_sync=_copy_ops, now=lambda: start + timedelta(seconds=next(ticks))
        ).ports.deps
        return replace(deps, progress=ui.progress, pump=ui.pump, show_profile=self._show_profile)

    def _show_profile(self, info: object, name: str) -> None:
        del info
        self.shown_profiles.append(name)

    def adapters(self, session: Session) -> Adapters:
        def msc_wait(status: object, pump: object) -> Any:
            del status, pump
            raise AssertionError('the drive is a fake of ConnectDeps and SaveDeps here')

        return Adapters(
            connect_deps=partial(self.connect_deps, session),
            save_deps=partial(self.save_deps, session),
            msc_wait=msc_wait,
            fw_status=lambda info: self.scenario.fw_status,
            open_url=lambda url, notice: self.opened_urls.append(url),
            load_stdlib=lambda app: None,
        )


def set_key(session: Session, slot: int, name: str, script: str) -> None:
    """The edit a later PR makes a command: name and script of a key of the first profile, if one is loaded."""
    if not session.profiles:
        return
    keylist = session.profiles[0].keylist
    key = keylist[slot]
    if key is None:
        key = keylist[slot] = dp_key()
        key.index = slot + 1
    key.name = name
    key.script = script + '\n'


@dataclass(frozen=True)
class Outcome:
    """What a run asked and showed, in order, and what it left: the model and the target's files."""

    asked: list[tuple[str, str | None, str | None]]
    statuses: list[str]
    model: tuple[object, ...]
    files: dict[str, bytes]
    steps_with_questions: list[int]

    def order(self) -> list[tuple[str, str | None]]:
        return [(kind, title) for kind, title, _ in self.asked]


def _model(session: Session, side: Side) -> tuple[object, ...]:
    device = session.device
    root = session.root_path.replace(str(side.root), '<side>')
    names = [str(profile.name) for profile in session.profiles]
    return (root, device.device_type, device.connection_type, names, session.has_unsaved_changes())


def _text(side: Side, message: str | None) -> str | None:
    return None if message is None else message.replace(str(side.root), '<side>')


# --- the direct run, as tk_gui calls the flows ---------------------------------------------------


@dataclass
class ScriptedUi:  # gate: mutable: a recorder; answers run out into the kind's No
    """Tk's dialogs and status line as the flows see them: answers from a list, then No."""

    side: Side
    answers: list[object]
    step: int = 0
    asked: list[tuple[str, str | None, str | None]] = field(default_factory=list)
    steps: list[int] = field(default_factory=list)
    statuses: list[str] = field(default_factory=list)
    shown: list[str] = field(default_factory=list)

    def _ask(self, kind: QuestionKind, title: str | None = None, message: str | None = None) -> Any:
        self.asked.append((kind.value, title, _text(self.side, message)))
        self.steps.append(self.step)
        if self.answers:
            return self.side.resolve(self.answers.pop(0))
        if kind is QuestionKind.ASKYESNO:  # as the bridge: a choice without an answer cancels
            raise ChoiceUnansweredError
        return NO_ANSWER[kind]

    def askyesno(self, title: str | None = None, message: str | None = None) -> bool:
        return self._ask(QuestionKind.ASKYESNO, title, message)

    def askokcancel(self, title: str | None = None, message: str | None = None) -> bool:
        return self._ask(QuestionKind.ASKOKCANCEL, title, message)

    def askyesno_warning(self, title: str, message: str) -> bool:
        return self._ask(QuestionKind.ASKYESNO_WARNING, title, message)

    def showinfo(self, title: str | None = None, message: str | None = None) -> None:
        self._ask(QuestionKind.SHOWINFO, title, message)

    def showerror(self, title: str | None = None, message: str | None = None) -> None:
        self._ask(QuestionKind.SHOWERROR, title, message)

    def showwarning(self, title: str | None = None, message: str | None = None) -> None:
        self._ask(QuestionKind.SHOWWARNING, title, message)

    def askdirectory(self) -> str:
        return self._ask(QuestionKind.ASKDIRECTORY)

    def askopenfilename(self, title: str) -> str:
        return self._ask(QuestionKind.ASKOPENFILENAME, title)

    def pick_device(self, rows: Sequence[str]) -> int:
        return self._ask(QuestionKind.PICK_DEVICE, 'Select a duckyPad', '\n'.join(rows))

    def set(self, text: str, /) -> None:
        self.shown.append(text)
        self.statuses.append(str(_text(self.side, text)))

    def get(self) -> str:
        return self.shown[-1] if self.shown else ''

    def update(self) -> None:
        return


def _run_direct(side: Side, answers: Sequence[object], last_step: int | None = None) -> Outcome:
    """The steps up to ``last_step`` straight through the flows; ``answers`` first, then every answer No."""
    app = new_app_state()
    session = app.session
    session.settings.stdlib_line_list = list(STDLIB_LINES)
    ui = ScriptedUi(side, list(answers))
    editor = Editor(app, EditorView(), cast('BridgeDialogs', ui))
    grid = CoreGrid(editor)  # as Tk's grid view: the profile selection and the edit controls
    adapters = side.adapters(session)
    fw_ports = FwGatePorts(
        dialogs=ui,
        label=FwLabel(),
        open_url=side.opened_urls.append,
        app_update_click=lambda: side.opened_urls.append('app update'),
        fw_status=adapters.fw_status,
        label_colors=LabelColors(fg='', bg=''),
    )
    connect_ui = device_wiring.ConnectUi(
        pick=lambda infos: ui.pick_device([dp_info_str(info) for info in infos]),
        fw_compatible=partial(fw_gate.dpp_is_fw_compatible, fw_ports),
        msc_drive=lambda info: None,
        progress=lambda text: None,
        open_mac_linux_instruction=lambda: None,
        has_unsaved_changes=session.has_unsaved_changes,
    )
    save_ui = device_wiring.SaveUi(msc_drive=lambda info: None, progress=lambda text: None, pump=lambda: None)
    connect_ports = ConnectPorts(ui, ui, grid, adapters.connect_deps(connect_ui), GRID_ERRORS)
    save_ports = SavePorts(ui, ui, grid, adapters.save_deps(save_ui))
    steps = side.scenario.steps
    for index, step in enumerate(steps[: None if last_step is None else last_step + 1]):
        ui.step = index
        match step.action:
            case 'open':
                connect_flow.open_folder(session, connect_ports, str(side.target))
            case 'connect':
                connect_flow.connect_button_click(session, connect_ports)
            case 'save' if not editor.view.editable:  # Tk's Save button is off until a load; the core says so
                ui.showerror('Error', NOTHING_LOADED_TEXT)
            case 'save':  # with the selected profile, as the core passes it (F13); Tk passes none
                selected = editor.selected_profile()
                save_flow.save_click(session, save_ports, profile_name=None if selected is None else str(selected.name))
            case 'touch':
                _write(side.target, {step.args[0]: KEY})
            case 'key':
                set_key(session, *step.args)
    return Outcome(ui.asked, ui.statuses, _model(session, side), _snapshot(side.target), ui.steps)


# --- the core run, driven by messages ------------------------------------------------------------


class SetKey(Record):
    """A test edit: ``set_key`` on the flow thread."""

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['set_key'] = 'set_key'
    slot: int
    key_name: str
    script: str


def _core_build(side: Side) -> Callable[[LineWriter, AppState], Core]:
    def build(writer: LineWriter, app: AppState) -> Core:
        app.session.settings.stdlib_line_list = list(STDLIB_LINES)
        questions = Questions(writer)
        dialogs = BridgeDialogs(questions)
        editor = Editor(app, EditorView(), dialogs)
        ops = Operations(app, dialogs, CoreStatus(writer), side.adapters(app.session), editor)
        edit = {SetKey: lambda c: set_key(app.session, c.slot, c.key_name, c.script)}
        return Core(writer, app, handlers={**ops.handlers(), **edit}, questions=questions, view=editor.view)

    return build


GONE = ('end_of_input', 'failed_write', 'new_hello')


@dataclass
class CoreRun:  # gate: mutable: the peer's record of one run
    side: Side
    peer: Peer
    answers: list[object]
    gone_at: int | None = None
    how: str = ''
    asked: list[tuple[str, str | None, str | None]] = field(default_factory=list)
    steps: list[int] = field(default_factory=list)
    statuses: list[str] = field(default_factory=list)
    replies: list[dict[str, Any]] = field(default_factory=list)
    ended: bool = False

    def send(self, cid: int, step: Step) -> None:
        if step.action == 'key':
            slot, name, script = step.args
            self.peer.submit(cid, SetKey(slot=slot, key_name=name, script=script))
        else:
            target = {'path': str(self.side.target)} if step.action == 'open' else {}
            name = 'open_folder' if step.action == 'open' else step.action
            self.peer.send({'type': 'cmd', 'id': cid, 'command': {'name': name, **target}})

    def command(self, cid: int, step: Step) -> None:
        self.send(cid, step)
        self._until_reply(cid, step)

    def _until_reply(self, cid: int, step: Step) -> None:
        while not self.ended:
            message = self.peer.recv()
            match message['type']:
                case 'status':
                    self.statuses.append(str(_text(self.side, message['text'])))
                case 'question':
                    self._question(message, step)
                case 'reply' if message['id'] == cid:
                    self.replies.append(message)
                    return

    def _question(self, message: dict[str, Any], step: Step) -> None:
        index = len(self.asked)
        text = '\n'.join(message['choices']) if message['kind'] == 'pick_device' else message['message']
        self.asked.append((message['kind'], message['title'], _text(self.side, text)))
        self.steps.append(self.side.scenario.steps.index(step))
        if index == self.gone_at and self.how == 'end_of_input':
            self.end()
            return
        if index == self.gone_at and self.how == 'new_hello':
            self.peer.send({'type': 'hello', 'protocol': PROTOCOL})
            return
        if self.gone_at is not None and index + 1 == self.gone_at and self.how == 'failed_write':
            self.peer.break_stdout()  # the write of the next question fails
            self.peer.answer(message['id'], self._answer(index, message['kind']))
            self.finish_without_end_of_input()
            return
        if self.gone_at is None or index < self.gone_at:
            self.peer.answer(message['id'], self._answer(index, message['kind']))
        else:
            self.peer.answer(message['id'], NO_ANSWER[QuestionKind(message['kind'])])

    def _answer(self, index: int, kind: str) -> object:
        return self.side.resolve(self.answers[index]) if index < len(self.answers) else NO_ANSWER[QuestionKind(kind)]

    def end(self) -> None:
        """End of file on stdin: the core finishes the command with No for every question."""
        self.peer.close()
        self.ended = True

    def finish_without_end_of_input(self) -> None:
        """Wait until the running operation ended with stdin still open, then end.

        Only the failed write can then have answered its questions: a hook that never
        fires leaves the operation waiting, and this fails on the timeout.
        """
        deadline = time.monotonic() + TIMEOUT_S
        while self.peer.core.app.operation is not None:
            assert time.monotonic() < deadline, 'the failed write did not answer the question No'
            time.sleep(0.01)
        self.end()

    def submit(self, cid: int, step: Step) -> None:
        """The step's operation through the gate at once (accepted when this returns), bypassing stdin."""
        commands = {'open': OpenFolder(path=str(self.side.target)), 'connect': Connect(), 'save': Save()}
        self.peer.submit(cid, commands[step.action])


def _run_core(
    side: Side,
    answers: Sequence[object],
    make_peer: Callable[..., Peer],
    *,
    gone_at: int | None = None,
    how: str = '',
    first_asking_step: int = 0,
) -> Outcome:
    """The steps as messages. A failed write at the first question breaks stdout before ``first_asking_step``."""
    peer = make_peer(build=_core_build(side))
    peer.hello()
    run = CoreRun(side, peer, list(answers), gone_at, how)
    for cid, step in enumerate(side.scenario.steps, start=1):
        if run.ended:
            break
        if step.action == 'touch':
            _write(side.target, {step.args[0]: KEY})
            continue
        if gone_at == 0 and how == 'failed_write' and cid - 1 == first_asking_step:
            peer.break_stdout()
            run.submit(cid, step)
            run.finish_without_end_of_input()
            break
        run.command(cid, step)
    if not run.ended:
        peer.close()
    assert all(reply['ok'] for reply in run.replies), run.replies
    return Outcome(run.asked, run.statuses, _model(peer.core.app.session, side), _snapshot(side.target), run.steps)


@pytest.fixture
def make_peer() -> Iterator[Callable[..., Peer]]:
    peers: list[Peer] = []

    def make(**kwargs: Any) -> Peer:
        peers.append(Peer(**kwargs))
        return peers[-1]

    yield make
    for peer in peers:
        peer.close()


def _side(tmp_path: Path, name: str, scenario: Scenario) -> Side:
    side = Side(tmp_path / name, scenario)
    _write(side.target, scenario.tree)
    return side


@pytest.mark.parametrize('name', SCENARIOS)
def test_the_core_asks_what_tk_asks_in_its_order(tmp_path: Path, make_peer: Callable[..., Peer], name: str) -> None:
    scenario = SCENARIOS[name]
    direct_side = _side(tmp_path, 'direct', scenario)
    direct = _run_direct(direct_side, scenario.answers)
    core_side = _side(tmp_path, 'core', scenario)
    core = _run_core(core_side, scenario.answers, make_peer)
    assert direct.order() == list(scenario.order)
    assert core_side.shown_profiles == direct_side.shown_profiles == list(scenario.shown)
    assert core.asked == direct.asked
    assert core.statuses == direct.statuses
    assert core.model == direct.model
    assert core.files == direct.files


def _gone_cases() -> Iterator[tuple[str, int, str]]:
    for name, scenario in SCENARIOS.items():
        for index in range(len(scenario.order)):
            for how in GONE:
                yield name, index, how


@pytest.mark.parametrize(('name', 'index', 'how'), list(_gone_cases()))
def test_a_peer_that_disappears_at_a_question_answers_it_no(
    tmp_path: Path, make_peer: Callable[..., Peer], name: str, index: int, how: str
) -> None:
    """The question at ``index`` and every later one count as No; nothing else differs from such a direct run.

    End of file and a new ``hello`` come once the question arrived. A failed write is the
    question's own: stdout breaks right after the one before it was answered.
    """
    scenario = SCENARIOS[name]
    full = _run_direct(_side(tmp_path, 'reference', scenario), scenario.answers)
    answers = scenario.answers[:index]
    if how == 'new_hello':
        last_step = None
    elif how == 'end_of_input':
        last_step = full.steps_with_questions[index]
    else:
        last_step = full.steps_with_questions[max(index - 1, 0)]
    direct = _run_direct(_side(tmp_path, 'direct', scenario), answers, last_step)
    first = full.steps_with_questions[0]
    core = _run_core(
        _side(tmp_path, 'core', scenario), answers, make_peer, gone_at=index, how=how, first_asking_step=first
    )
    seen = {'failed_write': direct.asked[:index], 'end_of_input': direct.asked[: index + 1]}.get(how, direct.asked)
    assert core.asked == seen
    assert core.model == direct.model
    assert core.files == direct.files


# --- the gate during a real Save --------------------------------------------------------------------


def test_commands_during_a_save_at_its_question_are_refused(tmp_path: Path, make_peer: Callable[..., Peer]) -> None:
    """While Save waits for an answer, every edit and operation is refused at once; queries and answers still work."""
    scenario = SCENARIOS['open_and_save_every_data_loss_question']
    side = _side(tmp_path, 'core', scenario)
    peer = make_peer(build=_core_build(side))
    peer.hello()
    run = CoreRun(side, peer, list(scenario.answers))
    run.command(1, Step('open'))
    peer.send({'type': 'cmd', 'id': 2, 'command': {'name': 'save'}})
    question = peer.recv_until_type('question')
    assert (question['kind'], question['title']) == DROPPED
    commands = [{'name': 'save'}, {'name': 'connect'}, {'name': 'open_folder', 'path': str(side.target)}]
    for cid, command in enumerate(commands, start=3):
        peer.send({'type': 'cmd', 'id': cid, 'command': command})
    peer.submit(6, SetKey(slot=0, key_name='x', script='STRING x'))
    peer.send({'type': 'cmd', 'id': 7, 'command': {'name': 'get_state'}})
    got = peer.recv_until_reply(7)
    refused = [m for m in got if m['type'] == 'reply' and not m['ok']]
    refusals = sorted((m['id'], m['error']['code'], m['error']['message']) for m in refused)
    assert refusals == [(cid, 'refused', 'save is running') for cid in range(3, 7)]
    assert got[-2]['type'] == 'state'
    assert got[-2]['operation'] == 'save'
    peer.answer(question['id'], False)  # No to the dropped keys: Save stops before it writes
    end = peer.recv_until_reply(2)
    assert end[-1]['ok'] is True
    assert end[-2]['operation'] is None
    assert _snapshot(side.target) == MIXED_TREE


# --- the stdlib fetch ------------------------------------------------------------------------------


def test_save_waits_for_a_running_stdlib_fetch_before_the_compile(
    tmp_path: Path, make_peer: Callable[..., Peer]
) -> None:
    """Tk's order (owner decision 5): the fetch ends and its result is applied, then the compile starts."""
    scenario = SCENARIOS['open_with_unsaved_edits']
    side = _side(tmp_path, 'core', scenario)
    peer = make_peer(build=_core_build(side))
    peer.hello()
    CoreRun(side, peer, list(scenario.answers)).command(1, Step('open'))
    applied: list[str] = []
    fetching = threading.Event()
    peer.core.app.background.start(
        startup_checks.STDLIB_FETCH, lambda: fetching.wait(TIMEOUT_S), lambda _result: applied.append('applied')
    )
    peer.send({'type': 'cmd', 'id': 2, 'command': {'name': 'save'}})
    first = peer.recv_until_type('status')
    assert first['text'] == startup_checks.STDLIB_WAIT_STATUS
    assert applied == []
    fetching.set()
    while (status := peer.recv_until_type('status'))['text'] != save_flow.COMPILE_STATUS:
        assert status['text'] != save_flow.COMPILE_STATUS
    assert applied == ['applied']
    assert peer.recv_until_reply(2)[-1]['ok'] is True


def test_a_finished_background_call_is_applied_on_the_flow_thread_while_idle(make_peer: Callable[..., Peer]) -> None:
    """As Tk's ``repeat_func``: no command needed, and never on the thread that reads stdin."""
    peer = make_peer()
    peer.hello()
    threads: list[str] = []
    done = threading.Event()

    def apply(_result: object) -> None:
        threads.append(threading.current_thread().name)
        done.set()

    peer.core.app.background.start('test-call', lambda: None, apply)
    assert done.wait(TIMEOUT_S)
    assert threads == ['core-flow']


def test_save_with_nothing_loaded_says_so_and_writes_nothing(tmp_path: Path, make_peer: Callable[..., Peer]) -> None:
    """Tk's Save button is off until a load; the core answers such a Save with one error and no backup."""
    side = _side(tmp_path, 'core', SCENARIOS['open_with_unsaved_edits'])
    peer = make_peer(build=_core_build(side))
    peer.hello()
    peer.send({'type': 'cmd', 'id': 1, 'command': {'name': 'save'}})
    question = peer.recv_until_type('question')
    assert (question['kind'], question['message']) == ('showerror', NOTHING_LOADED_TEXT)
    peer.answer(question['id'], None)
    assert peer.recv_until_reply(1)[-1]['ok'] is True
    assert not (side.root / 'backups').exists()


def test_a_malformed_answer_is_an_error_message_and_counts_as_no(
    tmp_path: Path, make_peer: Callable[..., Peer]
) -> None:
    """Not a reply: question ids and command ids are separate counters. The question must not stay open."""
    scenario = SCENARIOS['open_with_unsaved_edits']
    side = _side(tmp_path, 'core', scenario)
    peer = make_peer(build=_core_build(side))
    peer.hello()
    peer.send({'type': 'cmd', 'id': 1, 'command': {'name': 'open_folder', 'path': str(side.target)}})
    question = peer.recv_until_type('question')
    assert question['id'] == 1
    peer.send({'type': 'answer', 'id': question['id'], 'value': 1.5})
    error = peer.recv()
    assert (error['type'], error['error']['code']) == ('error', 'bad_message')
    end = peer.recv_until_reply(1)  # the made-from choice got no answer: Open folder loads nothing
    assert end[-1]['ok'] is True
    assert [m for m in end if m['type'] == 'question'] == []
    assert peer.core.app.session.root_path == ''


def _open(peer: Peer, side: Side, cid: int, answers: Sequence[object]) -> list[dict[str, Any]]:
    """``open_folder`` on the target, answering its questions from ``answers`` in turn; its messages."""
    peer.send({'type': 'cmd', 'id': cid, 'command': {'name': 'open_folder', 'path': str(side.target)}})
    got: list[dict[str, Any]] = []
    left = list(answers)
    while not ((message := peer.recv())['type'] == 'reply' and message['id'] == cid):
        got.append(message)
        if message['type'] == 'question':
            peer.answer(message['id'], left.pop(0))
    return [*got, message]


@pytest.mark.parametrize('how', ['new_hello', 'refused_hello', 'end_of_input', 'malformed_answer'])
@pytest.mark.parametrize('at', ['made_from', 'use_on'])
def test_a_model_question_without_an_answer_keeps_the_previous_target(
    tmp_path: Path, make_peer: Callable[..., Peer], at: str, how: str
) -> None:
    """No means the duckyPad 2020 here, so a gone UI must not answer No: the load is cancelled (B6 keeps the target).

    The first Open loads the folder as a Pro folder for a Pro; the second one loses its UI at a model question.
    """
    side = _side(tmp_path, 'core', SCENARIOS['open_with_unsaved_edits'])
    peer = make_peer(build=_core_build(side))
    peer.hello()
    assert _open(peer, side, 1, [True, True])[-1]['ok'] is True
    session = peer.core.app.session
    before = _model(session, side)
    peer.send({'type': 'cmd', 'id': 2, 'command': {'name': 'open_folder', 'path': str(side.target)}})
    made_from = peer.recv_until_type('question')
    question = made_from
    if at == 'use_on':
        peer.answer(made_from['id'], False)  # a 2020 folder, to be sure the answer below decides nothing
        question = peer.recv_until_type('question')
    assert question['kind'] == 'askyesno'
    match how:
        case 'new_hello':
            peer.send({'type': 'hello', 'protocol': PROTOCOL})
        case 'refused_hello':
            peer.send({'type': 'hello', 'protocol': PROTOCOL + 1})
        case 'end_of_input':
            peer.close()
        case 'malformed_answer':
            peer.send({'type': 'answer', 'id': question['id'], 'value': 'yes'})
    peer.close()
    assert _model(session, side) == before
    assert session.device.device_type == session.device.dp24


def test_a_scan_failed_choice_without_an_answer_loads_nothing(tmp_path: Path, make_peer: Callable[..., Peer]) -> None:
    """macOS and Linux: Yes opens the notes, No asks for a folder. A gone UI does neither."""
    scenario = replace(SCENARIOS['connect_finds_nothing_and_opens_a_folder'], scan=None, platform='darwin')
    side = _side(tmp_path, 'core', scenario)
    peer = make_peer(build=_core_build(side))
    peer.hello()
    peer.send({'type': 'cmd', 'id': 1, 'command': {'name': 'connect'}})
    question = peer.recv_until_type('question')
    assert (question['kind'], question['title']) == ('askyesno', 'Info')
    peer.send({'type': 'hello', 'protocol': PROTOCOL})
    end = peer.recv_until_reply(1)
    assert end[-1]['ok'] is True
    assert [m for m in end if m['type'] == 'question'] == []
    assert side.opened_urls == []
    assert peer.core.app.session.root_path == ''


def test_the_real_adapters_build_save_deps_through_device_wiring() -> None:
    """``Adapters.real`` builds Save's deps with ``device_wiring.save_deps``: the F13 profile switch included."""
    ui = device_wiring.SaveUi(msc_drive=lambda info: None, progress=lambda text: None, pump=lambda: None)
    deps = Adapters.real(AppConfig.from_env({})).save_deps(ui)
    assert deps.show_profile is hid_op.show_profile
    assert (deps.msc_drive, deps.progress, deps.pump) == (ui.msc_drive, ui.progress, ui.pump)
