"""Save, profile import and the export's temp save, without Tk (step 7.7).

Moved from ``duckypad_config.py`` with its behaviour unchanged: the same
dialogs in the same order, the same status text. Every function takes the
session state (``app_state.AppState``) and the ports (``ui_ports.SavePorts``);
the GUI's ``save_click``, ``import_profile_click`` and ``export_profile_click``
build the ports per click.

Save's order (B4 and the data-loss guardrails): ask before it leaves out keys
a duckyPad 2020 has no slot for (B69; No cancels), write the new backup, show the
once-per-load notice, remount a gone Pro drive and use its path (B18 fixed;
a gone target cancels Save), plan the sync, ask before it deletes profiles,
ask before it keeps old key files of a reassigned key (re-plan on Yes), copy
the device's tree to app data, apply the sync, release the skipped files it
wrote over, eject and reboot (MSC) or reboot and refresh the HID mirror
(2020), show "Done!". B9: a ``DeviceError`` stops Save with no reboot; B56: so does
a ``SyncDeleteError``.
"""

import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import cast

import compile_service
import device_backup
import dropped_keys
import load_notice
import profile_delete_confirm
import profile_store
import profile_transfer
import stale_key_files
from app_state import AppState
from console_log import console
from device_model import DuckyPadDevice
from domain_errors import (
    CompileError,
    DeviceBackupError,
    DeviceError,
    DuckypadError,
    ProfileImportError,
    SaveError,
    SyncDeleteError,
)
from dp_constants import MAX_PROFILE_COUNT
from file_sync import SyncPlan
from profile_names import is_name_taken
from profile_store import SaveHooks, SaveTarget
from ui_ports import DeviceInfo, SavePorts, StatusLine


__all__ = [
    'DEFAULT_STEPS',
    'DRIVE_TIMEOUT_TEXT',
    'IMPORT_CLASH_TEXT',
    'IMPORT_FULL_TEXT',
    'TARGET_GONE_TEXT',
    'SaveSteps',
    'ask_stale_key_files',
    'back_up_device',
    'confirm_dropped_keys',
    'confirm_profile_deletes',
    'import_profile',
    'make_backup_dir_name',
    'make_save_hooks',
    'save_click',
    'save_everything',
    'save_profile_to_temp_dir',
    'show_skipped_notice_once',
]

# The 50 ms pause after each profile folder is kept from the original save loop.
_MKDIR_PAUSE_S = 0.05

# B18 (fixed): Save's dialogs when its target is gone. The new backup is
# already written, so the edits are safe in app data and in the app.
DRIVE_TIMEOUT_TEXT = (
    "duckyPad didn't show up in time!\n\nNothing was written to it. Your edits are kept: press Save to try again."
)
TARGET_GONE_TEXT = (
    "Can't find the save target:\n{path}\n\nNothing was written to it. Your edits are kept: "
    'press Connect (or select the folder again), then Save.'
)
# B12 (fixed in step 7.12): Import's dialogs for a full list and a clashing name.
IMPORT_FULL_TEXT = f'A duckyPad holds at most {MAX_PROFILE_COUNT} profiles.\n\nRemove one, then import again.'
IMPORT_CLASH_TEXT = (
    'A profile named "{name}" already exists (names that differ only in case or trailing dots count as the same).'
    '\n\nRename or remove it, then import again.'
)


def make_save_hooks(status: StatusLine, sleep: Callable[[float], object]) -> SaveHooks:
    """The tree write's UI hooks: each file's status text (then a UI update), a pause after each profile folder."""

    def show(message: str) -> None:
        status.set(message)
        status.update()

    def pause() -> None:
        sleep(_MKDIR_PAUSE_S)

    return SaveHooks(status=show, after_mkdir=pause)


def save_everything(state: AppState, ports: SavePorts, save_path: str, dp_obj: DuckyPadDevice) -> bool:
    """Compile every key and write the model tree to ``save_path``; False (after a dialog) on failure."""
    try:
        compile_service.compile_all_scripts(state.profiles, state.settings)
    except CompileError as e:
        ports.dialogs.showerror('Error', str(e))
        return False
    ports.status.set('Saving...')
    ports.status.update()
    target = SaveTarget(save_path=save_path, device_type=dp_obj.device_type)
    hooks = make_save_hooks(ports.status, ports.deps.sleep)
    try:
        profile_store.write_profile_tree(state.profiles, state.settings, target, hooks)
    except SaveError as e:
        ports.dialogs.showerror('Error', str(e))
        ports.status.set('Save FAILED!')
        return False
    return True


def make_backup_dir_name(state: AppState, ports: SavePorts) -> str:
    """The new backup's folder name: model prefix and the local time now."""
    return profile_store.make_backup_dir_name(state.device.device_type, ports.deps.now().astimezone())


