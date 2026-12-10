"""Steps 8.3, 8.4 (B11): which of Connect's and Save's calls run on the worker, and that the flows do not notice."""

import dataclasses
import shutil
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import pytest
from app_state_support import make_session
from connect_fakes import FakeGui, make_connect_run
from profile_support import TREES, add_blank_key, key_at
from save_fakes import RecordingGui, SaveRun, make_save_run

from dpconfig.adapters.load_report import LoadReport, SkippedPath, SkipReason
from dpconfig.adapters.progress_report import ProgressCallback
from dpconfig.domain import duck_objs
from dpconfig.domain.device_model import DP_MODEL_OG_DUCKYPAD, DuckyPadDevice
from dpconfig.domain.domain_errors import (
    DeviceBackupError,
    DeviceError,
    EjectTimeoutError,
    MirrorUpdateError,
    ProfileImportError,
    ProfileLoadError,
    SyncDeleteError,
)
from dpconfig.service_layer import file_sync, load_notice, save_flow, stale_key_files
from dpconfig.service_layer.drive_wait import MscWait, msc_drive_path
from dpconfig.service_layer.offload import offload_connect, offload_drive_wait, offload_fw_gate, offload_save
from dpconfig.service_layer.ui_ports import FwGatePorts
from dpconfig.service_layer.update_label import LabelColors, UpdateLabel
from dpconfig.service_layer.worker import JobRunner


CONNECT_JOBS = {'scan', 'wait_for_start', 'sync_rtc', 'sleep', 'dump_sd', 'load_tree'}
SAVE_JOBS = {
    'linked_profiles',
    'linked_files',
    'plan_sync',
    'free_backup_path',
    'back_up_tree',
    'apply_sync',
    'eject',
    'sw_reset',
    'refresh_hid_mirror',
    'import_zip',
    'prune_backups',
    'file_job',
    'show_profile',
}


class CallError(OSError):
    """What an offloaded call raises."""


@dataclass(frozen=True)
class PumpGui(FakeGui):
    """Connect's fake with the status line's ``update``, which the offload pumps."""

    def update(self) -> None:
        return


@dataclass(frozen=True)
class SaveGui(RecordingGui):
    """Save's fake; every status text and dialog also notes whether it ran on the main thread."""

    on_main: list[bool] = field(default_factory=list)

    def _note(self) -> None:
        self.on_main.append(threading.current_thread() is threading.main_thread())

    def set(self, text: str, /) -> None:
        self._note()
        super().set(text)

    def showerror(self, title: str | None = None, message: str | None = None) -> None:
        self._note()
        super().showerror(title, message)


def _is_worker() -> bool:
    return threading.current_thread() is not threading.main_thread()


def _changed_fields(before: object, after: object) -> set[str]:
    assert dataclasses.is_dataclass(before)
    names = [item.name for item in dataclasses.fields(before)]
    return {name for name in names if getattr(before, name) is not getattr(after, name)}


def test_connect_offloads_the_device_and_load_calls_only(tmp_path: Path) -> None:
    ports = make_connect_run(tmp_path, PumpGui(), make_session()).ports
    offloaded = offload_connect(ports, JobRunner())
    assert _changed_fields(ports, offloaded) == {'deps'}
    assert _changed_fields(ports.deps, offloaded.deps) == CONNECT_JOBS


def test_save_offloads_the_file_sync_and_device_calls_only(tmp_path: Path) -> None:
    ports = make_save_run(tmp_path, RecordingGui(), make_session()).ports
    offloaded = offload_save(ports, JobRunner())
    assert _changed_fields(ports, offloaded) == {'deps'}
    assert _changed_fields(ports.deps, offloaded.deps) == SAVE_JOBS


