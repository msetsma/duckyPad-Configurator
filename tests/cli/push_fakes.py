"""Record fakes for F13 ``push``: a duckyPad that is a folder, and adapters that never reach a device.

``FakePad`` plays the scan, the Pro's drive (a folder under ``tmp_path``) or the 2020's SD dump, and
records every device call in ``calls``. ``adapters`` wires it into ``push.PushAdapters`` with the app's
own tree loader, planner, backup and file sync, so a Pro push really writes the fake drive.
"""

import shutil
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from dpconfig.adapters import check_update, device_backup, link_check, profile_store, profile_transfer
from dpconfig.adapters.progress_report import ProgressCallback
from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO, DuckyPadDevice
from dpconfig.domain.sync_plan import SyncPlan
from dpconfig.entrypoints.cli.push import PushAdapters, cached_stdlib
from dpconfig.entrypoints.common.device_wiring import ConnectUi, SaveUi
from dpconfig.service_layer import drive_wait, file_sync
from dpconfig.service_layer.ui_ports import ConnectDeps, DeviceInfo, SaveDeps
from dpconfig.service_layer.worker import run_here


__all__ = ['FakeLock', 'FakePad', 'pad_info']


def pad_info(model: int = DP_MODEL_DUCKYPAD_PRO, serial: str = 'AB12', fw: str = '3.3.5') -> dict[str, object]:
    """A scan entry; ``hid_msg`` bytes 6, 9 and 10 make the drive label ``DP24_AB12``."""
    hid_msg = [0] * 64
    hid_msg[6] = model
    hid_msg[9], hid_msg[10] = int(serial[:2], 16), int(serial[2:4], 16)
    return {'dp_model': model, 'serial': serial, 'fw_version': fw, 'hid_path': serial.encode(), 'hid_msg': hid_msg}


@dataclass(frozen=True)
class FakeLock:
    """The one-core lock: ``held_elsewhere`` plays another session holding it; records ``lock`` and ``unlock``."""

    held_elsewhere: bool
    calls: list[str]

    def try_acquire(self) -> bool:
        self.calls.append('lock')
        return not self.held_elsewhere

    def release(self) -> None:
        self.calls.append('unlock')


@dataclass(frozen=True)
class FakePad:
    """The duckyPads a scan finds and the folder that plays the card; ``calls`` records each device call.

    ``lock_calls`` records the one-core lock's calls; ``lock_held_elsewhere`` plays another session holding it.
    """

    tmp_path: Path
    card: Path
    scan: Sequence[DeviceInfo] | None = field(default_factory=lambda: [pad_info()])
    calls: list[str] = field(default_factory=list)
    lock_held_elsewhere: bool = False
    lock_calls: list[str] = field(default_factory=list)

    def _record(self, name: str) -> None:
        self.calls.append(name)

    def _scan(self) -> Sequence[DeviceInfo] | None:
        self._record('scan')
        return self.scan

    def _dump_sd(self, hid_path: bytes, dump_path: str, backup_path: str, progress: ProgressCallback | None) -> bool:
        del hid_path, backup_path, progress
        self._record('dump_sd')
        shutil.rmtree(dump_path, ignore_errors=True)
        shutil.copytree(self.card, dump_path)
        return True

    def _get_drive(self, label: str) -> str | None:
        self._record(f'get_drive:{label}')
        return str(self.card)

    def _sw_reset(self, info: Mapping[str, object], reboot_into_usb_msc_mode: int = 0) -> None:
        del info
        self._record(f'reset:{reboot_into_usb_msc_mode}')

    def _apply_sync(self, plan: SyncPlan, device: DuckyPadDevice, progress: ProgressCallback | None) -> None:
        """A Pro or a folder: the app's file copy; a 2020: only recorded (no HID)."""
        if device.connection_type == device.hidmsg:
            self._record('hid_sync')
            return
        file_sync.apply_sync(plan, device, progress)

    def connect_deps(self, ui: ConnectUi) -> ConnectDeps:
        return ConnectDeps(
            platform='win32',
            scan=self._scan,
            pick=ui.pick,
            fw_compatible=ui.fw_compatible,
            wait_for_start=lambda info, progress: self._record('wait_for_start'),
            sync_rtc=lambda hid_path: self._record('rtc'),
            sleep=lambda seconds: None,
            msc_drive=ui.msc_drive,
            dump_sd=self._dump_sd,
            progress=ui.progress,
            hid_dump_path=str(self.tmp_path / 'hid_dump'),
            backup_path=str(self.tmp_path / 'backups'),
            open_mac_linux_instruction=lambda: self._record('instructions'),
            load_tree=profile_store.load_tree,
            has_unsaved_changes=ui.has_unsaved_changes,
        )

    def save_deps(self, ui: SaveUi) -> SaveDeps:
        return SaveDeps(
            backup_path=str(self.tmp_path / 'backups'),
            hid_dump_path=str(self.tmp_path / 'hid_dump'),
            temp_dir_path=str(self.tmp_path / 'temp_dir'),
            msc_drive=ui.msc_drive,
            eject=lambda path: self._record('eject'),
            sw_reset=lambda info: self._record('reset:0'),
            linked_profiles=link_check.linked_profile_dirs,
            linked_files=link_check.linked_files,
            plan_sync=file_sync.plan_sync,
            apply_sync=self._apply_sync,
            refresh_hid_mirror=lambda dump, backup, protected: self._record('mirror'),
            progress=ui.progress,
            pump=ui.pump,
            now=datetime.now,
            write_tree=profile_store.write_profile_tree,
            backup_dir_name=profile_store.make_backup_dir_name,
            free_backup_path=device_backup.free_device_backup_path,
            back_up_tree=device_backup.back_up_device_tree,
            import_zip=profile_transfer.import_profile_zip,
            prune_backups=lambda backup_path, in_use: None,
            file_job=run_here,
            show_profile=lambda info, name: self._record(f'show_profile:{name}'),
        )

    def msc_wait(self, status: Callable[[str], object], pump: Callable[[], object]) -> drive_wait.MscWait:
        return drive_wait.MscWait(
            mountpoint=None,
            timeout_s=1,
            get_drive=self._get_drive,
            sw_reset=self._sw_reset,
            status=status,
            pump=pump,
            sleep=lambda seconds: None,
            clock=time.time,
        )

    def adapters(self) -> PushAdapters:
        return PushAdapters(
            connect_deps=self.connect_deps,
            save_deps=self.save_deps,
            msc_wait=self.msc_wait,
            fw_status=lambda info: check_update.UpdateStatus.UNKNOWN,
            load_stdlib=cached_stdlib,
            lock=lambda: FakeLock(self.lock_held_elsewhere, self.lock_calls),
        )
