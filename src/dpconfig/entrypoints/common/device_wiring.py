"""The device, sync and file adapters behind Connect, Save, Export and the drive wait, for any UI.

Taken from ``tk_gui`` (F2 preparation slice 3). It is the composition of the
adapters with the service layer's ports, and needs ``dpconfig.adapters.shared``,
so it cannot be in the service layer. What only a UI can do comes in as
arguments or in ``ConnectUi`` / ``SaveUi``. The records carry the raw calls; the
UI puts the blocking ones on its worker with ``offload``.
"""

import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from functools import partial

from dpconfig.adapters import (
    backup_retention,
    device_backup,
    dp20_dumpsd,
    hid_find,
    hid_op,
    link_check,
    profile_store,
    profile_transfer,
)
from dpconfig.adapters.hid_common import duckypad_sync_rtc
from dpconfig.adapters.progress_report import ProgressCallback
from dpconfig.adapters.shared import (
    backup_path,
    delete_path,
    hid_dump_path,
    open_directory_in_file_browser,
    temp_dir_path,
    zip_directory,
)
from dpconfig.service_layer import drive_wait, export_flow, file_sync
from dpconfig.service_layer.app_config import AppConfig
from dpconfig.service_layer.ui_ports import ConnectDeps, DeviceInfo, SaveDeps
from dpconfig.service_layer.worker import run_here


__all__ = ['ConnectUi', 'SaveUi', 'connect_deps', 'export_deps', 'msc_wait', 'save_deps']


@dataclass(frozen=True)
class ConnectUi:
    """What Connect calls in the UI besides its dialogs, status line and grid (``ConnectDeps`` documents the fields)."""

    pick: Callable[[Sequence[DeviceInfo]], int]
    fw_compatible: Callable[[DeviceInfo], bool]
    msc_drive: Callable[[DeviceInfo], str | None]
    progress: ProgressCallback
    open_mac_linux_instruction: Callable[[], object]
    has_unsaved_changes: Callable[[], bool]


@dataclass(frozen=True)
class SaveUi:
    """What Save calls in the UI besides its dialogs, status line and grid (``SaveDeps`` documents the fields)."""

    msc_drive: Callable[[DeviceInfo], str | None]
    progress: ProgressCallback
    pump: Callable[[], object]


def connect_deps(ui: ConnectUi) -> ConnectDeps:
    """Connect's device layer, tree loader and folders, with the UI's own calls."""
    return ConnectDeps(
        platform=sys.platform,
        scan=hid_op.scan_duckypads,
        pick=ui.pick,
        fw_compatible=ui.fw_compatible,
        wait_for_start=hid_find.wait_for_start,
        sync_rtc=duckypad_sync_rtc,
        sleep=time.sleep,
        msc_drive=ui.msc_drive,
        dump_sd=dp20_dumpsd.dump_sd,
        progress=ui.progress,
        hid_dump_path=hid_dump_path,
        backup_path=backup_path,
        open_mac_linux_instruction=ui.open_mac_linux_instruction,
        load_tree=profile_store.load_tree,
        has_unsaved_changes=ui.has_unsaved_changes,
    )


def save_deps(ui: SaveUi, config: AppConfig) -> SaveDeps:
    """Save's, import's and export's folders, device layer, sync and storage, with the UI's own calls.

    ``config.backup_keep`` is how many model backups Save keeps (F10).
    """
    return SaveDeps(
        backup_path=backup_path,
        hid_dump_path=hid_dump_path,
        temp_dir_path=temp_dir_path,
        msc_drive=ui.msc_drive,
        eject=hid_op.eject_drive,
        sw_reset=hid_op.duckypad_hid_sw_reset,
        linked_profiles=link_check.linked_profile_dirs,
        linked_files=link_check.linked_files,
        plan_sync=file_sync.plan_sync,
        apply_sync=file_sync.apply_sync,
        refresh_hid_mirror=partial(file_sync.refresh_hid_mirror, delete_path=delete_path),
        progress=ui.progress,
        pump=ui.pump,
        now=datetime.now,
        write_tree=profile_store.write_profile_tree,
        backup_dir_name=profile_store.make_backup_dir_name,
        free_backup_path=device_backup.free_device_backup_path,
        back_up_tree=device_backup.back_up_device_tree,
        import_zip=profile_transfer.import_profile_zip,
        prune_backups=partial(backup_retention.prune_backups, keep=config.backup_keep),
        file_job=run_here,
        show_profile=hid_op.show_profile,
    )


def export_deps(ask_yesno: Callable[[str, str], bool]) -> export_flow.ExportDeps:
    """What Export calls after the temp save: the zips, the UI's Yes/No question and the file browser."""
    return export_flow.ExportDeps(
        zip_profiles=profile_transfer.zip_profiles,
        zip_directory=zip_directory,
        ask_yesno=ask_yesno,
        open_folder=open_directory_in_file_browser,
    )


def msc_wait(config: AppConfig, status: Callable[[str], object], pump: Callable[[], object]) -> drive_wait.MscWait:
    """What the wait for the Pro's USB drive calls; ``status`` shows a line, ``pump`` lets the UI redraw."""
    return drive_wait.MscWait(
        mountpoint=config.msc_mountpoint,
        timeout_s=config.msc_timeout_s,
        get_drive=hid_op.get_duckypad_drive,
        sw_reset=hid_op.duckypad_hid_sw_reset,
        status=status,
        pump=pump,
        sleep=time.sleep,
        clock=time.monotonic,
    )
