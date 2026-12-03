"""Step 7.7: the seams ``save_flow`` added, its narrowed Save boundary and its Tk-free import.

The Save order, the guardrails and the goldens are pinned by
``test_save_click_*.py`` and ``test_profile_scenarios.py``; these tests cover
what the move introduced: the save hooks factory, the import function over
ports, the default steps and the ``except (DuckypadError, OSError)``
boundary that replaced ``except Exception``.
"""

import contextlib
import subprocess
import sys
import time
import zipfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import pytest
from app_state_support import make_session
from save_fakes import GuiStub, RecordingGui, SaveRun, make_save_run

from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.domain.domain_errors import (
    DeviceBackupError,
    DeviceError,
    EjectTimeoutError,
    EjectUnconfirmedError,
    HidRequestError,
    NotConnectedError,
    SaveError,
)
from dpconfig.domain.dp_constants import MAX_PROFILE_COUNT_PRO
from dpconfig.domain.duck_objs import dp_profile
from dpconfig.domain.sync_plan import SyncPlan
from dpconfig.service_layer import save_errors, save_flow
from dpconfig.service_layer.connect_state import NOT_CONNECTED_TEXT
from dpconfig.service_layer.save_flow import SaveSteps
from dpconfig.service_layer.session import Session
from dpconfig.service_layer.ui_ports import SavePorts


REPO = Path(__file__).resolve().parents[2]
NOT_CONNECTED = save_errors.save_failed_text(NotConnectedError(NOT_CONNECTED_TEXT))


@dataclass(frozen=True)
class HookGui(RecordingGui):
    """Records the status line's ``set`` and ``update`` in one list."""

    events: list[str] = field(default_factory=list)

    def set(self, text: str, /) -> None:
        self.events.append(f'set:{text}')

    def update(self) -> None:
        self.events.append('update')


def test_save_hooks_show_the_status_then_update() -> None:
    gui = HookGui()
    hooks = save_flow.make_save_hooks(gui)
    hooks.status('Writing x...')
    assert gui.events == ['set:Writing x...', 'update']


