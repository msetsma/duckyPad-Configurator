"""F18 R9: the core shows Save's steps and its result, and only listens to Save.

The real ``save_flow.save_click`` compiles and writes a real profile, plans the sync for real against a device tree
in ``tmp_path`` and stubs every device call (``save_fakes``). ``SaveFeedback`` wraps its ports as the core does.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import pytest
from app_state_support import make_session
from profile_support import add_blank_key, key_at
from save_fakes import RecordingGui, SaveRun, make_save_run

from dpconfig.domain import duck_objs
from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.domain.domain_errors import DeviceError, EjectTimeoutError
from dpconfig.domain.sync_plan import SyncPlan
from dpconfig.entrypoints.core_process.protocol import SaveResult, SaveStep
from dpconfig.entrypoints.core_process.save_feedback import SaveFeedback, planned_steps


KEY = b'STRING old\n'
CONNECTIONS = ['usbmsc', 'hidmsg', 'local_dir']
DEVICE_TREE = {'profile_A/key1.txt': KEY, 'profile_B/key1.txt': KEY}
SHOWN = {
    'usbmsc': ['compile', 'backup', 'write', 'eject', 'reboot'],
    'hidmsg': ['compile', 'backup', 'write', 'reboot'],
    'local_dir': ['compile', 'backup', 'write'],
}


@dataclass(frozen=True)
class YesGui(RecordingGui):
    """Answers Yes to the delete question; records the sync."""

    def askyesno_warning(self, title: str, message: str, *, buttons: object = None) -> bool:
        del message
        self.calls.append(f'ask:{title}')
        return True


@dataclass(frozen=True)
class Heard:
    messages: list[SaveStep | SaveResult] = field(default_factory=list)

    def steps(self) -> list[str]:
        return [str(m.step) for m in self.messages if isinstance(m, SaveStep)]

    def results(self) -> list[SaveResult]:
        return [m for m in self.messages if isinstance(m, SaveResult)]


def _profile(name: str) -> duck_objs.dp_profile:
    profile = duck_objs.dp_profile()
    profile.name = name
    add_blank_key(profile, 0)
    key_at(profile, 0).name = 'K'
    key_at(profile, 0).script = 'STRING new\n'
    return profile


def _run(
    tmp_path: Path, gui: RecordingGui, connection: str, names: tuple[str, ...] = ('A', 'C'), **deps: object
) -> SaveRun:
    device_root = tmp_path / 'device'
    for rel, content in DEVICE_TREE.items():
        (device_root / rel).parent.mkdir(parents=True, exist_ok=True)
        (device_root / rel).write_bytes(content)
    device = DuckyPadDevice()
    device.connection_type = getattr(device, connection)
    device.info_dict = {'hid_path': b'x'}
    state = make_session(device=device, root_path=str(device_root), profiles=[_profile(name) for name in names])
    defaults = {'apply_sync': gui.record('sync'), 'refresh_hid_mirror': gui.record('mirror')}
    return make_save_run(tmp_path, gui, state, **{**defaults, **deps})


def _heard(run: SaveRun) -> tuple[SaveRun, Heard]:
    heard = Heard()
    feedback = SaveFeedback(heard.messages.append, run.state.device)
    observed = SaveRun(state=run.state, ports=feedback.observe(run.ports), steps=run.steps)
    return observed, heard


@pytest.mark.parametrize('connection', CONNECTIONS)
def test_a_save_shows_each_planned_step_once_in_order_then_what_changed(tmp_path: Path, connection: str) -> None:
    run, heard = _heard(_run(tmp_path, YesGui(), connection))
    run.save_click()
    assert heard.steps() == SHOWN[connection] == [str(step) for step in planned_steps(run.state.device)]
    assert {m.steps for m in heard.messages if isinstance(m, SaveStep)} == {planned_steps(run.state.device)}
    assert heard.results() == [SaveResult(added=('C',), changed=('A',), removed=('B',), other=True)]


@pytest.mark.parametrize('connection', CONNECTIONS)
def test_the_feedback_changes_no_question_status_or_device_call(tmp_path: Path, connection: str) -> None:
    plain_gui, heard_gui = YesGui(), YesGui()
    _run(tmp_path / 'plain', plain_gui, connection).save_click()
    run, _ = _heard(_run(tmp_path / 'heard', heard_gui, connection))
    run.save_click()
    assert heard_gui.calls == plain_gui.calls
    assert 'sync' in heard_gui.calls


def test_a_failed_eject_stops_the_steps_at_the_eject_and_still_says_what_was_written(tmp_path: Path) -> None:
    def eject(path: str) -> None:
        raise EjectTimeoutError(path)

    run, heard = _heard(_run(tmp_path, YesGui(), 'usbmsc', eject=eject))
    run.save_click()
    assert heard.steps() == ['compile', 'backup', 'write', 'eject']
    assert heard.results() == [SaveResult(added=('C',), changed=('A',), removed=('B',), other=True)]


def test_a_failed_sync_sends_no_result(tmp_path: Path) -> None:
    def apply_sync(plan: SyncPlan, device: object, progress: object) -> None:
        del plan, device, progress
        raise DeviceError('no answer')

    run, heard = _heard(_run(tmp_path, YesGui(), 'usbmsc', apply_sync=apply_sync))
    run.save_click()
    assert (heard.steps(), heard.results()) == (['compile', 'backup', 'write'], [])


@dataclass(frozen=True)
class NoGui(RecordingGui):
    def askyesno_warning(self, title: str, message: str, *, buttons: object = None) -> bool:
        del title, message
        return False


def test_a_cancelled_save_ends_at_its_backup_with_no_result(tmp_path: Path) -> None:
    run, heard = _heard(_run(tmp_path, NoGui(), 'usbmsc'))
    run.save_click()
    assert (heard.steps(), heard.results()) == (['compile', 'backup'], [])


def test_a_refused_save_sends_nothing(tmp_path: Path) -> None:
    gui = RecordingGui()
    run, heard = _heard(_run(tmp_path, gui, 'usbmsc', names=('A.',)))
    run.save_click()
    assert gui.calls[-1] == 'status:Save cancelled'
    assert heard.messages == []


@pytest.mark.parametrize('error', [PermissionError('denied'), FileNotFoundError('gone')])
def test_a_plan_whose_changes_cannot_be_read_still_syncs(
    tmp_path: Path, error: OSError, caplog: pytest.LogCaptureFixture
) -> None:
    """The backup cannot be listed: the result line is logged and dropped, and the Save syncs as without feedback.

    ``OSError`` is the only error reading the changes can raise (B201, ``test_save_changes``)."""
    synced: list[SyncPlan] = []

    def unreadable(job: Callable[[], object]) -> object:
        del job
        raise error

    run = make_save_run(
        tmp_path, RecordingGui(), make_session(), file_job=unreadable, apply_sync=lambda plan, d, p: synced.append(plan)
    )
    heard = Heard()
    ports = SaveFeedback(heard.messages.append, DuckyPadDevice()).observe(run.ports)
    plan = SyncPlan(device_root='d', model_root='m', ops=())
    ports.deps.apply_sync(plan, DuckyPadDevice(), None)
    assert (synced, heard.messages) == ([plan], [])
    assert [r.levelname for r in caplog.records if r.name.endswith('save_feedback')] == ['WARNING']
