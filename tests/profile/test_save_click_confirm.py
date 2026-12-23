"""Guardrail in the GUI's Save: ask before the sync deletes profile folders from the device.

The real ``save_flow.save_click`` and ``confirm_profile_deletes`` run over the
port fakes in ``save_fakes`` (step 7.7). The backup write writes a
small model tree, ``file_sync.plan_sync`` plans for real against a device tree
in ``tmp_path``, and ``apply_sync`` and every device call are stubbed and
recorded. Nothing talks to a device.
"""

import shutil
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import pytest
from app_state_support import make_session
from save_fakes import RecordingGui, SaveRun, make_save_run

from dpconfig.adapters import device_backup
from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.domain.domain_errors import DeviceReplyError, SyncDeleteError
from dpconfig.domain.file_op import FileAction
from dpconfig.domain.sync_plan import SyncPlan
from dpconfig.service_layer import file_sync, load_notice, profile_delete_confirm, save_errors, save_flow
from dpconfig.service_layer.profile_delete_confirm import ProfileChanges
from dpconfig.service_layer.save_flow import SaveSteps
from dpconfig.service_layer.session import Session
from dpconfig.service_layer.ui_ports import SavePorts


KEY = b'STRING hi\n'
CONNECTIONS = ['usbmsc', 'hidmsg', 'local_dir']
BACKING_UP = f'status:{save_flow.BACKUP_STATUS}'
DEVICE_TREE = {'profile_A/key1.txt': KEY, 'profile_B/key1.txt': KEY}


@dataclass(frozen=True)
class ConfirmGui(RecordingGui):
    """Dialogs, status line, sync and device calls, recorded in order; ``answer`` is the Yes/No reply."""

    answer: bool = False
    questions: list[tuple[str, str]] = field(default_factory=list)

    def askyesno_warning(self, title: str, message: str, *, buttons: object = None) -> bool:
        self.calls.append('ask')
        self.questions.append((title, message))
        return self.answer

    def apply_sync(self, plan: SyncPlan, device: object, progress: object) -> None:
        del device, progress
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


def _prepare(tmp_path: Path, gui: ConfirmGui, connection: str, model: dict[str, bytes]) -> SaveRun:
    device_root = tmp_path / 'device'
    _write(device_root, DEVICE_TREE)
    device = DuckyPadDevice()
    device.connection_type = getattr(device, connection)
    device.info_dict = {'hid_path': b'x'}

    def save_everything(state: Session, ports: SavePorts, path: str, dp_obj: object) -> bool:
        del state, ports, dp_obj
        _write(Path(path), model)
        return True

    return make_save_run(
        tmp_path,
        gui,
        make_session(device=device, root_path=str(device_root), skipped_on_load=load_notice.SkippedOnLoad()),
        steps=SaveSteps(save_everything=save_everything, backup_dir_name=lambda state, ports: 'b1'),
        apply_sync=gui.apply_sync,
        refresh_hid_mirror=gui.refresh_hid_mirror,
    )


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


@pytest.mark.parametrize('connection', CONNECTIONS)
def test_a_folder_in_the_place_of_a_key_file_stops_save_before_any_write(tmp_path: Path, connection: str) -> None:
    """dpc-vnk: the sync left such a key out and Save still said "Done!"."""
    gui = ConfirmGui(answer=True)
    glue = _prepare(tmp_path, gui, connection, {**DEVICE_TREE, 'profile_A/key2.txt': KEY})
    (tmp_path / 'device' / 'profile_A' / 'key2.txt').mkdir()
    glue.save_click()
    assert gui.calls[0] == 'status:Save failed'
    assert 'profile_A/key2.txt is a folder' in gui.calls[1]
    assert len(gui.calls) == 2


def test_no_profile_deleted_asks_nothing(tmp_path: Path) -> None:
    gui = ConfirmGui(answer=False)
    glue = _prepare(tmp_path, gui, 'usbmsc', {'profile_A/key1.txt': b'STRING new\n', 'profile_B/key1.txt': KEY})
    glue.save_click()
    assert 'ask' not in gui.calls
    assert gui.calls[:2] == [BACKING_UP, 'sync']


def _snapshot(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob('*') if p.is_file()}