def test_b99_the_tree_write_does_not_pause(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """B99 (fixed): Save slept 50 ms after each profile folder it wrote to app data."""
    pauses: list[float] = []
    monkeypatch.setattr(time, 'sleep', pauses.append)
    state = make_session(profiles=[_named('A'), _named('B')])
    run = make_save_run(tmp_path, GuiStub(), state)
    out = tmp_path / 'out'
    assert save_flow.save_everything(state, run.ports, str(out), DuckyPadDevice()) is True
    assert sorted(path.name for path in out.glob('profile_*/')) == ['profile_A', 'profile_B']
    assert pauses == []


def test_default_steps_are_save_flows_own_functions() -> None:
    assert (
        SaveSteps(save_everything=save_flow.save_everything, backup_dir_name=save_flow.make_backup_dir_name)
        == save_flow.DEFAULT_STEPS
    )


def test_save_everything_reports_a_failed_write(tmp_path: Path) -> None:
    def failing_write(*args: object) -> None:
        del args
        raise SaveError('disk full')

    gui = GuiStub()
    run = make_save_run(tmp_path, gui, make_session(), write_tree=failing_write)
    assert save_flow.save_everything(run.state, run.ports, str(tmp_path / 'out'), DuckyPadDevice()) is False
    assert gui.errors == ['disk full']
    assert gui.events == ['Compiling...', '<update>', 'Saving...', '<update>', 'Save FAILED!']


def _zip(path: Path, members: dict[str, str]) -> Path:
    with zipfile.ZipFile(path, 'w') as zf:
        for name, text in members.items():
            zf.writestr(name, text)
    return path


def _import(tmp_path: Path, open_path: str) -> tuple[GuiStub, Session]:
    gui = GuiStub(open_path=open_path)
    state = make_session()
    run = make_save_run(tmp_path, gui, state)
    save_flow.import_profile(run.state, run.ports)
    return gui, state


def test_import_cancel_asks_once_and_changes_nothing(tmp_path: Path) -> None:
    gui, state = _import(tmp_path, '')
    assert (gui.infos, gui.errors, gui.calls, state.profiles) == (['Select a duckyPad_Profile.zip file'], [], [], [])
    assert gui.titles == [('info', 'Import'), ('askopenfilename', 'Select a file')]


def test_import_error_shows_it_and_keeps_the_model(tmp_path: Path) -> None:
    broken = tmp_path / 'broken.zip'
    broken.write_bytes(b'not a zip file')
    gui, state = _import(tmp_path, str(broken))
    assert len(gui.errors) == 1
    assert state.profiles == []


def test_import_appends_the_profile_and_redraws(tmp_path: Path) -> None:
    @dataclass(frozen=True)
    class DisplayGui(GuiStub):
        def update_profile_display(self) -> None:
            self.calls.append('display')

    archive = _zip(tmp_path / 'x.zip', {'profile_X/config.txt': 'z1 One\n', 'profile_X/key1.txt': 'STRING 1\n'})
    gui = DisplayGui(open_path=str(archive))
    state = make_session()
    save_flow.import_profile(state, make_save_run(tmp_path, gui, state).ports)
    assert [profile.name for profile in state.profiles] == ['X']
    assert gui.calls == ['display']
    assert gui.errors == []


def _named(name: str) -> dp_profile:
    profile = dp_profile()
    profile.name = name
    return profile


def _x_archive(tmp_path: Path) -> Path:
    return _zip(tmp_path / 'x.zip', {'profile_X/config.txt': 'z1 One\n', 'profile_X/key1.txt': 'STRING 1\n'})


@pytest.mark.parametrize('existing', ['X', 'x', 'X.', 'x '])
def test_b12_import_refuses_a_clashing_name(tmp_path: Path, existing: str) -> None:
    gui = GuiStub(open_path=str(_x_archive(tmp_path)))
    state = make_session(profiles=[_named(existing)])
    save_flow.import_profile(state, make_save_run(tmp_path, gui, state).ports)
    assert [profile.name for profile in state.profiles] == [existing]
    assert gui.errors == [save_flow.IMPORT_CLASH_TEXT.format(name='X')]


def test_b12_import_refuses_a_full_list_before_the_file_dialog(tmp_path: Path) -> None:
    gui = GuiStub(open_path='never read')
    state = make_session(profiles=[_named(f'P{index}') for index in range(MAX_PROFILE_COUNT_PRO)])
    save_flow.import_profile(state, make_save_run(tmp_path, gui, state).ports)
    assert len(state.profiles) == MAX_PROFILE_COUNT_PRO
    assert (gui.errors, gui.infos, gui.titles) == (
        [save_flow.import_full_text(MAX_PROFILE_COUNT_PRO)],
        [],
        [('error', 'Error')],
    )


def test_b12_import_below_the_limit_appends(tmp_path: Path) -> None:
    gui = GuiStub(open_path=str(_x_archive(tmp_path)))
    state = make_session(profiles=[_named(f'P{index}') for index in range(MAX_PROFILE_COUNT_PRO - 1)])
    save_flow.import_profile(state, make_save_run(tmp_path, gui, state).ports)
    assert len(state.profiles) == MAX_PROFILE_COUNT_PRO
    assert gui.errors == []


def _saved(state: Session, ports: SavePorts, path: str, device: object) -> bool:
    del state, ports, device
    Path(path).mkdir(parents=True)
    return True


def _run(tmp_path: Path, gui: RecordingGui, error: Exception) -> SaveRun:
    def failing_sync(*args: object) -> None:
        del args
        raise error

    return _empty_plan_run(tmp_path, gui, make_session(), apply_sync=failing_sync)


def _empty_plan_run(tmp_path: Path, gui: RecordingGui, state: Session, **deps: object) -> SaveRun:
    """Save of ``state`` to ``tmp_path/device`` with a plan of no ops and the backup named ``b1``."""
    device_root = tmp_path / 'device'
    device_root.mkdir()
    state.root_path = str(device_root)
    return make_save_run(
        tmp_path,
        gui,
        state,
        steps=SaveSteps(save_everything=_saved, backup_dir_name=lambda state, ports: 'b1'),
        plan_sync=lambda orig, model, protected: SyncPlan(device_root=orig, model_root=model, ops=()),
        **deps,
    )


def test_unexpected_sync_error_shows_its_text_and_logs_the_traceback(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Step 7.7: ``print`` plus ``traceback`` became ``console.exception``; the dialog is unchanged."""
    gui = RecordingGui()
    _run(tmp_path, gui, OSError('drive gone')).save_click()
    assert gui.calls[-1] == f'info:{save_errors.save_failed_text(OSError("drive gone"))}'
    assert gui.titles[-1] == ('info', 'save_click')
    out = capsys.readouterr().out
    assert out.startswith('save_click: drive gone\nTraceback (most recent call last):\n')
    assert out.endswith('OSError: drive gone\n')


def test_a_bad_hid_path_in_the_sync_shows_its_text(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """B74 (fixed): a HID path the device cannot take is a domain error now; the dialog is the same."""
    gui = RecordingGui()
    _run(tmp_path, gui, HidRequestError('bytes must be in range(0, 256)')).save_click()
    assert gui.calls[-1].startswith('info:bytes must be in range(0, 256)\n\nYour edits are still in this window')
    assert gui.titles[-1] == ('info', 'save_click')
    assert capsys.readouterr().out.startswith('save_click: bytes must be in range(0, 256)\nTraceback')


def test_b74_a_value_error_is_a_bug_and_propagates(tmp_path: Path) -> None:
    gui = RecordingGui()
    with pytest.raises(ValueError, match='bug'):
        _run(tmp_path, gui, ValueError('bug')).save_click()
    assert not [call for call in gui.calls if call.startswith('info:')]


def test_b18_type_error_is_a_bug_and_propagates(tmp_path: Path) -> None:
    """B18 (fixed): a vanished folder no longer raises ``TypeError``, so Save's boundary no longer catches it."""
    gui = RecordingGui()
    with pytest.raises(TypeError, match='not subscriptable'):
        _run(tmp_path, gui, TypeError("'NoneType' object is not subscriptable")).save_click()
    assert not [call for call in gui.calls if call.startswith('info:')]


def _connected(connection: str) -> Session:
    device = DuckyPadDevice()
    device.connection_type = getattr(device, connection)
    device.info_dict = {'model': 'stand-in'}
    return make_session(device=device)


def _edited(state: Session) -> Session:
    """``state`` with one change since its last load (B40)."""
    state.mark_saved()
    state.profiles.append(_named('New'))
    assert state.has_unsaved_changes() is True
    return state


def test_b40_a_save_leaves_nothing_unsaved(tmp_path: Path) -> None:
    state = _edited(make_session())
    _empty_plan_run(tmp_path, RecordingGui(), state).save_click()
    assert state.has_unsaved_changes() is False


def _failing(error: Exception) -> Callable[..., None]:
    def fail(*args: object) -> None:
        del args
        raise error

    return fail


@pytest.mark.parametrize('step', ['plan_sync', 'apply_sync', 'sw_reset', 'back_up_tree'])
def test_b40_a_failed_save_stays_unsaved(tmp_path: Path, step: str) -> None:
    error = DeviceBackupError('no') if step == 'back_up_tree' else DeviceError('no answer')
    state = _edited(_connected('hidmsg'))
    _empty_plan_run(tmp_path, RecordingGui(), state).with_deps(**{step: _failing(error)}).save_click()
    assert state.has_unsaved_changes() is True


@pytest.mark.parametrize('step', ['apply_sync', 'sw_reset'])
@pytest.mark.parametrize('error', [DeviceError('no answer'), OSError('full'), KeyError('bug')])
def test_b144_a_save_that_failed_after_it_wrote_stays_unsaved_without_the_edit(
    tmp_path: Path, step: str, error: Exception
) -> None:
    """The target may hold the edit or a part of it, so the model of the last load is not saved either."""
    state = _edited(_connected('hidmsg'))
    run = _empty_plan_run(tmp_path, RecordingGui(), state)
    with contextlib.suppress(KeyError):
        run.with_deps(**{step: _failing(error)}).save_click()
    state.profiles.pop()
    assert state.has_unsaved_changes() is True
    again = run.with_deps(backup_path=str(tmp_path / 'again'))
    again.with_deps(plan_sync=_failing(DeviceError('no answer'))).save_click()
    assert state.has_unsaved_changes() is True
    run.with_deps(backup_path=str(tmp_path / 'last')).save_click()
    assert state.has_unsaved_changes() is False


def test_b144_a_save_that_failed_before_the_sync_keeps_the_last_saved_model(tmp_path: Path) -> None:
    state = _edited(_connected('hidmsg'))
    run = _empty_plan_run(tmp_path, RecordingGui(), state)
    run.with_deps(back_up_tree=_failing(DeviceBackupError('no'))).save_click()
    state.profiles.pop()
    assert state.has_unsaved_changes() is False


def test_b144_the_model_counts_as_unsaved_while_the_sync_runs(tmp_path: Path) -> None:
    seen: list[bool] = []
    state = make_session()
    state.mark_saved()
    _empty_plan_run(
        tmp_path, RecordingGui(), state, apply_sync=lambda *args: seen.append(state.has_unsaved_changes())
    ).save_click()
    assert (seen, state.has_unsaved_changes()) == ([True], False)


def test_b40_a_refused_save_and_the_export_save_stay_unsaved(tmp_path: Path) -> None:
    state = _edited(make_session())
    run = make_save_run(tmp_path, GuiStub(), state)
    assert save_flow.save_profile_to_temp_dir(state, run.ports, state.device) is True
    assert state.has_unsaved_changes() is True
    state.root_path = str(tmp_path / 'gone')
    run.save_click()
    assert state.has_unsaved_changes() is True


def test_pro_save_syncs_with_progress_then_ejects_the_drive_and_reboots(tmp_path: Path) -> None:
    """The B4 tail: ``apply_sync`` gets the progress callback; eject gets the drive; reset gets the device info."""
    seen: list[tuple[str, object]] = []

    def progress(text: str) -> None:
        del text

    state = _connected('usbmsc')
    _empty_plan_run(
        tmp_path,
        RecordingGui(),
        state,
        progress=progress,
        apply_sync=lambda plan, device, callback: seen.append(('sync', (device, callback))),
        eject=lambda path: seen.append(('eject', path)),
        sw_reset=lambda info: seen.append(('reset', info)),
    ).save_click()
    assert seen == [('sync', (state.device, progress)), ('eject', state.root_path), ('reset', state.device.info_dict)]


def test_an_eject_timeout_warns_and_neither_reboots_nor_shows_done(tmp_path: Path) -> None:
    """Step 8.4: the drive may still flush, so no reboot; the sync itself is done."""
    gui = RecordingGui()

    def eject(path: str) -> None:
        raise EjectTimeoutError(path)

    state = _edited(_connected('usbmsc'))
    _empty_plan_run(tmp_path, gui, state, eject=eject).save_click()
    assert gui.calls[-4:] == ['sync', 'status:Ejecting...', 'status:Saved, but not ejected', 'warning']
    assert gui.titles[-1] == ('warning', save_flow.EJECT_TIMEOUT_TITLE)
    assert state.has_unsaved_changes() is False


def test_an_unconfirmed_eject_also_keeps_the_edits_unsaved(tmp_path: Path) -> None:
    """B76: files may be missing on the card, so a later Connect must ask before it drops the edits."""
    gui = RecordingGui()

    def eject(path: str) -> None:
        raise EjectUnconfirmedError(path)

    state = _edited(_connected('usbmsc'))
    _empty_plan_run(tmp_path, gui, state, eject=eject).save_click()
    assert gui.calls[-4:] == ['sync', 'status:Ejecting...', 'status:Saved, but not ejected', 'warning']
    assert state.has_unsaved_changes() is True


def test_2020_save_reboots_then_refreshes_the_hid_mirror(tmp_path: Path) -> None:
    seen: list[tuple[str, object]] = []
    state = _connected('hidmsg')
    run = _empty_plan_run(
        tmp_path,
        RecordingGui(),
        state,
        sw_reset=lambda info: seen.append(('reset', info)),
        refresh_hid_mirror=lambda dump, backup, protected: seen.append(('mirror', (dump, backup, protected))),
    )
    run.save_click()
    mirror = (run.ports.deps.hid_dump_path, str(tmp_path / 'backups' / 'b1'), frozenset())
    assert seen == [('reset', state.device.info_dict), ('mirror', mirror)]


@pytest.mark.parametrize('connection', ['usbmsc', 'hidmsg'])
def test_b73_a_reboot_without_device_info_is_a_device_error(tmp_path: Path, connection: str) -> None:
    """B73 (fixed): ``sw_reset`` got None and failed with a ``TypeError`` no dialog showed."""
    gui = RecordingGui()
    state = _connected(connection)
    state.device.info_dict = None
    _empty_plan_run(tmp_path, gui, state).save_click()
    assert gui.calls[-2:] == ['status:Save failed', f'error:{NOT_CONNECTED}']
    assert 'reset' not in gui.calls


def test_b72_a_remount_without_device_info_is_a_device_error(tmp_path: Path) -> None:
    gui = RecordingGui()
    state = _connected('usbmsc')
    state.device.info_dict = None
    run = _empty_plan_run(tmp_path, gui, state)
    state.root_path = str(tmp_path / 'gone')
    run.save_click()
    assert gui.calls == ['status:Save failed', f'error:{NOT_CONNECTED}']


def test_a_bug_in_the_sync_propagates(tmp_path: Path) -> None:
    """Step 7.7 decision: the gate rejects ``except Exception``, so only domain and OS errors end in the dialog."""
    gui = RecordingGui()
    with pytest.raises(AttributeError, match='bug'):
        _run(tmp_path, gui, AttributeError('bug')).save_click()
    assert not [call for call in gui.calls if call.startswith('info:')]


def test_save_modules_do_not_load_tk() -> None:
    r = subprocess.run(
        [
            sys.executable,
            '-c',
            "import sys; from dpconfig.service_layer import fw_gate, save_flow, ui_ports; sys.exit('tkinter' in sys.modules)",
        ],
        cwd=REPO / 'src',
        check=False,
    )
    assert r.returncode == 0
