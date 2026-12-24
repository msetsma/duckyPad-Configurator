"""Save, profile import and the export's temp save (step 7.7).

The same dialogs in the same order, the same status text. Every function takes
the session state (``session.Session``) and the ports (``ui_ports.SavePorts``);
the core process and the CLI ``push`` build the ports per call.

Save's order (B4 and the data-loss guardrails): refuse a target with a linked
profile folder (B108) or file it could change (B110; for a Pro: below, once its drive is found),
more profiles than the model loads (B103) or a profile
name too long to load (B105) or with a dot or space at its end (B120), ask before it leaves out keys
a duckyPad 2020 has no slot for (B69; No cancels), write the new backup, show the
once-per-load notice, remount a gone Pro drive and use its path (B18 fixed;
a gone target cancels Save; B175: a Pro's drive is found again by its label), refuse links on that Pro drive
(B108, B110), refuse to write a profile into a folder that was not loaded, or for a push ask (dpc-lrz), release the
skipped files that a stopped Save wrote over (B148), plan the sync, ask before it deletes profiles,
ask before it keeps old key files of a reassigned key (re-plan on Yes), show the final plan's changes to
``SaveDeps.preview`` when one is given (F21; False cancels Save), look a Pro's drive up by its label
again and stop when it is no longer at the planned path (B189), ask before it overwrites or deletes a file that
changed on disk outside the app (dpc-267, ``disk_guard``; No cancels), copy
the device's tree to app data, apply the sync, release the skipped files it
wrote over, eject and reboot (MSC) or reboot and refresh the HID mirror
(2020), switch the rebooted duckyPad to the profile the caller names (F13; a failure is only logged),
show "Done!", then delete old backups (F10, a failure is only logged).
F16: each step logs its duration (``step_timer.timed`` by ``SaveDeps.clock``): compile, write_tree, find_target, plan,
check_target, device_backup, sync, eject, reboot, mirror, show_profile, prune, and the whole Save as ``save``.
F18 R9: ``SaveDeps.step_started`` hears each of these steps' names as it starts; it only observes.
B9: a ``DeviceError`` stops Save with no reboot; B56: so does
a ``SyncDeleteError``. Step 8.4: an ``EjectTimeoutError`` ends it with a warning, no reboot and no "Done!"
(B76: after an ``EjectUnconfirmedError`` the edits also count as unsaved).
B152: every other error that stops the sync says how to keep the edits and finish the Save (``save_errors``).

F8: a Save to the open pad copy (``Session.pad_copy``) asks no "Delete profiles?" question and shows no
preview: both belong to Deploy, and the folder backup keeps the copy's old profiles. It always writes
``user_header.txt``, empty when there is no header, so Deploy writes the copy's header and never keeps the
pad's. Every other step stays.
"""

import shutil
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import timedelta
from functools import partial
from pathlib import Path

from dpconfig.adapters.console_log import console
from dpconfig.adapters.profile_store import SaveHooks, SaveTarget
from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.domain.domain_errors import (
    CompileError,
    DeviceBackupError,
    DeviceError,
    DuckypadError,
    EjectTimeoutError,
    EjectUnconfirmedError,
    MirrorUpdateError,
    ProfileImportError,
    SaveError,
    SyncDeleteError,
)
from dpconfig.domain.dp_constants import MAX_PROFILE_COUNT_DP20, MAX_PROFILE_NAME_LEN
from dpconfig.domain.profile_limit import max_profile_count
from dpconfig.domain.profile_names import (
    INVALID_FILENAME_CHARACTERS,
    drop_invalid_characters,
    find_long_names,
    find_non_ascii_names,
    find_untrimmed_names,
    is_name_taken,
    trim_name,
)
from dpconfig.domain.save_scope import make_save_scope
from dpconfig.domain.sync_plan import SyncPlan, renamed_dirs
from dpconfig.service_layer import (
    compile_service,
    disk_guard,
    dropped_keys,
    load_notice,
    profile_delete_confirm,
    save_errors,
    stale_key_files,
)
from dpconfig.service_layer.connect_state import connected_info
from dpconfig.service_layer.save_changes import save_changes
from dpconfig.service_layer.session import Session
from dpconfig.service_layer.step_timer import timed
from dpconfig.service_layer.ui_ports import Buttons, ChoiceUnansweredError, SaveDeps, SavePorts, StatusLine