def test_second_save_with_the_same_backup_name_still_syncs(tmp_path: Path) -> None:
    """Each Save copies the device tree to a free ``<name>_device_before_save`` folder before syncing.

    Two Saves in the same second get the same backup name; the second must not fail on it.
    The backup path does not depend on the connection type, so one connection covers it.
    """
    gui = ConfirmGui(answer=True)
    glue = _prepare(tmp_path, gui, 'usbmsc', {'profile_A/key1.txt': b'STRING new\n', 'profile_B/key1.txt': KEY})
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

    monkeypatch.setattr(shutil, 'copy2', failing_copy)
    glue.save_click()
    target = 'folder' if connection == 'local_dir' else 'duckyPad'
    errors = [c for c in gui.calls if c.startswith('error:')]
    assert len(errors) == 1
    assert errors[0].startswith(f'error:Could not back up the {target} before saving')
    assert gui.calls == [BACKING_UP, errors[0], 'status:Save cancelled']
    assert _snapshot(tmp_path / 'device') == DEVICE_TREE
    assert (tmp_path / 'backups' / 'b1' / 'profile_A' / 'key1.txt').read_bytes() == b'STRING new\n'


@pytest.mark.parametrize('connection', ['usbmsc', 'hidmsg'])
def test_device_error_stops_save_without_reboot_or_mirror(tmp_path: Path, connection: str) -> None:
    """B9 (step 5): a rejected op shows the error; no eject, reboot or HID mirror refresh follows."""
    gui = ConfirmGui(answer=True)
    glue = _prepare(tmp_path, gui, connection, {'profile_New/key1.txt': KEY})

    def failing_sync(plan: SyncPlan, device: object, progress: object) -> None:
        del plan, device, progress
        gui.calls.append('sync')
        raise DeviceReplyError('duckyPad reported an error')

    glue = glue.with_deps(apply_sync=failing_sync)
    glue.save_click()
    text = save_errors.save_failed_text(DeviceReplyError('duckyPad reported an error'))
    assert gui.calls == ['ask', BACKING_UP, 'sync', 'status:Save failed', f'error:{text}']
    assert gui.titles[-1] == ('error', 'Save failed')


@pytest.mark.parametrize('connection', ['usbmsc', 'local_dir'])
def test_failed_delete_stops_save_without_reboot(tmp_path: Path, connection: str) -> None:
    """B56 (fixed): a planned delete the OS refuses ends Save in 'Save failed', not 'Done!'."""
    gui = ConfirmGui(answer=True)
    glue = _prepare(tmp_path, gui, connection, {'profile_New/key1.txt': KEY})

    def failing_sync(plan: SyncPlan, device: object, progress: object) -> None:
        del plan, device, progress
        gui.calls.append('sync')
        raise SyncDeleteError('Could not delete x')

    glue = glue.with_deps(apply_sync=failing_sync)
    glue.save_click()
    text = save_errors.save_failed_text(SyncDeleteError('Could not delete x'))
    assert gui.calls == ['ask', BACKING_UP, 'sync', 'status:Save failed', f'error:{text}']
    assert gui.titles[-1] == ('error', 'Save failed')


def test_failed_backup_save_stops_before_the_device(tmp_path: Path) -> None:
    """A failed write of the new backup shows 'Backup save failed' and nothing is planned or synced."""
    gui = ConfirmGui(answer=True)
    glue = _prepare(tmp_path, gui, 'usbmsc', {'profile_A/key1.txt': KEY})

    def failing_save(state: Session, ports: SavePorts, path: str, dp_obj: object) -> bool:
        del state, ports, path, dp_obj
        return False

    def no_plan(*args: object) -> None:
        del args
        raise AssertionError('plan_sync must not run after a failed backup save')

    glue = glue.with_steps(save_everything=failing_save).with_deps(plan_sync=no_plan)
    glue.save_click()
    assert gui.calls == ['error:Backup save failed']
    assert _snapshot(tmp_path / 'device') == DEVICE_TREE


@pytest.mark.parametrize('connection', ['hidmsg', 'local_dir'])
def test_present_folder_is_used_as_is(tmp_path: Path, connection: str) -> None:
    """An existing HID mirror or local folder has no drive label: no MSC lookup, no reboot."""
    gui = ConfirmGui(answer=True)
    glue = _prepare(tmp_path, gui, connection, {'profile_A/key1.txt': b'STRING new\n', 'profile_B/key1.txt': KEY})
    if connection == 'local_dir':
        glue.state.device.info_dict = None
    lookups: list[object] = []
    glue = glue.with_deps(msc_drive=lookups.append)
    glue.save_click()
    assert lookups == []
    assert glue.state.root_path == str(tmp_path / 'device')
    assert 'sync' in gui.calls