SAVE_CALLS: dict[str, tuple[object, ...]] = {
    'linked_profiles': ('root',),
    'linked_files': ('root', 'scope'),
    'plan_sync': ('root', 'backup', frozenset({'kept'})),
    'free_backup_path': ('backup',),
    'back_up_tree': ('root', 'copy', 'duckyPad'),
    'eject': ('root',),
    'sw_reset': ('info',),
    'refresh_hid_mirror': ('mirror', 'backup', frozenset({'kept'})),
    'import_zip': ('profile.zip', 'temp'),
    'prune_backups': ('backups', ('backups/new', 'root')),
    'show_profile': ('info', 'work'),
}


@pytest.mark.parametrize('name', list(SAVE_CALLS))
def test_save_call_passes_its_arguments_and_result_and_error(tmp_path: Path, name: str) -> None:
    seen: list[tuple[object, ...]] = []
    error = CallError('no')

    def call(*args: object) -> str:
        seen.append((*args, _is_worker()))
        if len(seen) > 1:
            raise error
        return 'result'

    run = make_save_run(tmp_path, RecordingGui(), make_session()).with_deps(**{name: call})
    offloaded = getattr(offload_save(run.ports, JobRunner()).deps, name)
    assert offloaded(*SAVE_CALLS[name]) == 'result'
    with pytest.raises(CallError) as caught:
        offloaded(*SAVE_CALLS[name])
    assert caught.value is error
    assert seen == [(*SAVE_CALLS[name], True)] * 2


def _dump_call(tmp_path: Path, work: Callable[..., bool]) -> Callable[[ProgressCallback | None], object]:
    ports = make_connect_run(tmp_path, PumpGui(), make_session(), dump_sd=work).ports
    deps = offload_connect(ports, JobRunner()).deps
    return lambda progress: deps.dump_sd(b'path', 'dump', 'backup', progress)


def _start_call(tmp_path: Path, work: Callable[..., bool]) -> Callable[[ProgressCallback | None], object]:
    ports = make_connect_run(tmp_path, PumpGui(), make_session(), wait_for_start=work).ports
    deps = offload_connect(ports, JobRunner()).deps
    return lambda progress: deps.wait_for_start({}, progress)


def _sync_call(tmp_path: Path, work: Callable[..., bool]) -> Callable[[ProgressCallback | None], object]:
    ports = make_save_run(tmp_path, RecordingGui(), make_session(), apply_sync=work).ports
    deps = offload_save(ports, JobRunner()).deps
    plan = file_sync.SyncPlan(device_root='root', model_root='backup', ops=())
    return lambda progress: deps.apply_sync(plan, DuckyPadDevice(), progress)


@pytest.mark.parametrize('make', [_dump_call, _start_call, _sync_call])
def test_progress_of_the_worker_is_shown_on_the_main_thread(
    tmp_path: Path, make: Callable[[Path, Callable[..., bool]], Callable[[ProgressCallback | None], object]]
) -> None:
    shown: list[tuple[str, bool]] = []
    ran_on_worker: list[bool] = []

    def work(*args: object) -> bool:
        ran_on_worker.append(_is_worker())
        report = args[-1]
        assert callable(report)
        report('one')
        report('two')
        return True

    call = make(tmp_path, work)
    assert call(lambda text: shown.append((text, _is_worker()))) is True
    assert call(None) is True
    assert shown == [('one', False), ('two', False)]
    assert ran_on_worker == [True, True]


def test_connect_loads_a_dp20_through_the_worker(tmp_path: Path) -> None:
    info = {'dp_model': DP_MODEL_OG_DUCKYPAD, 'hid_path': b'x', 'serial': 'S'}
    gui = PumpGui(scan=[info])
    run = make_connect_run(tmp_path, gui, make_session())
    dataclasses.replace(run, ports=offload_connect(run.ports, JobRunner())).connect_button_click()
    assert gui.calls.count('dump_sd') == 1
    assert run.state.device.connection_type == run.state.device.hidmsg
    assert len(run.state.profiles) > 0