__all__ = [
    'BACKUP_STATUS',
    'COMPILE_STATUS',
    'DEFAULT_STEPS',
    'DRIVE_CHANGED_TEXT',
    'DRIVE_TIMEOUT_TEXT',
    'EJECT_TIMEOUT_STATUS',
    'EJECT_TIMEOUT_TITLE',
    'IMPORT_CLASH_TEXT',
    'IMPORT_NO_NAME_TEXT',
    'MIRROR_GONE_TEXT',
    'SHOW_PROFILE_STATUS',
    'TARGET_GONE_TEXT',
    'UNLISTED_TITLE',
    'SaveSteps',
    'ask_stale_key_files',
    'back_up_device',
    'confirm_dropped_keys',
    'confirm_profile_deletes',
    'has_linked_profiles',
    'has_long_names',
    'has_non_ascii_names',
    'has_too_many_profiles',
    'has_untrimmed_names',
    'import_full_text',
    'import_profile',
    'linked_profiles_text',
    'long_names_text',
    'make_backup_dir_name',
    'make_save_hooks',
    'non_ascii_names_text',
    'prune_backups',
    'save_click',
    'save_everything',
    'save_profile_to_temp_dir',
    'show_profile',
    'show_skipped_notice_once',
    'too_many_profiles_text',
    'untrimmed_names_text',
]

COMPILE_STATUS = 'Compiling...'
BACKUP_STATUS = 'Backing up current profiles...'
EJECT_TIMEOUT_STATUS = 'Saved, but not ejected'
SHOW_PROFILE_STATUS = 'Opening {name} on the duckyPad...'
EJECT_TIMEOUT_TITLE = 'Do not unplug yet'
DRIVE_TIMEOUT_TEXT = (
    "duckyPad didn't show up in time!\n\nNothing was written to it. Your edits are kept: press Save to try again."
)
DRIVE_CHANGED_TEXT = (
    "The duckyPad's drive is no longer at:\n{path}\n\n"
    'It was unplugged, or another drive took its place, during this Save. '
    'Nothing was written to the duckyPad or to that drive. Your edits are still in this window, '
    'and the new backup holds what Save would write.\n\n'
    'Plug in the duckyPad, then press Save again. Do not press Connect: it replaces your edits.'
)
TARGET_GONE_TEXT = (
    "Can't find the save target:\n{path}\n\nNothing was written to it. Your edits are still in this window, "
    'and the new backup holds what Save would write.\n\n'
    'Make the folder available again at the same path, then press Save again. '
    'Do not press Connect: it replaces your edits.'
)
# Not "Save again": a mirror that is empty or old hides files of the card from the sync. Only Connect reads the card.
MIRROR_GONE_TEXT = (
    "Can't find the copy of the SD card that Connect made:\n{path}\n\n"
    'Nothing was written to the duckyPad. Your edits are still in this window, '
    'and the new backup holds what Save would write.\n\n'
    'Only Connect can make the copy again, and it replaces your edits. '
    f'{save_errors.CONNECT_STEPS}'
)
LINK_CHECK_FAILED_TEXT = 'Could not check the {target} before saving:\n\n{error}\n\nNothing was written to the {target}. Your edits are kept.'
UNLISTED_TITLE = 'Profile folder in the way'
_UNLISTED_SAVE_TEXT = (
    'Nothing was written to the folder. Your edits are kept.\n\n'
    'Rename your profile, then Save again. Or move the folder above somewhere else first.\n\n'
    'To load that folder instead, add its number and name to profile_info.txt, then open the profiles again. '
    'That drops your unsaved edits.'
)
_UNLISTED_PUSH_TEXT = (
    'If an earlier write to this {target} stopped part way, it left them, and it is safe to go on.\n\n'
    'If not, cancel, rename your profile, then try again. Going on replaces files in these folders. '
    'The files as they are now go to the backup folder first.'
)
_UNLISTED_BUTTONS = Buttons(yes='Replace', no='Cancel', danger=True)
IMPORT_CLASH_TEXT = (
    'A profile named "{name}" already exists (names that differ only in case or trailing dots count as the same).'
    '\n\nRename or remove it, then import again.'
)
IMPORT_NO_NAME_TEXT = 'The profile in this file has no name. Rename its folder inside the zip, then import again.'
IMPORT_BAD_CHARACTER_TEXT = (
    'The profile name "{name}" has a character that a profile name cannot have: '
    f'{" ".join(sorted(INVALID_FILENAME_CHARACTERS))}'
    '\n\nRename its folder inside the zip, then import again.'
)