def _planned_run(glue: SaveRun, msc_drive: Callable[[object], str | None]) -> tuple[SaveRun, list[object], list[str]]:
    """``glue`` with ``msc_drive``; the lookups it got and the roots the plan got."""
    lookups: list[object] = []
    planned: list[str] = []

    def drive(info: object) -> str | None:
        lookups.append(info)
        return msc_drive(info)

    def plan(orig: str, model: str, protected: frozenset[str]) -> SyncPlan:
        planned.append(orig)
        return file_sync.plan_sync(orig, model, protected)

    return glue.with_deps(msc_drive=drive, plan_sync=plan), lookups, planned


def test_b175_pro_drive_with_its_label_at_the_same_path_is_used(tmp_path: Path) -> None:
    """B175 (fixed): the drive lookup by label finds the Pro where it was; Save syncs there.

    B189 (fixed): the lookup runs again before the device copy and finds the Pro at the same path.
    """
    gui = ConfirmGui(answer=True)
    glue = _prepare(tmp_path, gui, 'usbmsc', {'profile_A/key1.txt': b'STRING new\n', 'profile_B/key1.txt': KEY})
    device_root = str(tmp_path / 'device')
    glue, lookups, planned = _planned_run(glue, lambda info: device_root)
    glue.save_click()
    assert lookups == [{'hid_path': b'x'}] * 2
    assert planned == [device_root]
    assert glue.state.root_path == device_root
    assert gui.calls == [BACKING_UP, 'sync', 'status:Ejecting...', 'eject', 'reset', 'status:Done!']


def test_b175_another_drive_at_the_old_path_is_not_the_target(tmp_path: Path) -> None:
    """B175 (fixed): another drive took the old letter; Save syncs to the Pro's drive the label lookup finds."""
    gui = ConfirmGui(answer=True)
    glue = _prepare(tmp_path, gui, 'usbmsc', {'profile_A/key1.txt': b'STRING new\n', 'profile_B/key1.txt': KEY})
    other = {'notes.txt': b'not a duckyPad'}
    shutil.rmtree(tmp_path / 'device')
    _write(tmp_path / 'device', other)
    new_root = tmp_path / 'new_letter'
    _write(new_root, DEVICE_TREE)
    ejected: list[object] = []
    glue, lookups, planned = _planned_run(glue.with_deps(eject=ejected.append), lambda info: str(new_root))
    glue.save_click()
    assert lookups == [{'hid_path': b'x'}] * 2
    assert planned == [str(new_root)]
    assert glue.state.root_path == str(new_root)
    assert ejected == [str(new_root)]
    assert gui.calls == [BACKING_UP, 'sync', 'status:Ejecting...', 'reset', 'status:Done!']
    assert _snapshot(tmp_path / 'device') == other


def test_b175_old_path_without_the_pro_drive_cancels_before_the_plan(tmp_path: Path) -> None:
    """B175 (fixed): the old path is still a folder, but no drive has the Pro's label; Save stops as for a gone drive."""
    gui = ConfirmGui(answer=True)
    glue = _prepare(tmp_path, gui, 'usbmsc', {'profile_A/key1.txt': KEY})
    old_root = glue.state.root_path
    glue, lookups, planned = _planned_run(glue, lambda info: None)
    glue.save_click()
    assert lookups == [{'hid_path': b'x'}]
    assert planned == []
    assert gui.calls == [f'error:{save_flow.DRIVE_TIMEOUT_TEXT}', 'status:Save cancelled']
    assert glue.state.root_path == old_root
    assert _snapshot(tmp_path / 'device') == DEVICE_TREE


