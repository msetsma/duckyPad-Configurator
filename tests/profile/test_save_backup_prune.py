"""F10: Save prunes old backups only after it ends in "Done!", and a failed prune never fails the Save."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import pytest
from app_state_support import make_session
from save_fakes import RecordingGui, SaveRun, make_save_run

from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.domain.domain_errors import (
    DeviceBackupError,
    DeviceError,
    EjectTimeoutError,
    EjectUnconfirmedError,
    SyncDeleteError,
)
from dpconfig.domain.sync_plan import SyncPlan
from dpconfig.service_layer.save_flow import SaveSteps
from dpconfig.service_layer.session import Session
from dpconfig.service_layer.ui_ports import SavePorts


BACKUP_NAME = 'duckyPad_Pro_backup_2026-12-04T10-00-00'


@dataclass(frozen=True)
class PruneRecorder:
    """``prune_backups`` that records its arguments in ``calls`` (and in the gui's calls), then raises ``error``."""

    gui: RecordingGui
    error: BaseException | None = None
    calls: list[tuple[str, tuple[str, ...]]] = field(default_factory=list)

    def __call__(self, backup_path: str, in_use: Sequence[str]) -> tuple[str, ...]:
        self.calls.append((backup_path, tuple(in_use)))
        self.gui.calls.append('prune')
        if self.error is not None:
            raise self.error
        return ()


def _saved(state: Session, ports: SavePorts, path: str, device: object) -> bool:
    del state, ports, device
    Path(path).mkdir(parents=True)
    return True


def _connected(connection: str) -> Session:
    device = DuckyPadDevice()
    device.connection_type = getattr(device, connection)
    device.info_dict = {'model': 'stand-in'}
    return make_session(device=device)


def _run(tmp_path: Path, gui: RecordingGui, state: Session, prune: PruneRecorder, **deps: object) -> SaveRun:
    device_root = tmp_path / 'device'
    device_root.mkdir()
    state.root_path = str(device_root)
    return make_save_run(
        tmp_path,
        gui,
        state,
        steps=SaveSteps(save_everything=_saved, backup_dir_name=lambda state, ports: BACKUP_NAME),
        **{'plan_sync': lambda orig, model, protected: SyncPlan(device_root=orig, model_root=model, ops=()), **deps},
        prune_backups=prune,
    )


def _failing(error: Exception) -> Callable[..., None]:
    def fail(*args: object) -> None:
        del args
        raise error

    return fail


@pytest.mark.parametrize('connection', ['usbmsc', 'hidmsg', 'local'])
def test_a_finished_save_prunes_after_done(tmp_path: Path, connection: str) -> None:
    gui = RecordingGui()
    prune = PruneRecorder(gui)
    state = make_session() if connection == 'local' else _connected(connection)
    run = _run(tmp_path, gui, state, prune)
    run.save_click()
    backups = str(tmp_path / 'backups')
    assert prune.calls == [(backups, (str(Path(backups) / BACKUP_NAME), state.root_path))]
    assert gui.calls[-2:] == ['status:Done!', 'prune']
    assert state.has_unsaved_changes() is False


@pytest.mark.parametrize(
    'error', [OSError('locked'), PermissionError('denied'), SyncDeleteError('no'), DeviceError('odd')]
)
def test_a_failed_prune_keeps_the_done_result(
    tmp_path: Path, error: Exception, caplog: pytest.LogCaptureFixture
) -> None:
    gui = RecordingGui()
    state = _connected('usbmsc')
    with caplog.at_level('ERROR'):
        _run(tmp_path, gui, state, PruneRecorder(gui, error)).save_click()
    assert gui.calls[-2:] == ['status:Done!', 'prune']
    assert not [call for call in gui.calls if call.startswith(('error:', 'info:'))]
    assert state.has_unsaved_changes() is False
    assert 'prune_backups' in caplog.text


@pytest.mark.parametrize(
    'deps',
    [
        {'apply_sync': _failing(DeviceError('no answer'))},
        {'apply_sync': _failing(SyncDeleteError('no'))},
        {'apply_sync': _failing(OSError('full'))},
        {'back_up_tree': _failing(DeviceBackupError('no'))},
        {'plan_sync': _failing(DeviceError('no answer'))},
        {'eject': _failing(EjectTimeoutError('E:'))},
        {'eject': _failing(EjectUnconfirmedError('E:'))},
        {'sw_reset': _failing(DeviceError('no answer'))},
    ],
    ids=[
        'sync-device-error',
        'sync-delete-error',
        'sync-os-error',
        'device-backup-error',
        'plan-error',
        'eject-timeout',
        'eject-unconfirmed',
        'reset-error',
    ],
)
def test_a_failed_or_stopped_save_does_not_prune(tmp_path: Path, deps: dict[str, object]) -> None:
    gui = RecordingGui()
    prune = PruneRecorder(gui)
    _run(tmp_path, gui, _connected('usbmsc'), prune, **deps).save_click()
    assert prune.calls == []
    assert 'status:Done!' not in gui.calls


def test_a_cancelled_save_does_not_prune(tmp_path: Path) -> None:
    gui = RecordingGui()
    prune = PruneRecorder(gui)
    state = make_session()
    run = _run(tmp_path, gui, state, prune)
    state.root_path = str(tmp_path / 'gone')
    run.save_click()
    assert prune.calls == []
    assert 'status:Save cancelled' in gui.calls


def test_a_save_whose_backup_write_failed_does_not_prune(tmp_path: Path) -> None:
    gui = RecordingGui()
    prune = PruneRecorder(gui)
    run = _run(tmp_path, gui, make_session(), prune)
    run.with_steps(save_everything=lambda *args: False).save_click()
    assert prune.calls == []