@contextmanager
def _step(deps: SaveDeps, step: str) -> Iterator[None]:
    """Save's ``step``: ``deps.step_started`` hears its name, then ``timed`` logs its duration (F16)."""
    deps.step_started(step)
    with timed(deps.clock, step):
        yield


def make_save_hooks(status: StatusLine) -> SaveHooks:
    """The tree write's UI hooks: each file's status text."""
    return SaveHooks(status=status.set)


def save_everything(state: Session, ports: SavePorts, save_path: str, dp_obj: DuckyPadDevice) -> bool:
    """Compile every key, write the model tree to ``save_path``; False (after a dialog) on failure."""
    ports.status.set(COMPILE_STATUS)
    try:
        with _step(ports.deps, 'compile'):
            compile_service.compile_all_scripts(state.profiles, state.settings, device_type=dp_obj.device_type)
    except CompileError as e:
        ports.dialogs.showerror('Error', str(e))
        ports.status.set('Save FAILED!')
        return False
    ports.status.set('Saving...')
    # F8: a pad copy always has user_header.txt, so Deploy writes the copy's header, also an empty one.
    target = SaveTarget(save_path=save_path, device_type=dp_obj.device_type, header_file=state.pad_copy is not None)
    hooks = make_save_hooks(ports.status)
    try:
        with _step(ports.deps, 'write_tree'):
            ports.deps.write_tree(state.profiles, state.settings, target, hooks)
    except SaveError as e:
        ports.dialogs.showerror('Error', str(e))
        ports.status.set('Save FAILED!')
        return False
    return True


def make_backup_dir_name(state: Session, ports: SavePorts) -> str:
    """The new backup's folder name: model prefix and the local time now, or the next second no folder has.

    B179 (fixed): a second Save within one second wrote over the first backup, so a removed profile stayed in it
    and the sync neither asked nor deleted it.
    """
    now = ports.deps.now().astimezone()
    name = ports.deps.backup_dir_name(state.device.device_type, now)
    while (Path(ports.deps.backup_path) / name).exists():
        now += timedelta(seconds=1)
        name = ports.deps.backup_dir_name(state.device.device_type, now)
    return name


@dataclass(frozen=True)
class SaveSteps:
    """The two steps Save and the export's temp save run through, replaceable as one record."""

    save_everything: Callable[[Session, SavePorts, str, DuckyPadDevice], bool]
    backup_dir_name: Callable[[Session, SavePorts], str]


DEFAULT_STEPS = SaveSteps(save_everything=save_everything, backup_dir_name=make_backup_dir_name)


def show_skipped_notice_once(state: Session, ports: SavePorts) -> None:
    """B4: tell the user once per load which skipped items Save keeps on the device."""
    notice = state.skipped_on_load.pending_notice()
    if notice:
        # D17: a UI gone here raises ChoiceUnansweredError, so the notice stays owed for the next Save.
        ports.dialogs.showwarning(load_notice.NOTICE_TITLE, notice, buttons=load_notice.NOTICE_BUTTONS)
        state.skipped_on_load.take_notice()


def linked_profiles_text(folders: Sequence[str], target: str, files: Sequence[str] = ()) -> str:
    """Why Save refuses the linked profile ``folders`` (B108) and ``files`` (B110; ``target``: 'duckyPad' or 'folder')."""
    sections: list[str] = []
    if folders:
        head = 'These profile folders are links' if len(folders) > 1 else 'This profile folder is a link'
        listed = '\n'.join(profile_delete_confirm.listed_names(folders))
        sections.append(f'{head} (symlink or junction) to another place:\n{listed}')
    if files:
        head = 'These files are links' if len(files) > 1 else 'This file is a link'
        listed = '\n'.join(profile_delete_confirm.listed_names(files))
        sections.append(f'{head} (symlink) to another place:\n{listed}')
    harm = 'change or delete files there' if folders else 'change the file there or delete the link'
    kinds = ' or '.join([*(['folder'] if folders else []), *(['file'] if files else [])])
    sections += [
        f'Saving would {harm}. Nothing was written to the {target}. Your edits are kept.',
        f'Replace each link in the {target} with a real {kinds}, then Save again.',
    ]
    return '\n\n'.join(sections)