@pytest.mark.parametrize(
    ('name', 'error', 'title'),
    [('dump_sd', DeviceError('silent'), 'error:silent'), ('load_tree', ProfileLoadError('bad tree'), 'error:bad tree')],
)
def test_connect_shows_the_workers_error_and_restores(tmp_path: Path, name: str, error: Exception, title: str) -> None:
    def fail(*args: object, **kwargs: object) -> None:
        del args, kwargs
        raise error

    gui = PumpGui(scan=[{'dp_model': DP_MODEL_OG_DUCKYPAD, 'hid_path': b'x', 'serial': 'S'}])
    run = make_connect_run(tmp_path, gui, make_session(root_path='before'), **{name: fail})
    dataclasses.replace(run, ports=offload_connect(run.ports, JobRunner())).connect_button_click()
    assert any(call.startswith(title) for call in gui.calls)
    assert run.state.root_path == 'before'
    assert run.state.profiles == []


def _local_save(tmp_path: Path, gui: RecordingGui, **deps: object) -> SaveRun:
    """A Pro folder with one new profile to save, its calls offloaded."""
    card = tmp_path / 'card'
    shutil.copytree(TREES / 'pro_typical', card)
    profile = duck_objs.dp_profile()
    profile.name = 'New'
    add_blank_key(profile, 0)
    key_at(profile, 0).name = 'K'
    key_at(profile, 0).script = 'STRING a\n'
    state = make_session(profiles=[profile], root_path=str(card))
    state.device.device_type, state.device.connection_type = state.device.dp24, state.device.local_dir
    run = make_save_run(tmp_path, gui, state, apply_sync=file_sync.apply_sync).with_deps(**deps)
    return dataclasses.replace(run, ports=offload_save(run.ports, JobRunner()))


@dataclass(frozen=True)
class YesGui(SaveGui):
    """Answers Yes to Save's delete question."""

    def askyesno_warning(self, title: str, message: str) -> bool:
        del title, message
        self._note()
        return True


def test_save_through_the_worker_makes_the_folder_equal_to_the_model(tmp_path: Path) -> None:
    gui = YesGui()
    run = _local_save(tmp_path, gui)
    run.save_click()
    assert gui.calls[-1] == 'status:Done!'
    assert [path.name for path in (tmp_path / 'card').glob('profile_*/')] == ['profile_New']
    assert set(gui.on_main) == {True}


@pytest.mark.parametrize(
    ('name', 'error', 'last'),
    [
        ('linked_profiles', PermissionError('denied'), 'status:Save cancelled'),
        ('linked_files', PermissionError('denied'), 'status:Save cancelled'),
        ('back_up_tree', DeviceBackupError('no room'), 'status:Save cancelled'),
        ('apply_sync', SyncDeleteError('locked'), 'error:locked'),
        ('apply_sync', MirrorUpdateError('no copy'), 'error:no copy'),
        ('plan_sync', OSError('odd tree'), 'info:odd tree'),
    ],
)
def test_save_handles_the_workers_errors_as_before(tmp_path: Path, name: str, error: Exception, last: str) -> None:
    """The order of the steps too: a refused link check writes nothing, the new backup included (B108, B110)."""

    def fail(*args: object) -> None:
        del args
        raise error

    gui = YesGui()
    run = _local_save(tmp_path, gui, **{name: fail})
    run.save_click()
    assert gui.calls[-1].splitlines()[0] == last
    assert (tmp_path / 'backups').exists() is (name not in {'linked_profiles', 'linked_files'})
    assert (tmp_path / 'card' / 'profile_New').exists() is False
    assert set(gui.on_main) == {True}


JOB_WAIT_S = 10
JOB_CALLS: dict[str, tuple[object, ...]] = {
    **SAVE_CALLS,
    'apply_sync': ('plan', 'device', None),
    'dump_sd': (b'path', 'dump', 'backup', None),
    'load_tree': ('root',),
    'scan': (),
    'sync_rtc': (b'path',),
    'wait_for_start': ({'hid_msg': []}, None),
    'sleep': (0.1,),
}


