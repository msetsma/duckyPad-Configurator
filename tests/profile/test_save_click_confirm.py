"""Guardrail in the GUI's Save: ask before the sync deletes profile folders from the device.

The real ``save_click`` and ``confirm_profile_deletes`` are lifted out of
``src/duckypad_config.py`` (``gui_glue_extract``). The backup write writes a
small model tree, ``file_sync.plan_sync`` plans for real against a device tree
in ``tmp_path``, and ``apply_sync`` and every device call are stubbed and
recorded. Nothing talks to a device.
"""

import shutil
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest
from gui_glue_extract import load_save_click_module, make_app_state, set_globals

import device_backup
import file_sync
import load_notice
import profile_delete_confirm
from domain_errors import DeviceReplyError
from hid_common import dp_type
from profile_delete_confirm import ProfileChanges


KEY = b'STRING hi\n'
CONNECTIONS = ['usbmsc', 'hidmsg', 'local_dir']
BACKING_UP = f'status:{device_backup.BACKUP_STATUS}'
DEVICE_TREE = {'profile_A/key1.txt': KEY, 'profile_B/key1.txt': KEY}


@dataclass(frozen=True)
class ConfirmGui:
    """Dialogs, status line, sync and device calls, recorded in order; ``answer`` is the Yes/No reply."""

    answer: bool
    calls: list[str] = field(default_factory=list)
    questions: list[tuple[str, str]] = field(default_factory=list)

    WARNING = 'warning'
    NO = 'no'

    def askyesno(self, title: str, message: str, *, icon: str, default: str) -> bool:
        # A warning, and No as the default button: Enter must not delete profiles.
        assert (icon, default) == (self.WARNING, self.NO)
        self.calls.append('ask')
        self.questions.append((title, message))
        return self.answer

    def showwarning(self, title: str, message: str) -> None:
        del title, message
        self.calls.append('warning')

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

    def apply_sync(self, plan: file_sync.SyncPlan, device: object, progress: object) -> None:
        del device, progress
        # The device backup is complete before the first device write.
        backup = Path(device_backup.device_backup_path(plan.model_root))
        assert {p.relative_to(backup).as_posix() for p in backup.rglob('*') if p.is_file()} == set(DEVICE_TREE)
        self.calls.append('sync')

    def refresh_hid_mirror(self, mirror: str, backup: str, protected: frozenset[str]) -> None:
        del mirror, backup, protected
        self.calls.append('mirror')


def _write(root: Path, files: dict[str, bytes]) -> None:
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)


def _prepare(tmp_path: Path, gui: ConfirmGui, connection: str, model: dict[str, bytes]) -> ModuleType:
    device_root = tmp_path / 'device'
    _write(device_root, DEVICE_TREE)
    device = dp_type()
    device.connection_type = getattr(device, connection)
    device.info_dict = {'hid_path': b'x'}

    def save_everything(path: str, dp_obj: object) -> bool:
        del dp_obj
        _write(Path(path), model)
        return True

    glue = load_save_click_module(tmp_path)
    set_globals(
        glue,
        messagebox=gui,
        root=gui,
        dp_root_folder_display=gui,
        file_sync=SimpleNamespace(
            plan_sync=file_sync.plan_sync, apply_sync=gui.apply_sync, refresh_hid_mirror=gui.refresh_hid_mirror
        ),
        hid_op=SimpleNamespace(
            eject_drive=lambda path: gui.calls.append('eject'),
            duckypad_hid_sw_reset=lambda info: gui.calls.append('reset'),
        ),
        APP_STATE=make_app_state(
            device=device, root_path=str(device_root), skipped_on_load=load_notice.SkippedOnLoad()
        ),
        backup_path=str(tmp_path / 'backups'),
        hid_dump_path=str(tmp_path / 'hid_dump'),
        make_backup_dir_name=lambda: 'b1',
        save_everything=save_everything,
        show_device_progress=None,
        put_duckypad_in_msc_mode_and_get_drive_path=lambda info: None,
    )
    return glue


@pytest.mark.parametrize('connection', CONNECTIONS)
def test_no_cancels_before_any_device_write(tmp_path: Path, connection: str) -> None:
    gui = ConfirmGui(answer=False)
    glue = _prepare(tmp_path, gui, connection, {'profile_A/key1.txt': KEY})
    glue.save_click()
    assert gui.calls == ['ask', 'status:Save cancelled']
    title, text = gui.questions[0]
    assert title == profile_delete_confirm.CONFIRM_TITLE
    target = 'folder' if connection == 'local_dir' else 'duckyPad'
    assert text == profile_delete_confirm.confirm_delete_text(ProfileChanges(removed=('B',), added=()), target)
    # The backup of the new state stays; the device tree is untouched.
    assert (tmp_path / 'backups' / 'b1' / 'profile_A' / 'key1.txt').exists()
    assert (tmp_path / 'device' / 'profile_B' / 'key1.txt').exists()


