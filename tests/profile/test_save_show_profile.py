"""F13: after the reboot, Save switches the duckyPad to the profile its caller names; a failure never fails the Save."""

from pathlib import Path

import pytest
from app_state_support import make_session
from save_fakes import RecordingGui, SaveRun, make_save_run

from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.domain.domain_errors import DeviceReplyError, DeviceTimeoutError, HidRequestError
from dpconfig.domain.sync_plan import SyncPlan
from dpconfig.service_layer import save_flow
from dpconfig.service_layer.save_flow import SaveSteps
from dpconfig.service_layer.session import Session
from dpconfig.service_layer.ui_ports import SavePorts


INFO = {'serial': '1A2B3C4D', 'hid_path': b'pro'}
OPENING = 'status:Opening Work on the duckyPad...'


def _saved(state: Session, ports: SavePorts, path: str, device: object) -> bool:
    del state, ports, device
    Path(path).mkdir(parents=True)
    return True


def _connected(connection: str) -> Session:
    device = DuckyPadDevice()
    device.connection_type = getattr(device, connection)
    device.info_dict = INFO
    return make_session(device=device)


def _run(tmp_path: Path, gui: RecordingGui, state: Session, **deps: object) -> SaveRun:
    device_root = tmp_path / 'device'
    device_root.mkdir()
    state.root_path = str(device_root)
    return make_save_run(
        tmp_path,
        gui,
        state,
        steps=SaveSteps(save_everything=_saved, backup_dir_name=lambda state, ports: 'backup'),
        plan_sync=lambda orig, model, protected: SyncPlan(device_root=orig, model_root=model, ops=()),
        **deps,
    )


def _shower(gui: RecordingGui, seen: list[tuple[dict, str]], error: Exception | None = None) -> object:
    def show(info: dict, name: str) -> None:
        seen.append((info, name))
        gui.calls.append('show_profile')
        if error is not None:
            raise error

    return show


@pytest.mark.parametrize('connection', ['usbmsc', 'hidmsg'])
def test_the_rebooted_pad_shows_the_selected_profile_before_done(tmp_path: Path, connection: str) -> None:
    gui, seen = RecordingGui(), []
    state = _connected(connection)
    run = _run(tmp_path, gui, state, show_profile=_shower(gui, seen))
    save_flow_click(run, 'Work')
    assert seen == [(INFO, 'Work')]
    reset = gui.calls.index('reset')
    assert gui.calls[reset:].count('show_profile') == 1
    assert gui.calls[-3:] == [OPENING, 'show_profile', 'status:Done!']
    assert state.has_unsaved_changes() is False


@pytest.mark.parametrize('connection', ['usbmsc', 'hidmsg'])
def test_a_save_without_a_profile_name_sends_nothing(tmp_path: Path, connection: str) -> None:
    # The Tk app calls save_click without profile_name, so its Save never switches (owner decision 2026-12-05).
    gui, seen = RecordingGui(), []
    run = _run(tmp_path, gui, _connected(connection), show_profile=_shower(gui, seen))
    run.save_click()
    assert seen == []
    assert gui.calls[-1] == 'status:Done!'


def test_a_local_folder_sends_nothing(tmp_path: Path) -> None:
    gui, seen = RecordingGui(), []
    run = _run(tmp_path, gui, make_session(), show_profile=_shower(gui, seen))
    save_flow_click(run, 'Work')
    assert seen == []
    assert gui.calls[-1] == 'status:Done!'


@pytest.mark.parametrize(
    'error', [DeviceTimeoutError('gone'), DeviceReplyError('status 5'), HidRequestError('long'), OSError('hid')]
)
def test_a_failed_switch_keeps_the_done_result(
    tmp_path: Path, error: Exception, caplog: pytest.LogCaptureFixture
) -> None:
    gui, seen = RecordingGui(), []
    state = _connected('usbmsc')
    run = _run(tmp_path, gui, state, show_profile=_shower(gui, seen, error))
    with caplog.at_level('WARNING'):
        save_flow_click(run, 'Work')
    assert gui.calls[-1] == 'status:Done!'
    assert not [call for call in gui.calls if call.startswith(('error:', 'info:', 'warning'))]
    assert state.has_unsaved_changes() is False
    assert 'show_profile' in caplog.text


def save_flow_click(run: SaveRun, name: str | None) -> None:
    save_flow.save_click(run.state, run.ports, run.steps, profile_name=name)