def has_linked_profiles(state: Session, ports: SavePorts) -> bool:
    """True (after a dialog) when Save must stop: the check failed, or found a link.

    That is a linked profile folder (B108) or a linked file Save could write or delete (B110).
    It reads ``state.root_path``, so for a Pro it runs after ``_ready_target`` found the drive.
    """
    target = profile_delete_confirm.target_name(state.device)
    protected = state.skipped_on_load.report.protected_paths
    scope = make_save_scope(state.profiles, state.settings, state.device.device_type, protected)
    try:
        folders = ports.deps.linked_profiles(state.root_path)
        files = [path for path in ports.deps.linked_files(state.root_path, scope) if path not in folders]
    except OSError as e:
        text = LINK_CHECK_FAILED_TEXT.format(target=target, error=e)
    else:
        if not folders and not files:
            return False
        text = linked_profiles_text(folders, target, files)
    ports.dialogs.showerror('Error', text)
    ports.status.set('Save cancelled')
    return True


def _unlisted_text(folders: Sequence[str]) -> str:
    listed = '\n'.join(profile_delete_confirm.listed_names(folders))
    return (
        f'These folders hold a profile that the app did not load, and one of your profiles has the same name:\n{listed}'
        '\n\nUpper and lower case count as the same.'
    )


def _may_write_folders(state: Session, ports: SavePorts, model_root: str, *, is_push: bool) -> bool:
    """dpc-lrz: False (after a dialog) when Save must stop: a profile would go into a folder that was not loaded.

    A push asks instead: a push that stopped leaves such folders, and only another one completes them.
    """
    folders = state.skipped_on_load.foreign_folders(state.root_path, model_root, ports.deps.file_job)
    if not folders:
        return True
    if is_push:
        target = profile_delete_confirm.target_name(state.device)
        text = f'{_unlisted_text(folders)}\n\n{_UNLISTED_PUSH_TEXT.format(target=target)}'
        allowed = ports.dialogs.askyesno_warning(UNLISTED_TITLE, text, buttons=_UNLISTED_BUTTONS)
    else:
        paths = [str(Path(state.root_path) / name) for name in folders]
        ports.dialogs.showerror(UNLISTED_TITLE, f'{_unlisted_text(paths)}\n\n{_UNLISTED_SAVE_TEXT}')
        allowed = False
    if not allowed:
        ports.status.set('Save cancelled')
    return allowed


def _holds_at_most(limit: int) -> str:
    model = 'duckyPad 2020' if limit == MAX_PROFILE_COUNT_DP20 else 'duckyPad'
    return f'A {model} holds at most {limit} profiles.'


def import_full_text(limit: int) -> str:
    """Why Import adds nothing to a list that already holds ``limit`` profiles (B12, B103)."""
    return f'{_holds_at_most(limit)}\n\nRemove one, then import again.'


def too_many_profiles_text(count: int, limit: int) -> str:
    """B103: why Save refuses ``count`` profiles on a model that holds ``limit``."""
    extra = count - limit
    noun = 'profile' if extra == 1 else 'profiles'
    return (
        f'{_holds_at_most(limit)} There are {count} now, and it would not load the rest.\n\n'
        'Nothing was written. Your edits are kept.\n\n'
        f'Remove {extra} {noun}, then Save again. To keep a profile, Export it first.'
    )


def has_too_many_profiles(state: Session, ports: SavePorts) -> bool:
    """B103: True (after a dialog) when Save must stop: the target model does not load that many profiles."""
    count = len(state.profiles)
    limit = max_profile_count(state.device.device_type)
    if count <= limit:
        return False
    ports.dialogs.showerror('Error', too_many_profiles_text(count, limit))
    ports.status.set('Save cancelled')
    return True


def long_names_text(names: Sequence[str]) -> str:
    """B105: why Save refuses the too long profile ``names``."""
    listed = '\n'.join(profile_delete_confirm.listed_names(names))
    return (
        f'A duckyPad does not load a profile whose name is longer than {MAX_PROFILE_NAME_LEN} characters '
        f'(an accented letter counts as 2 or more):\n{listed}\n\n'
        'Nothing was written. Your edits are kept.\n\n'
        f'Rename {"it" if len(names) == 1 else "them"}, then Save again.'
    )


def has_long_names(state: Session, ports: SavePorts) -> bool:
    """B105: True (after a dialog) when Save must stop: no duckyPad loads a profile with so long a name."""
    names = find_long_names([str(profile.name) for profile in state.profiles])
    if not names:
        return False
    ports.dialogs.showerror('Error', long_names_text(names))
    ports.status.set('Save cancelled')
    return True