def test_missing_target_is_rebooted_into_msc_first(tmp_path: Path) -> None:
    """A Pro whose drive is gone is put back in MSC mode (with its ``info_dict``) before the plan.

    The second lookup is B189's check before the device copy; it finds the drive at the same path.
    """
    gui = ConfirmGui(answer=True)
    glue = _prepare(tmp_path, gui, 'usbmsc', {'profile_A/key1.txt': b'STRING new\n', 'profile_B/key1.txt': KEY})
    device_root = tmp_path / 'device'
    shutil.rmtree(device_root)
    reboots: list[object] = []

    def remount(info: object) -> str:
        reboots.append(info)
        _write(device_root, DEVICE_TREE)
        return str(device_root)

    glue = glue.with_deps(msc_drive=remount)
    glue.save_click()
    assert reboots == [{'hid_path': b'x'}] * 2
    assert gui.calls[:2] == [BACKING_UP, 'sync']


def test_b18_save_syncs_to_the_new_drive_path_after_the_remount(tmp_path: Path) -> None:
    """B18 (fixed): the drive comes back at a new mount point; plan, backup, sync and eject all use it."""
    gui = ConfirmGui(answer=True)
    glue = _prepare(tmp_path, gui, 'usbmsc', {'profile_A/key1.txt': b'STRING new\n', 'profile_B/key1.txt': KEY})
    shutil.rmtree(tmp_path / 'device')
    new_root = tmp_path / 'new_mount'
    _write(new_root, DEVICE_TREE)
    planned: list[str] = []
    ejected: list[object] = []

    def plan(orig: str, model: str, protected: frozenset[str]) -> SyncPlan:
        planned.append(orig)
        return file_sync.plan_sync(orig, model, protected)

    glue = glue.with_deps(msc_drive=lambda info: str(new_root), plan_sync=plan, eject=ejected.append)
    glue.save_click()
    assert planned == [str(new_root)]
    assert glue.state.root_path == str(new_root)
    assert ejected == [str(new_root)]
    assert gui.calls == [BACKING_UP, 'sync', 'status:Ejecting...', 'reset', 'status:Done!']
    assert not (tmp_path / 'device').exists()


def test_b18_drive_that_does_not_come_back_cancels_before_the_plan(tmp_path: Path) -> None:
    """B18 (fixed): the remount times out; Save stops with a dialog and nothing reaches the device."""
    gui = ConfirmGui(answer=True)
    glue = _prepare(tmp_path, gui, 'usbmsc', {'profile_A/key1.txt': KEY})
    old_root = glue.state.root_path
    shutil.rmtree(tmp_path / 'device')

    def no_plan(*args: object) -> None:
        del args
        raise AssertionError('plan_sync must not run without a target')

    glue = glue.with_deps(msc_drive=lambda info: None, plan_sync=no_plan)
    glue.save_click()
    assert gui.calls == [f'error:{save_flow.DRIVE_TIMEOUT_TEXT}', 'status:Save cancelled']
    assert gui.titles[0] == ('error', 'Error')
    assert glue.state.root_path == old_root
    assert not (tmp_path / 'device').exists()
    assert (tmp_path / 'backups' / 'b1' / 'profile_A' / 'key1.txt').exists()


@pytest.mark.parametrize(
    ('connection', 'template'), [('hidmsg', save_flow.MIRROR_GONE_TEXT), ('local_dir', save_flow.TARGET_GONE_TEXT)]
)
def test_b18_gone_folder_cancels_without_an_msc_reboot(tmp_path: Path, connection: str, template: str) -> None:
    """B18 (fixed): a local folder or HID mirror that is gone is not an MSC drive; Save stops with a dialog."""
    gui = ConfirmGui(answer=True)
    glue = _prepare(tmp_path, gui, connection, {'profile_A/key1.txt': KEY})
    if connection == 'local_dir':
        glue.state.device.info_dict = None
    shutil.rmtree(tmp_path / 'device')
    reboots: list[object] = []
    glue = glue.with_deps(msc_drive=reboots.append)
    glue.save_click()
    text = template.format(path=tmp_path / 'device')
    assert gui.calls == [f'error:{text}', 'status:Save cancelled']
    assert reboots == []
    assert not (tmp_path / 'device').exists()
    assert (tmp_path / 'backups' / 'b1' / 'profile_A' / 'key1.txt').exists()


