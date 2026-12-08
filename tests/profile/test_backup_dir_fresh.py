"""B179: every Save writes a fresh backup folder, also two Saves within one second.

A backup folder that already exists would be written over, not replaced: the
files of a removed profile stayed in it, so the sync saw the profile as still
in the model, asked nothing and left the folder on the target.
"""

from datetime import UTC, datetime, timedelta
from pathlib import Path

from app_state_support import make_session
from save_fakes import GuiStub, SaveRun, make_save_run

from dpconfig.adapters import profile_store
from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.service_layer import save_flow


NOW = datetime(2026, 12, 7, 12, 0, 0, tzinfo=UTC)


def _name(now: datetime) -> str:
    return profile_store.make_backup_dir_name(DuckyPadDevice().device_type, now.astimezone())


def _run(tmp_path: Path) -> SaveRun:
    return make_save_run(tmp_path, GuiStub(), make_session(device=DuckyPadDevice()), now=lambda: NOW)


def test_free_name_is_the_time_now(tmp_path: Path) -> None:
    run = _run(tmp_path)
    assert save_flow.make_backup_dir_name(run.state, run.ports) == _name(NOW)


def test_taken_name_moves_to_the_next_free_second(tmp_path: Path) -> None:
    run = _run(tmp_path)
    for seconds in (0, 1):
        (tmp_path / 'backups' / _name(NOW + timedelta(seconds=seconds))).mkdir(parents=True)
    assert save_flow.make_backup_dir_name(run.state, run.ports) == _name(NOW + timedelta(seconds=2))