def non_ascii_names_text(names: Sequence[str]) -> str:
    """B180: why Save refuses the profile ``names`` with a character outside printable ASCII."""
    listed = '\n'.join(profile_delete_confirm.listed_names(names))
    return (
        'A duckyPad does not load a profile whose name has letters or signs outside plain English '
        f'(A to Z, digits, spaces and common punctuation):\n{listed}\n\n'
        'Nothing was written. Your edits are kept.\n\n'
        f'Rename {"it" if len(names) == 1 else "them"}, then Save again.'
    )


def has_non_ascii_names(state: Session, ports: SavePorts) -> bool:
    """B180: True (after a dialog) when Save must stop: the Pro skips a profile whose name is not printable ASCII."""
    names = find_non_ascii_names([str(profile.name) for profile in state.profiles])
    if not names:
        return False
    ports.dialogs.showerror('Error', non_ascii_names_text(names))
    ports.status.set('Save cancelled')
    return True


def untrimmed_names_text(names: Sequence[str], action: str = 'Save') -> str:
    """B120: why ``action`` (Save or Export) refuses the profile ``names`` that end in a dot or a space."""
    listed = '\n'.join(profile_delete_confirm.listed_names([f'"{name}"' for name in names]))
    return (
        'A profile name must not end in a dot or a space, because the SD card drops them '
        f'from the folder name:\n{listed}\n\n'
        'Nothing was written. Your edits are kept.\n\n'
        f'Rename {"it" if len(names) == 1 else "them"}, then {action} again.'
    )


def has_untrimmed_names(state: Session, ports: SavePorts, action: str = 'Save') -> bool:
    """B120: True (after a dialog) when ``action`` must stop: a name ends in a dot or a space."""
    names = find_untrimmed_names([str(profile.name) for profile in state.profiles])
    if not names:
        return False
    ports.dialogs.showerror('Error', untrimmed_names_text(names, action))
    ports.status.set(f'{action} cancelled')
    return True


def confirm_dropped_keys(state: Session, ports: SavePorts) -> bool:
    """B69: ask before Save leaves out keys the target model has no slot for; False cancels Save."""
    dropped = dropped_keys.find_dropped(state.profiles, state.device.device_type)
    if not dropped:
        return True
    text = dropped_keys.dropped_question_text(dropped, profile_delete_confirm.target_name(state.device))
    return ports.dialogs.askyesno_warning(dropped_keys.DROPPED_TITLE, text, buttons=dropped_keys.DROPPED_BUTTONS)


def confirm_profile_deletes(state: Session, ports: SavePorts, plan: SyncPlan) -> bool:
    """Guardrail: ask before a sync deletes profile folders the device has; True when there are none."""
    changes = profile_delete_confirm.profile_changes(plan.ops, plan.model_root)
    if not changes.needs_confirm:
        return True
    target = profile_delete_confirm.target_name(state.device)
    text = profile_delete_confirm.confirm_delete_text(changes, target)
    buttons = profile_delete_confirm.confirm_delete_buttons(changes)
    answer = ports.dialogs.askyesno_warning(profile_delete_confirm.CONFIRM_TITLE, text, buttons=buttons)
    return bool(answer)


def ask_stale_key_files(state: Session, ports: SavePorts, plan: SyncPlan, protected: frozenset[str]) -> frozenset[str]:
    """B4: ask whether to delete old key files the model would revive for a reassigned key; the paths to delete."""
    find_stale = partial(stale_key_files.find_stale, protected, plan.device_root, plan.model_root)
    stale = ports.deps.file_job(find_stale)
    stale = tuple(item for item in stale if item.path not in state.skipped_on_load.kept)
    if not stale:
        return frozenset()
    paths = frozenset(item.path for item in stale)
    text = stale_key_files.stale_question_text(stale, profile_delete_confirm.target_name(state.device))
    if ports.dialogs.askyesno_warning(stale_key_files.STALE_TITLE, text, buttons=stale_key_files.STALE_BUTTONS):
        return paths
    state.skipped_on_load.keep(paths)
    return frozenset()