@pytest.mark.parametrize('name', sorted((CONNECT_JOBS | SAVE_JOBS) - {'file_job'}))
def test_every_job_pumps_the_status_line_while_it_runs(tmp_path: Path, name: str) -> None:
    pumped = threading.Event()

    @dataclass(frozen=True)
    class ConnectPump(FakeGui):
        def update(self) -> None:
            pumped.set()

    @dataclass(frozen=True)
    class SavePump(RecordingGui):
        def update(self) -> None:
            pumped.set()

    def job(*args: object) -> bool:
        del args
        return pumped.wait(JOB_WAIT_S)

    if name in CONNECT_JOBS:
        connect = make_connect_run(tmp_path, ConnectPump(), make_session(), **{name: job})
        deps: object = offload_connect(connect.ports, JobRunner()).deps
    else:
        save = make_save_run(tmp_path, SavePump(), make_session()).with_deps(**{name: job})
        deps = offload_save(save.ports, JobRunner()).deps
    assert getattr(deps, name)(*JOB_CALLS[name]) is True


@dataclass(frozen=True)
class WaitLog:
    """The drive wait's outside calls, each with whether it ran on the worker; the drive shows up after one sleep."""

    calls: list[tuple[str, bool]] = field(default_factory=list)

    def note(self, name: str) -> None:
        self.calls.append((name, _is_worker()))

    def get_drive(self, label: str) -> str | None:
        del label
        self.note('get_drive')
        return 'E:' if ('sleep', True) in self.calls else None

    def sw_reset(self, info: object, *, reboot_into_usb_msc_mode: int) -> None:
        del info
        assert reboot_into_usb_msc_mode == 1
        self.note('sw_reset')

    def status(self, text: str) -> None:
        del text
        self.note('status')

    def sleep(self, seconds: float) -> None:
        del seconds
        self.note('sleep')

    def clock(self) -> float:
        assert not _is_worker()
        return 0.0


def test_drive_wait_looks_resets_and_sleeps_on_the_worker() -> None:
    log = WaitLog()
    pumped_on_worker: set[bool] = set()
    wait = MscWait(
        mountpoint='MYPAD',
        timeout_s=5,
        get_drive=log.get_drive,
        sw_reset=log.sw_reset,
        status=log.status,
        pump=lambda: pumped_on_worker.add(_is_worker()),
        sleep=log.sleep,
        clock=log.clock,
    )
    offloaded = offload_drive_wait(wait, JobRunner())
    assert _changed_fields(wait, offloaded) == {'run_lookup', 'sw_reset', 'sleep'}
    assert msc_drive_path({'hid_msg': []}, offloaded) == 'E:'
    looked, shown = ('get_drive', True), ('status', False)
    assert log.calls == [looked, ('sw_reset', True), looked, shown, ('sleep', True), looked, shown]
    assert pumped_on_worker == {False}


def test_drive_wait_count_moves_while_the_lookup_blocks_the_worker() -> None:
    """B184: the pump writes the count while one lookup runs, on the caller's thread, here and in the core process."""
    now = [0.0]
    statuses: list[str] = []
    counted = threading.Event()
    lookups: list[bool] = []

    def clock() -> float:
        assert not _is_worker()
        now[0] += 0.4
        return now[0]

    def status(text: str) -> None:
        assert not _is_worker()
        statuses.append(text)
        if text:
            counted.set()

    def get_drive(label: str) -> str | None:
        del label
        lookups.append(_is_worker())
        if len(lookups) == 1:
            return None
        assert counted.wait(JOB_WAIT_S)
        return 'E:'

    wait = MscWait(
        mountpoint='MYPAD',
        timeout_s=5,
        get_drive=get_drive,
        sw_reset=lambda info, **kwargs: None,
        status=status,
        pump=lambda: None,
        sleep=lambda seconds: None,
        clock=clock,
    )
    assert msc_drive_path({'hid_msg': []}, offload_drive_wait(wait, JobRunner())) == 'E:'
    assert lookups == [True, True]
    assert statuses[-1] == ''
    counts = [int(text.rsplit(' ', 1)[1]) for text in statuses[:-1]]
    assert counts
    assert counts == sorted(counts, reverse=True)
    assert len(set(counts)) == len(counts)
    assert all(text.startswith('duckyPad detected! Waiting for storage... ') for text in statuses[:-1])