@dataclass(frozen=True)
class SaveSteps:
    """The two steps Save and the export's temp save run through, replaceable as one record."""

    save_everything: Callable[[AppState, SavePorts, str, DuckyPadDevice], bool]
    backup_dir_name: Callable[[AppState, SavePorts], str]


DEFAULT_STEPS = SaveSteps(save_everything=save_everything, backup_dir_name=make_backup_dir_name)


def show_skipped_notice_once(state: AppState, ports: SavePorts) -> None:
    """B4: tell the user once per load which skipped items Save keeps on the device."""
    notice = state.skipped_on_load.take_notice()
    if notice:
        ports.dialogs.showwarning(load_notice.NOTICE_TITLE, notice)


def confirm_dropped_keys(state: AppState, ports: SavePorts) -> bool:
    """B69: ask before Save leaves out keys the target model has no slot for; False cancels Save."""
    dropped = dropped_keys.find_dropped(state.profiles, state.device.device_type)
    if not dropped:
        return True
    text = dropped_keys.dropped_question_text(dropped, profile_delete_confirm.target_name(state.device))
    return ports.dialogs.askyesno_warning(dropped_keys.DROPPED_TITLE, text)


def confirm_profile_deletes(state: AppState, ports: SavePorts, plan: SyncPlan) -> bool:
    """Guardrail: ask before a sync deletes profile folders the device has; True when there are none."""
    changes = profile_delete_confirm.profile_changes(plan.ops, plan.model_root)
    if not changes.needs_confirm:
        return True
    target = profile_delete_confirm.target_name(state.device)
    text = profile_delete_confirm.confirm_delete_text(changes, target)
    # No is the default button: Enter must not delete profiles.
    answer = ports.dialogs.askyesno_warning(profile_delete_confirm.CONFIRM_TITLE, text)
    return bool(answer)


def ask_stale_key_files(state: AppState, ports: SavePorts, plan: SyncPlan, protected: frozenset[str]) -> frozenset[str]:
    """B4: ask whether to delete old key files the model would revive for a reassigned key; the paths to delete."""
    stale = stale_key_files.find_stale(protected, plan.device_root, plan.model_root)
    stale = tuple(item for item in stale if item.path not in state.skipped_on_load.kept)
    if not stale:
        return frozenset()
    paths = frozenset(item.path for item in stale)
    text = stale_key_files.stale_question_text(stale, profile_delete_confirm.target_name(state.device))
    # No is the default button: Enter must not delete files.
    if ports.dialogs.askyesno_warning(stale_key_files.STALE_TITLE, text):
        return paths
    state.skipped_on_load.keep(paths)
    return frozenset()


def back_up_device(state: AppState, ports: SavePorts, plan: SyncPlan) -> bool:
    """Guardrail: copy the device's current tree next to the new backup; False (after a dialog) when that fails."""
    ports.status.set(device_backup.BACKUP_STATUS)
    ports.status.update()
    target = profile_delete_confirm.target_name(state.device)
    try:
        destination = device_backup.free_device_backup_path(plan.model_root)
        device_backup.back_up_device_tree(plan.device_root, destination, target)
    except DeviceBackupError as e:
        ports.dialogs.showerror('Error', str(e))
        ports.status.set('Save cancelled')
        return False
    return True


def _connected_info(state: AppState) -> DeviceInfo:
    return cast('DeviceInfo', state.device.info_dict)  # set by Connect


def _reboot_device(state: AppState, ports: SavePorts, this_backup_path: str, protected: frozenset[str]) -> None:
    """After the sync: eject and reboot a Pro drive, or reboot a 2020 and refresh its HID mirror."""
    deps = ports.deps
    if state.device.connection_type == state.device.usbmsc:
        ports.status.set('Ejecting...')
        ports.status.update()
        deps.eject(state.root_path)
        deps.sw_reset(cast('dict', state.device.info_dict))  # set by Connect
    elif state.device.connection_type == state.device.hidmsg:
        deps.sw_reset(cast('dict', state.device.info_dict))  # set by Connect
        # The card keeps the protected paths, so the mirror keeps them too.
        deps.refresh_hid_mirror(deps.hid_dump_path, this_backup_path, protected)


def _ready_target(state: AppState, ports: SavePorts) -> bool:
    """Make sure ``state.root_path`` is a folder; False (after a dialog) when Save must stop before the sync.

    B18 (fixed): a Pro whose drive is gone is put back in MSC mode and Save
    syncs to the drive path that remount returns (it may be a new mount point).
    A drive that does not come back, or a local folder or HID mirror that is
    gone, cancels Save with a dialog before anything reaches the device.
    """
    if state.root_path and Path(state.root_path).is_dir():
        return True
    if state.device.connection_type == state.device.usbmsc:
        drive_path = ports.deps.msc_drive(_connected_info(state))
        if drive_path is not None:
            state.root_path = drive_path
            return True
        text = DRIVE_TIMEOUT_TEXT
    else:
        text = TARGET_GONE_TEXT.format(path=state.root_path)
    ports.dialogs.showerror('Error', text)
    ports.status.set('Save cancelled')
    return False