def back_up_device(state: Session, ports: SavePorts, plan: SyncPlan) -> bool:
    """Guardrail: copy the device's current tree next to the new backup; False (after a dialog) when that fails."""
    ports.status.set(BACKUP_STATUS)
    target = profile_delete_confirm.target_name(state.device)
    try:
        with _step(ports.deps, 'device_backup'):
            destination = ports.deps.free_backup_path(plan.model_root)
            ports.deps.back_up_tree(plan.device_root, destination, target)
    except DeviceBackupError as e:
        ports.dialogs.showerror('Error', str(e))
        ports.status.set('Save cancelled')
        return False
    return True


def _reboot_device(state: Session, ports: SavePorts, this_backup_path: str, protected: frozenset[str]) -> None:
    """After the sync: eject and reboot a Pro drive, or reboot a 2020 and refresh its HID mirror."""
    deps = ports.deps
    if state.device.connection_type == state.device.usbmsc:
        ports.status.set('Ejecting...')
        with _step(deps, 'eject'):
            deps.eject(state.root_path)
        with _step(deps, 'reboot'):
            deps.sw_reset(dict(connected_info(state.device)))
    elif state.device.connection_type == state.device.hidmsg:
        with _step(deps, 'reboot'):
            deps.sw_reset(dict(connected_info(state.device)))
        with _step(deps, 'mirror'):
            deps.refresh_hid_mirror(deps.hid_dump_path, this_backup_path, protected)


def _target_may_move(state: Session) -> bool:
    """True for a Pro: its drive may be at another path than ``state.root_path`` until ``_ready_target`` finds it."""
    return state.device.connection_type == state.device.usbmsc


def _ready_target(state: Session, ports: SavePorts) -> bool:
    """Make sure ``state.root_path`` is the target folder; False (after a dialog) when Save must stop before the sync.

    B175 (fixed): a Pro's drive is always looked up again by its label
    (``msc_drive``, which sends no reboot while the drive is mounted), so a
    folder at the old path, such as another USB drive that took the old drive
    letter, is never the target. B18 (fixed): a Pro whose drive is gone is put
    back in MSC mode and Save syncs to the drive path that remount returns (it
    may be a new mount point). A drive that does not come back, or a local
    folder or HID mirror that is gone, cancels Save with a dialog before
    anything reaches the device.
    """
    if state.device.connection_type == state.device.usbmsc:
        with _step(ports.deps, 'find_target'):
            drive_path = ports.deps.msc_drive(connected_info(state.device))
        if drive_path is not None:
            if drive_path != state.root_path:
                console.info('duckyPad drive moved from %s to %s', state.root_path, drive_path)
            state.root_path = drive_path
            return True
        text = DRIVE_TIMEOUT_TEXT
    elif state.root_path and ports.deps.file_job(Path(state.root_path).is_dir):
        return True
    else:
        is_mirror = state.device.connection_type == state.device.hidmsg
        text = (MIRROR_GONE_TEXT if is_mirror else TARGET_GONE_TEXT).format(path=state.root_path)
    ports.dialogs.showerror('Error', text)
    ports.status.set('Save cancelled')
    return False


def _previewed(ports: SavePorts, plan: SyncPlan) -> bool:
    """F21: True when no preview is given, else its answer to what ``plan`` changes on the target."""
    preview = ports.deps.preview
    return preview is None or preview(ports.deps.file_job(partial(save_changes, plan)))


def _same_target(state: Session, ports: SavePorts) -> bool:
    """B189: a Pro's drive is still at the path Save planned for; False (after a dialog) when it is not.

    Runs after the last question and before the device copy and the sync: the questions wait for the user with no
    time limit, and the plan holds absolute paths. The drive is looked up by its label again (``msc_drive``, as
    in ``_ready_target``); another path, or no drive, stops Save before anything reaches either drive. A local
    folder and the 2020 HID mirror have no drive label and are not looked up.
    """
    if state.device.connection_type != state.device.usbmsc:
        return True
    with _step(ports.deps, 'check_target'):
        drive_path = ports.deps.msc_drive(connected_info(state.device))
    if drive_path == state.root_path:
        return True
    console.warning('duckyPad drive moved from %s to %s during Save', state.root_path, drive_path)
    ports.dialogs.showerror('Error', DRIVE_CHANGED_TEXT.format(path=state.root_path))
    ports.status.set('Save cancelled')
    return False