class StubLabel:
    """An update label nobody draws."""

    def show(self, style: UpdateLabel, on_click: Callable[[], object] | None) -> None:
        del style, on_click


def test_fw_gate_checks_for_updates_on_the_worker_and_pumps() -> None:
    pumped = threading.Event()

    def fw_status(info: object) -> int:
        del info
        assert _is_worker()
        return int(pumped.wait(JOB_WAIT_S))

    gui = RecordingGui()
    ports = FwGatePorts(
        dialogs=gui,
        label=StubLabel(),
        open_url=gui.record('url'),
        app_update_click=gui.record('update'),
        fw_status=fw_status,
        label_colors=LabelColors(fg='black', bg='grey'),
    )
    offloaded = offload_fw_gate(ports, JobRunner(), pumped.set)
    assert _changed_fields(ports, offloaded) == {'fw_status'}
    assert offloaded.fw_status({}) == 1


def test_save_warns_about_the_workers_eject_timeout(tmp_path: Path) -> None:
    """The exception crosses the thread, the files are on the card and the reboot never runs."""

    def eject(path: str) -> None:
        raise EjectTimeoutError(path)

    gui = YesGui()
    run = _local_save(tmp_path, gui, eject=eject)
    run.state.device.connection_type = run.state.device.usbmsc
    run.state.device.info_dict = {'hid_path': b'x'}  # B175: Save looks the drive up by its label
    run.save_click()
    assert gui.calls[-2:] == ['status:Saved, but not ejected', 'warning']
    assert 'reset' not in gui.calls
    assert (tmp_path / 'card' / 'profile_New').is_dir()


def test_file_job_runs_on_the_worker_pumps_and_raises_the_same_error(tmp_path: Path) -> None:
    pumped = threading.Event()
    error = CallError('drive gone')

    @dataclass(frozen=True)
    class PumpedGui(RecordingGui):
        def update(self) -> None:
            assert not _is_worker()
            pumped.set()

    def fail() -> None:
        raise error

    file_job = offload_save(make_save_run(tmp_path, PumpedGui(), make_session()).ports, JobRunner()).deps.file_job
    assert file_job(lambda: (_is_worker(), pumped.wait(JOB_WAIT_S))) == (True, True)
    with pytest.raises(CallError) as caught:
        file_job(fail)
    assert caught.value is error


OLD_RELEASE = 'profile_New/key1-release.txt'
OLD_PRESS = 'profile_New/key1.txt'
CHECKS = {
    (Path, 'is_dir'),
    (load_notice, 'is_written_over'),
    (load_notice, 'protected_writes'),
    (LoadReport, 'released_by'),
    (stale_key_files, 'find_stale'),
    (stale_key_files, 'release'),
}


def _save_over_old_key_files(tmp_path: Path, gui: RecordingGui) -> SaveRun:
    """A Save of profile New to a card that holds key files of an old New, which the load skipped."""
    run = _local_save(tmp_path, gui)
    (tmp_path / 'card' / 'profile_New').mkdir()
    for path in (OLD_RELEASE, OLD_PRESS):
        (tmp_path / 'card' / path).write_bytes(b'STRING old\n')
    skipped = tuple(SkippedPath(path, SkipReason.KEY_NOT_LOADED) for path in (OLD_PRESS, OLD_RELEASE))
    run.state.skipped_on_load.loaded(LoadReport(skipped=skipped))
    return run


