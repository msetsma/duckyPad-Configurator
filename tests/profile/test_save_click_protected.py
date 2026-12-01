"""B4 in the GUI's Save: protected paths reach the sync, the notice shows once per load.

The real ``save_click`` and ``show_skipped_notice_once`` are lifted out of
``src/duckypad_config.py`` (``gui_glue_extract``); the backup write, the sync
and the device calls are stubbed and recorded. Nothing talks to a device.
"""

import itertools
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest
from gui_glue_extract import load_save_click_module, make_app_state, set_globals, skipped_global
from profile_support import TREES

import file_sync
import load_notice
import profile_store
from hid_common import dp_type


@dataclass(frozen=True)
class SaveGui:
    """Dialogs, status line, sync and device calls ``save_click`` makes, recorded in order."""

    calls: list[str] = field(default_factory=list)
    warnings: list[tuple[str, str]] = field(default_factory=list)
    synced: list[frozenset[str]] = field(default_factory=list)
    mirrored: list[frozenset[str]] = field(default_factory=list)

    def showwarning(self, title: str, message: str) -> None:
        self.calls.append('warning')
        self.warnings.append((title, message))

    def showerror(self, title: str, message: str) -> None:
        del title
        self.calls.append(f'error:{message}')

    def showinfo(self, title: str, message: str) -> None:
        del title
        self.calls.append(f'info:{message}')

    def set(self, text: str) -> None:
        self.calls.append(f'status:{text}')

    def update(self) -> None:
        return

    def plan_sync(self, orig: str, model: str, protected: frozenset[str]) -> file_sync.SyncPlan:
        assert isinstance(protected, frozenset)
        self.synced.append(protected)
        # An empty plan deletes no profile, so no confirm dialog.
        return file_sync.SyncPlan(device_root=orig, model_root=model, ops=())

    def apply_sync(self, plan: file_sync.SyncPlan, device: object, progress: object) -> None:
        del plan, device, progress
        self.calls.append('sync')

    def refresh_hid_mirror(self, mirror: str, backup: str, protected: frozenset[str]) -> None:
        del mirror, backup
        self.calls.append('mirror')
        self.mirrored.append(protected)


def _device(connection: str) -> dp_type:
    device = dp_type()
    device.connection_type = getattr(device, connection)
    device.info_dict = {'hid_path': b'x'}
    return device


def _prepare(tmp_path: Path, gui: SaveGui, connection: str, tree: str) -> ModuleType:
    glue = load_save_click_module(tmp_path)
    # One name per Save: each Save also backs up the device to <name>_device_before_save.
    names = (f'b{n}' for n in itertools.count(1))
    skipped = load_notice.SkippedOnLoad()
    skipped.loaded(profile_store.load_tree(str(TREES / tree), is_dir_for_dp24=True).report)
    device_calls = SimpleNamespace(
        eject_drive=lambda path: gui.calls.append('eject'), duckypad_hid_sw_reset=lambda info: gui.calls.append('reset')
    )
    stubs: Mapping[str, object] = {
        'messagebox': gui,
        'root': gui,
        'dp_root_folder_display': gui,
        'file_sync': gui,
        'hid_op': device_calls,
        'APP_STATE': make_app_state(device=_device(connection), root_path=str(tmp_path), skipped_on_load=skipped),
        'backup_path': str(tmp_path / 'backups'),
        'hid_dump_path': str(tmp_path / 'hid_dump'),
        'make_backup_dir_name': lambda: next(names),
        'save_everything': lambda path, device: True,
        'show_device_progress': None,
        'put_duckypad_in_msc_mode_and_get_drive_path': lambda info: None,
    }
    set_globals(glue, **stubs)
    return glue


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
    # The notice comes before the first sync touches the device.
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
    set_globals(glue, save_everything=lambda path, device: False)
    glue.save_click()
    assert gui.warnings == []
    assert gui.synced == []
    assert skipped_global(glue).take_notice() != ''


def _write_key3(path: str, device: object) -> bool:
    del device
    target = Path(path) / 'profile_Orphans' / 'key3.txt'
    target.parent.mkdir(parents=True)
    target.write_bytes(b'STRING mine\n')
    return True


def test_save_releases_skipped_files_the_sync_wrote_over(tmp_path: Path) -> None:
    gui = SaveGui()
    glue = _prepare(tmp_path, gui, 'usbmsc', 'orphan_keys')
    before = skipped_global(glue).report.protected_paths
    assert 'profile_Orphans/key3.txt' in before
    set_globals(glue, save_everything=_write_key3)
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

    set_globals(
        glue, save_everything=_write_key3, file_sync=SimpleNamespace(plan_sync=gui.plan_sync, apply_sync=failing_sync)
    )
    glue.save_click()
    assert skipped_global(glue).report.protected_paths == before
    assert gui.calls[-1] == 'info:drive gone'