def show_profile(state: Session, ports: SavePorts, name: str | None) -> None:
    """F13: switch the duckyPad Save just rebooted to profile ``name``; a failure is only logged.

    Not for a local folder, or when the caller names no profile. The edits are saved by now, so a pad that does
    not come back, or answers with an error, must not turn the Save into a failure.
    """
    if name is None or state.device.connection_type not in (state.device.usbmsc, state.device.hidmsg):
        return
    ports.status.set(SHOW_PROFILE_STATUS.format(name=name))
    try:
        with _step(ports.deps, 'show_profile'):
            ports.deps.show_profile(dict(connected_info(state.device)), name)
    except (DuckypadError, OSError) as e:
        console.warning('show_profile %r: %s', name, e)


def _sync_to_target(
    state: Session, ports: SavePorts, this_backup_path: str, profile_name: str | None, *, is_push: bool
) -> None:
    deps = ports.deps
    if not _ready_target(state, ports) or (_target_may_move(state) and has_linked_profiles(state, ports)):
        return
    if not _may_write_folders(state, ports, this_backup_path, is_push=is_push):
        return
    written = state.skipped_on_load.written_over(state.root_path, deps.file_job)
    protected = state.skipped_on_load.report.protected_paths - written
    with _step(deps, 'plan'):
        plan = deps.plan_sync(state.root_path, this_backup_path, protected)
    to_copy = state.pad_copy is not None  # F8: the delete question and the preview are Deploy's
    if not to_copy and not confirm_profile_deletes(state, ports, plan):
        ports.status.set('Save cancelled')
        return
    deleting = ask_stale_key_files(state, ports, plan, protected)
    if deleting:
        protected = deps.file_job(partial(stale_key_files.release, protected, deleting, plan.device_root))
        with _step(deps, 'plan'):
            plan = deps.plan_sync(state.root_path, this_backup_path, protected)
    if not to_copy and not _previewed(ports, plan):
        ports.status.set('Save cancelled')
        return
    if not _same_target(state, ports):
        return
    disk_after = disk_guard.back_up_and_confirm(state, ports, plan, partial(back_up_device, state, ports, plan))
    if disk_after is None:
        return
    state.mark_sync_started()
    state.disk = (*state.disk, *disk_after)
    state.skipped_on_load.sync_started(plan, written, deps.file_job)
    with _step(deps, 'sync'):
        deps.apply_sync(plan, state.device, deps.progress)
    state.disk = disk_after
    state.skipped_on_load.synced(this_backup_path, deleting, renamed_dirs(plan.ops), deps.file_job)
    _reboot_device(state, ports, this_backup_path, protected)
    state.mark_saved()
    show_profile(state, ports, profile_name)
    ports.status.set('Done!')
    prune_backups(state, ports, this_backup_path)


def prune_backups(state: Session, ports: SavePorts, this_backup_path: str) -> None:
    """F10: after a successful Save, delete the old backups past the kept count; a failure is only logged.

    The new backup and the Save's target are in use: a backup opened as the local folder is kept. A Pro's drive,
    found by its label, is never a backup folder, and it is ejected by now: it is not passed (B186, fixed; Windows
    may still list it and fail a stat on it, and then nothing would be pruned).

    The errors a prune can meet on real folders are ``OSError`` and ``DuckypadError``; any other is a bug and propagates.
    """
    is_pro_drive = state.device.connection_type == state.device.usbmsc
    in_use = (this_backup_path,) if is_pro_drive else (this_backup_path, state.root_path)
    try:
        with _step(ports.deps, 'prune'):
            ports.deps.prune_backups(ports.deps.backup_path, in_use)
    except (DuckypadError, OSError) as e:
        console.exception('prune_backups: %s', e)


def save_click(
    state: Session,
    ports: SavePorts,
    steps: SaveSteps = DEFAULT_STEPS,
    profile_name: str | None = None,
    *,
    is_push: bool = False,
) -> None:
    """Save: write a new backup of the model, then make the target equal to it (see the module docstring).

    ``profile_name``, when given, is the profile the rebooted duckyPad then shows (F13).
    ``is_push``: the profiles come from another folder than the target (Deploy, ``push``).
    """
    with timed(ports.deps.clock, 'save'):
        _save(state, ports, steps, profile_name, is_push=is_push)


def _has_unsavable_profiles(state: Session, ports: SavePorts) -> bool:
    """True (after a dialog) when the model has too many profiles or a name that Save refuses."""
    return (
        has_too_many_profiles(state, ports)
        or has_long_names(state, ports)
        or has_non_ascii_names(state, ports)
        or has_untrimmed_names(state, ports)
    )