def test_saves_target_checks_run_on_the_worker(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The target's folder, the old key files, and which skipped files a sync writes, wrote or released."""
    on_worker: dict[str, set[bool]] = {}

    def watch(owner: object, name: str) -> None:
        real = getattr(owner, name)

        def call(*args: object, **kwargs: object) -> object:
            if name != 'is_dir' or args == (tmp_path / 'card',):
                on_worker.setdefault(name, set()).add(_is_worker())
            return real(*args, **kwargs)

        monkeypatch.setattr(owner, name, call)

    run = _save_over_old_key_files(tmp_path, YesGui())

    def stop(*args: object) -> None:
        del args
        raise SyncDeleteError('locked')

    # Not the second Save's second: the two would share a backup folder.
    stopped = run.with_deps(apply_sync=stop, now=lambda: datetime(2026, 1, 2, tzinfo=UTC))
    for owner, name in CHECKS:
        watch(owner, name)
    stopped.save_click()
    run.save_click()
    assert on_worker == {name: {True} for _, name in CHECKS}
    assert not (tmp_path / 'card' / OLD_RELEASE).exists()
    assert run.state.skipped_on_load.report.skipped == ()


@pytest.mark.parametrize('name', ['find_stale', 'release'])
def test_a_failed_check_stops_save_before_the_sync(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    def fail(*args: object) -> None:
        del args
        raise PermissionError('denied')

    gui = YesGui()
    run = _save_over_old_key_files(tmp_path, gui)
    before = run.state.skipped_on_load.report
    monkeypatch.setattr(stale_key_files, name, fail)
    run.save_click()
    assert gui.calls[-1].splitlines()[0] == 'info:denied'
    assert 'status:Done!' not in gui.calls
    assert run.state.skipped_on_load.report == before
    assert (tmp_path / 'card' / OLD_PRESS).read_bytes() == b'STRING old\n'
    assert set(gui.on_main) == {True}


@dataclass(frozen=True)
class ImportGui(SaveGui):
    """Picks ``profile.zip``."""

    def askopenfilename(self, title: str) -> str:
        del title
        return 'profile.zip'


def test_import_unzips_on_the_worker_and_adds_the_profile(tmp_path: Path) -> None:
    profile = duck_objs.dp_profile()
    profile.name = 'New'
    on_worker: list[bool] = []

    def import_zip(zip_path: str, temp_dir: str) -> duck_objs.dp_profile:
        assert (zip_path, temp_dir) == ('profile.zip', str(tmp_path / 'temp_dir'))
        on_worker.append(_is_worker())
        return profile

    gui = ImportGui()
    run = make_save_run(tmp_path, gui, make_session(), import_zip=import_zip)
    save_flow.import_profile(run.state, offload_save(run.ports, JobRunner()))
    assert (on_worker, run.state.profiles, gui.calls[-1]) == ([True], [profile], 'display')


def test_import_shows_the_workers_error_and_adds_nothing(tmp_path: Path) -> None:
    def import_zip(*args: object) -> None:
        del args
        raise ProfileImportError('bad zip')

    gui = ImportGui()
    run = make_save_run(tmp_path, gui, make_session(), import_zip=import_zip)
    save_flow.import_profile(run.state, offload_save(run.ports, JobRunner()))
    assert (gui.calls[-1], run.state.profiles, gui.on_main) == ('error:bad zip', [], [True])


def test_export_clears_the_temp_folder_on_the_worker(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / 'temp_dir' / 'profile_Old').mkdir(parents=True)
    real, on_worker = shutil.rmtree, []

    def rmtree(path: str, *, ignore_errors: bool) -> None:
        on_worker.append(_is_worker())
        real(path, ignore_errors=ignore_errors)

    monkeypatch.setattr(shutil, 'rmtree', rmtree)
    run = _local_save(tmp_path, SaveGui())
    assert save_flow.save_profile_to_temp_dir(run.state, run.ports, run.state.device) is True
    assert on_worker == [True]
    assert [path.name for path in (tmp_path / 'temp_dir').glob('profile_*/')] == ['profile_New']