def _sync_to_target(state: AppState, ports: SavePorts, this_backup_path: str, protected: frozenset[str]) -> None:
    deps = ports.deps
    if not _ready_target(state, ports):
        return
    plan = deps.plan_sync(state.root_path, this_backup_path, protected)
    # No keeps the new backup and the edits in the app; nothing reaches the device.
    if not confirm_profile_deletes(state, ports, plan):
        ports.status.set('Save cancelled')
        return
    # B4: old key files of a reassigned key are deleted only when the user says Yes.
    deleting = ask_stale_key_files(state, ports, plan, protected)
    if deleting:
        protected = stale_key_files.release(protected, deleting, plan.device_root)
        plan = deps.plan_sync(state.root_path, this_backup_path, protected)
    # Nothing reaches the device unless its current tree is copied to app data first.
    if not back_up_device(state, ports, plan):
        return
    deps.apply_sync(plan, state.device, deps.progress)
    # The device now holds the model's version of any skipped file the sync
    # wrote over, so a later Save may delete it like any model file.
    state.skipped_on_load.synced(this_backup_path, deleting)
    _reboot_device(state, ports, this_backup_path, protected)
    ports.status.set('Done!')


def save_click(state: AppState, ports: SavePorts, steps: SaveSteps = DEFAULT_STEPS) -> None:
    """Save: write a new backup of the model, then make the target equal to it (see the module docstring)."""
    if not confirm_dropped_keys(state, ports):
        return
    this_backup_path = str(Path(ports.deps.backup_path) / steps.backup_dir_name(state, ports))
    if steps.save_everything(state, ports, this_backup_path, state.device) is False:
        ports.dialogs.showerror('Error', 'Backup save failed')
        return
    show_skipped_notice_once(state, ports)
    # B4: paths the load left out are never deleted by the sync.
    protected = state.skipped_on_load.report.protected_paths
    try:
        _sync_to_target(state, ports, this_backup_path, protected)
    except (DeviceError, SyncDeleteError) as e:
        # B9 (step 5): the device rejected an op or stopped answering; B56: a
        # delete on the Pro's drive or the local folder failed. The sync
        # stopped there, so no reboot and no HID mirror refresh.
        ports.status.set('Save failed')
        ports.dialogs.showerror('Save failed', str(e))
    except (DuckypadError, OSError, ValueError) as e:
        # Step 7.7 (owner decision, docs/tech-debt.md step 7 row): was
        # ``except Exception``. A domain or file-system error ends Save with its
        # text in a dialog and the traceback on the console. ``ValueError`` comes
        # from data, not a bug: a HID save of a tree loaded from disk whose path
        # is longer than one frame (``hid_transport.make_frame``) or holds a
        # non-ASCII character (``hid_transport.text_payload``, hidapi's
        # ``bytes()``). Any other error is a bug and propagates (Tk prints it
        # from the button callback); since the B18 fix that includes
        # ``TypeError``.
        console.exception('save_click: %s', e)
        ports.dialogs.showinfo('save_click', str(e))


def import_profile(state: AppState, ports: SavePorts) -> None:
    """Ask for a ``duckyPad_Profile.zip`` and append its profile to the model.

    B12 (fixed in step 7.12): a full list (``MAX_PROFILE_COUNT``) is refused
    before the file dialog, and a profile whose name clashes with one in the
    list (``profile_names.is_name_taken``) is not appended; each with a dialog.
    """
    if len(state.profiles) >= MAX_PROFILE_COUNT:
        ports.dialogs.showerror('Error', IMPORT_FULL_TEXT)
        return
    ports.dialogs.showinfo('Import', 'Select a duckyPad_Profile.zip file')
    file_path = ports.dialogs.askopenfilename(title='Select a file')
    if file_path == '':
        return
    try:
        this_profile = profile_transfer.import_profile_zip(file_path, ports.deps.temp_dir_path)
    except ProfileImportError as e:
        ports.dialogs.showerror('Error', str(e))
        return
    name = str(this_profile.name)
    if is_name_taken(name, [str(profile.name) for profile in state.profiles]):
        ports.dialogs.showerror('Error', IMPORT_CLASH_TEXT.format(name=name))
        return
    state.profiles.append(this_profile)
    ports.grid.update_profile_display()


def save_profile_to_temp_dir(
    state: AppState, ports: SavePorts, dp_obj: DuckyPadDevice, steps: SaveSteps = DEFAULT_STEPS
) -> bool:
    """Export's first half: clear the temp folder and save the model there; False (after a dialog) on failure."""
    shutil.rmtree(ports.deps.temp_dir_path, ignore_errors=True)
    if steps.save_everything(state, ports, ports.deps.temp_dir_path, dp_obj) is False:
        ports.dialogs.showerror('Error', 'Profile Export Failed')
        return False
    ports.status.set('Done!')
    return True