def _save(state: Session, ports: SavePorts, steps: SaveSteps, profile_name: str | None, *, is_push: bool) -> None:
    if not _target_may_move(state) and has_linked_profiles(state, ports):
        return
    if _has_unsavable_profiles(state, ports):
        return
    if not confirm_dropped_keys(state, ports):
        ports.status.set('Save cancelled')
        return
    this_backup_path = str(Path(ports.deps.backup_path) / steps.backup_dir_name(state, ports))
    if steps.save_everything(state, ports, this_backup_path, state.device) is False:
        ports.dialogs.showerror('Error', 'Backup save failed')
        return
    try:
        show_skipped_notice_once(state, ports)
        _sync_to_target(state, ports, this_backup_path, profile_name, is_push=is_push)
    except ChoiceUnansweredError:
        # D17: the UI is gone at a question whose No or OK goes on writing; raised before the sync starts.
        console.info('save_click: a choice got no answer: Save cancelled')
        ports.status.set('Save cancelled')
    except EjectTimeoutError as e:
        if not isinstance(e, EjectUnconfirmedError):  # B76: the edits stay unsaved, so Connect asks first
            state.mark_saved()  # every file was written
        ports.status.set(EJECT_TIMEOUT_STATUS)
        ports.dialogs.showwarning(EJECT_TIMEOUT_TITLE, str(e))
    except (DeviceError, MirrorUpdateError, SyncDeleteError) as e:
        ports.status.set('Save failed')
        ports.dialogs.showerror('Save failed', save_errors.save_failed_text(e))
    except (DuckypadError, OSError) as e:
        console.exception('save_click: %s', e)
        ports.status.set('Save failed')
        ports.dialogs.showerror('Save failed', save_errors.save_failed_text(e))


def import_profile(state: Session, ports: SavePorts) -> None:
    """Ask for a ``duckyPad_Profile.zip`` and append its profile to the model.

    B12 (fixed in step 7.12): a full list (``max_profile_count``) is refused
    before the file dialog, and a profile whose name clashes with one in the
    list (``profile_names.is_name_taken``) is not appended; each with a dialog.
    B120: dots and spaces at the end of its name are dropped; a name of nothing else is refused.
    B191: a name with a character New and Rename drop is refused: on macOS and Linux the zip's folder
    name reaches here as it is, and the card has no folder for it.
    """
    limit = max_profile_count(state.device.device_type)
    if len(state.profiles) >= limit:
        ports.dialogs.showerror('Error', import_full_text(limit))
        return
    ports.dialogs.showinfo('Import', 'Select a duckyPad_Profile.zip file')
    file_path = ports.dialogs.askopenfilename(title='Select a file')
    if file_path == '':
        return
    try:
        this_profile = ports.deps.import_zip(file_path, ports.deps.temp_dir_path, state.device.device_type)
    except ProfileImportError as e:
        ports.dialogs.showerror('Error', str(e))
        return
    name = trim_name(str(this_profile.name))
    if not name:
        ports.dialogs.showerror('Error', IMPORT_NO_NAME_TEXT)
        return
    if drop_invalid_characters(name) != name:
        ports.dialogs.showerror('Error', IMPORT_BAD_CHARACTER_TEXT.format(name=name))
        return
    if is_name_taken(name, [str(profile.name) for profile in state.profiles]):
        ports.dialogs.showerror('Error', IMPORT_CLASH_TEXT.format(name=name))
        return
    this_profile.name = name
    state.profiles.append(this_profile)
    ports.grid.update_profile_display()


def save_profile_to_temp_dir(
    state: Session, ports: SavePorts, dp_obj: DuckyPadDevice, steps: SaveSteps = DEFAULT_STEPS
) -> bool:
    """Export's first half: clear the temp folder and save the model there; False (after a dialog) on failure.

    B120: refuses a name that ends in a dot or a space, as Save does; Windows may not open its folder.
    """
    if has_untrimmed_names(state, ports, 'Export'):
        return False
    ports.deps.file_job(partial(shutil.rmtree, ports.deps.temp_dir_path, ignore_errors=True))
    if steps.save_everything(state, ports, ports.deps.temp_dir_path, dp_obj) is False:
        ports.dialogs.showerror('Error', 'Profile Export Failed')
        return False
    ports.status.set('Done!')
    return True