@pytest.mark.parametrize('connection', ['usbmsc', 'local_dir'])
def test_b142_save_again_works_once_the_target_is_back(tmp_path: Path, connection: str) -> None:
    """What ``DRIVE_TIMEOUT_TEXT`` and ``TARGET_GONE_TEXT`` tell the user: no Connect, so the edits stay."""
    gui = ConfirmGui(answer=True)
    glue = _prepare(tmp_path, gui, connection, {'profile_A/key1.txt': b'STRING new\n', 'profile_B/key1.txt': KEY})
    target, away = tmp_path / 'device', tmp_path / 'away'
    target.rename(away)

    def found(info: object) -> str | None:
        del info
        return str(target) if target.is_dir() else None

    glue = glue.with_deps(msc_drive=found, apply_sync=file_sync.apply_sync)
    glue.save_click()
    assert gui.calls[-1] == 'status:Save cancelled'
    away.rename(target)
    glue.with_steps(backup_dir_name=lambda state, ports: 'b2').save_click()
    assert gui.calls[-1] == 'status:Done!'
    assert (target / 'profile_A' / 'key1.txt').read_bytes() == b'STRING new\n'


def test_b142_an_empty_2020_mirror_would_hide_the_cards_files_from_the_sync(tmp_path: Path) -> None:
    """Why ``MIRROR_GONE_TEXT`` sends the user to Connect: the removed ``profile_B`` would stay on the card."""
    gui = ConfirmGui(answer=True)
    glue = _prepare(tmp_path, gui, 'hidmsg', {'profile_A/key1.txt': KEY})
    deletes: list[list[str]] = []

    def plan(orig: str, model: str, protected: frozenset[str]) -> SyncPlan:
        made = file_sync.plan_sync(orig, model, protected)
        deletes.append([op.action for op in made.ops if op.action in {FileAction.RMDIR, FileAction.DELETE_FILE}])
        return SyncPlan(device_root=orig, model_root=model, ops=())

    glue = glue.with_deps(plan_sync=plan, apply_sync=lambda *args: None)
    glue.save_click()
    shutil.rmtree(tmp_path / 'device')
    (tmp_path / 'device').mkdir()
    glue.with_steps(backup_dir_name=lambda state, ports: 'b2').save_click()
    assert [bool(found) for found in deletes] == [True, False]


# A USB stick with a copy of the Pro's profiles, so every planned path is there to write or delete.
STICK_TREE = {
    'photos/cat.jpg': b'not a duckyPad',
    'profile_A/key1.txt': b'STRING old copy\n',
    'profile_B/key1.txt': KEY,
}


@dataclass(frozen=True)
class SwapGui(ConfirmGui):
    """Before it answers, the Pro is unplugged and a USB stick takes its drive path (B189).

    ``drive`` is the path the Save found the Pro at; the Pro's files move to ``pro``. ``found`` is what the
    drive lookup by label returns: ``drive`` until the swap, then ``found_after`` (None: the Pro is gone).
    """

    drive: Path = Path()
    pro: Path = Path()
    found_after: str | None = None
    found: list[str | None] = field(default_factory=list)

    def askyesno_warning(self, title: str, message: str, *, buttons: object = None) -> bool:
        self.drive.rename(self.pro)
        _write(self.drive, STICK_TREE)
        self.found[0] = self.found_after
        return super().askyesno_warning(title, message, buttons=buttons)


@pytest.mark.parametrize('replugged', [False, True])
def test_b189_drive_swapped_during_a_question_stops_before_any_write(tmp_path: Path, replugged: bool) -> None:
    """B189 (fixed): another drive has the Pro's path when the user answers; Save writes to neither drive."""
    drive, pro = tmp_path / 'device', tmp_path / 'pro'
    found_after = str(pro) if replugged else None
    gui = SwapGui(answer=True, drive=drive, pro=pro, found_after=found_after, found=[str(drive)])
    glue = _prepare(tmp_path, gui, 'usbmsc', {'profile_A/key1.txt': b'STRING new\n'})
    glue = glue.with_deps(msc_drive=lambda info: gui.found[0], apply_sync=file_sync.apply_sync)
    glue.save_click()
    assert _snapshot(drive) == STICK_TREE
    assert _snapshot(pro) == DEVICE_TREE
    assert not (tmp_path / 'backups' / 'b1_device_before_save').exists()
    text = save_flow.DRIVE_CHANGED_TEXT.format(path=drive)
    assert gui.calls == ['ask', f'error:{text}', 'status:Save cancelled']
