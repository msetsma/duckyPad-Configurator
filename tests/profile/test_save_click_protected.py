"""B4 in the GUI's Save: protected paths reach the sync, the notice shows once per load.

The real ``save_flow.save_click`` and ``show_skipped_notice_once`` run over the
port fakes in ``save_fakes`` (step 7.7); the backup write, the sync and the
device calls are stubbed and recorded. Nothing talks to a device.
"""

import itertools
from dataclasses import dataclass, field
from pathlib import Path

import pytest
from app_state_support import make_session
from profile_support import TREES
from save_fakes import RecordingGui, SaveRun, make_save_run

from dpconfig.adapters import profile_store
from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.domain.sync_plan import SyncPlan
from dpconfig.service_layer import load_notice, save_errors
from dpconfig.service_layer.save_flow import SaveSteps
from dpconfig.service_layer.session import Session
from dpconfig.service_layer.ui_ports import SavePorts


@dataclass(frozen=True)
class SaveGui(RecordingGui):
    """Dialogs, status line, sync and device calls ``save_click`` makes, recorded in order."""

    warnings: list[tuple[str | None, str | None]] = field(default_factory=list)
    synced: list[frozenset[str]] = field(default_factory=list)
    mirrored: list[frozenset[str]] = field(default_factory=list)

    def showwarning(self, title: str | None = None, message: str | None = None, *, buttons: object = None) -> None:
        self.calls.append('warning')
        self.warnings.append((title, message))

    def plan_sync(self, orig: str, model: str, protected: frozenset[str]) -> SyncPlan:
        assert isinstance(protected, frozenset)
        self.synced.append(protected)
        return SyncPlan(device_root=orig, model_root=model, ops=())

    def apply_sync(self, plan: SyncPlan, device: object, progress: object) -> None:
        del plan, device, progress
        self.calls.append('sync')

    def refresh_hid_mirror(self, mirror: str, backup: str, protected: frozenset[str]) -> None:
        del mirror, backup
        self.calls.append('mirror')
        self.mirrored.append(protected)


def _device(connection: str) -> DuckyPadDevice:
    device = DuckyPadDevice()
    device.connection_type = getattr(device, connection)
    device.info_dict = {'hid_path': b'x'}
    return device


def _saved(state: Session, ports: SavePorts, path: str, device: object) -> bool:
    del state, ports, device
    Path(path).mkdir(parents=True)
    return True


def _prepare(tmp_path: Path, gui: SaveGui, connection: str, tree: str) -> SaveRun:
    names = (f'b{n}' for n in itertools.count(1))
    skipped = load_notice.SkippedOnLoad()
    skipped.loaded(profile_store.load_tree(str(TREES / tree), is_dir_for_dp24=True).report)
    return make_save_run(
        tmp_path,
        gui,
        make_session(device=_device(connection), root_path=str(tmp_path), skipped_on_load=skipped),
        steps=SaveSteps(save_everything=_saved, backup_dir_name=lambda state, ports: next(names)),
        plan_sync=gui.plan_sync,
        apply_sync=gui.apply_sync,
        refresh_hid_mirror=gui.refresh_hid_mirror,
    )


def skipped_global(run: SaveRun) -> load_notice.SkippedOnLoad:
    """``state.skipped_on_load`` (changed in place by Save)."""
    return run.state.skipped_on_load


@pytest.mark.parametrize('connection', ['usbmsc', 'hidmsg', 'local_dir'])
def test_save_passes_protected_paths_and_warns_once(tmp_path: Path, connection: str) -> None:
    gui = SaveGui()
    glue = _prepare(tmp_path, gui, connection, 'orphan_keys')
    expected = skipped_global(glue).report.protected_paths
    glue.save_click()
    glue.save_click()
    assert gui.synced == [expected, expected]
    assert len(gui.warnings) == 1
    title, text = gui.warnings[0]
    assert title == load_notice.NOTICE_TITLE
    assert text == load_notice.skipped_notice_text(skipped_global(glue).report)
    assert gui.calls.index('warning') < gui.calls.index('sync')
    assert gui.mirrored == ([expected, expected] if connection == 'hidmsg' else [])


def test_clean_load_shows_no_notice(tmp_path: Path) -> None:
    gui = SaveGui()
    glue = _prepare(tmp_path, gui, 'usbmsc', 'pro_typical')
    glue.save_click()
    assert gui.warnings == []
    assert gui.synced == [frozenset()]


def test_failed_backup_shows_no_notice_and_keeps_it_owed(tmp_path: Path) -> None:
    gui = SaveGui()
    glue = _prepare(tmp_path, gui, 'usbmsc', 'orphan_keys')
    glue = glue.with_steps(save_everything=lambda state, ports, path, device: False)
    glue.save_click()
    assert gui.warnings == []
    assert gui.synced == []
    assert skipped_global(glue).take_notice() != ''


def _write_key3(state: Session, ports: SavePorts, path: str, device: object) -> bool:
    del state, ports, device
    target = Path(path) / 'profile_Orphans' / 'key3.txt'
    target.parent.mkdir(parents=True)
    target.write_bytes(b'STRING mine\n')
    return True


def test_save_releases_skipped_files_the_sync_wrote_over(tmp_path: Path) -> None:
    gui = SaveGui()
    glue = _prepare(tmp_path, gui, 'usbmsc', 'orphan_keys')
    before = skipped_global(glue).report.protected_paths
    assert 'profile_Orphans/key3.txt' in before
    glue = glue.with_steps(save_everything=_write_key3)
    glue.save_click()
    assert gui.synced == [before]
    assert skipped_global(glue).report.protected_paths == before - {'profile_Orphans/key3.txt'}


def test_failed_sync_releases_nothing(tmp_path: Path) -> None:
    gui = SaveGui()
    glue = _prepare(tmp_path, gui, 'usbmsc', 'orphan_keys')
    before = skipped_global(glue).report.protected_paths

    def failing_sync(*args: object) -> None:
        del args
        raise OSError('drive gone')

    glue = glue.with_steps(save_everything=_write_key3).with_deps(apply_sync=failing_sync)
    glue.save_click()
    assert skipped_global(glue).report.protected_paths == before
    assert gui.calls[-1] == f'error:{save_errors.save_failed_text(OSError("drive gone"))}'