@pytest.mark.parametrize('connection', CONNECTIONS)
def test_yes_syncs_as_before(tmp_path: Path, connection: str) -> None:
    gui = ConfirmGui(answer=True)
    glue = _prepare(tmp_path, gui, connection, {'profile_New/key1.txt': KEY})
    glue.save_click()
    tail = {'usbmsc': ['status:Ejecting...', 'eject', 'reset'], 'hidmsg': ['reset', 'mirror'], 'local_dir': []}
    assert gui.calls == ['ask', BACKING_UP, 'sync', *tail[connection], 'status:Done!']
    assert gui.questions[0][1].startswith('Save will delete these 2 profiles from the')


def test_no_profile_deleted_asks_nothing(tmp_path: Path) -> None:
    gui = ConfirmGui(answer=False)
    glue = _prepare(tmp_path, gui, 'usbmsc', {'profile_A/key1.txt': b'STRING new\n', 'profile_B/key1.txt': KEY})
    glue.save_click()
    assert 'ask' not in gui.calls
    assert gui.calls[:2] == [BACKING_UP, 'sync']


def _snapshot(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob('*') if p.is_file()}


@pytest.mark.parametrize('connection', CONNECTIONS)
def test_device_backup_holds_the_tree_before_the_save(tmp_path: Path, connection: str) -> None:
    gui = ConfirmGui(answer=True)
    glue = _prepare(tmp_path, gui, connection, {'profile_A/key1.txt': b'STRING new\n'})
    glue.save_click()
    assert 'sync' in gui.calls
    assert _snapshot(tmp_path / 'backups' / 'b1_device_before_save') == DEVICE_TREE


@pytest.mark.parametrize('connection', CONNECTIONS)
def test_second_save_with_the_same_backup_name_still_syncs(tmp_path: Path, connection: str) -> None:
    # Two Saves in the same second get the same backup name; the second must not fail on it.
    gui = ConfirmGui(answer=True)
    glue = _prepare(tmp_path, gui, connection, {'profile_A/key1.txt': b'STRING new\n', 'profile_B/key1.txt': KEY})
    glue.save_click()
    glue.save_click()
    assert gui.calls.count('sync') == 2
    assert not [c for c in gui.calls if c.startswith('error:')]
    assert _snapshot(tmp_path / 'backups' / 'b1_device_before_save') == DEVICE_TREE
    assert _snapshot(tmp_path / 'backups' / 'b1_2_device_before_save') == DEVICE_TREE


@pytest.mark.parametrize('connection', CONNECTIONS)
def test_failed_device_backup_aborts_before_any_device_write(
    tmp_path: Path, connection: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    gui = ConfirmGui(answer=True)
    glue = _prepare(tmp_path, gui, connection, {'profile_A/key1.txt': b'STRING new\n', 'profile_B/key1.txt': KEY})

    def failing_copy(src: str, dst: str, *, follow_symlinks: bool = True) -> str:
        del src, dst, follow_symlinks
        raise OSError(28, 'No space left on device')

    # The disk fills up during the copy.
    monkeypatch.setattr(shutil, 'copy2', failing_copy)
    glue.save_click()
    target = 'folder' if connection == 'local_dir' else 'duckyPad'
    errors = [c for c in gui.calls if c.startswith('error:')]
    assert len(errors) == 1
    assert errors[0].startswith(f'error:Could not back up the {target} before saving')
    assert gui.calls == [BACKING_UP, errors[0], 'status:Save cancelled']
    assert _snapshot(tmp_path / 'device') == DEVICE_TREE
    # The new backup of the edits stays.
    assert (tmp_path / 'backups' / 'b1' / 'profile_A' / 'key1.txt').read_bytes() == b'STRING new\n'


@pytest.mark.parametrize('connection', CONNECTIONS)
def test_device_error_stops_save_without_reboot_or_mirror(tmp_path: Path, connection: str) -> None:
    """B9 (step 5): a rejected op shows the error; no eject, reboot or HID mirror refresh follows."""
    gui = ConfirmGui(answer=True)
    glue = _prepare(tmp_path, gui, connection, {'profile_New/key1.txt': KEY})

    def failing_sync(plan: file_sync.SyncPlan, device: object, progress: object) -> None:
        del plan, device, progress
        gui.calls.append('sync')
        raise DeviceReplyError('duckyPad reported an error')

    set_globals(
        glue,
        file_sync=SimpleNamespace(
            plan_sync=file_sync.plan_sync, apply_sync=failing_sync, refresh_hid_mirror=gui.refresh_hid_mirror
        ),
    )
    glue.save_click()
    assert gui.calls == ['ask', BACKING_UP, 'sync', 'status:Save failed', 'error:duckyPad reported an error']
