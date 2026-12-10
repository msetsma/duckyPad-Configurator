"""Connect's, Save's, Import's and Export's ports with the blocking calls on a worker (steps 8.3 and 8.4, B11).

Tk-free. ``tk_gui`` wraps the ports at click time, so ``connect_ports`` and ``save_ports``
still carry the real callables. Each wrapped call blocks its flow as before and
pumps ``ports.status.update`` (``root.update``) while it waits. The drive wait
and the firmware gate are built inside the flow, so ``tk_gui`` wraps their
records there. Dialogs, the compile and the tree write stay on the Tk thread.
"""

from collections.abc import Callable
from dataclasses import replace

from dpconfig.adapters.progress_report import ProgressCallback
from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.domain.sync_plan import SyncPlan
from dpconfig.service_layer.drive_wait import MscWait
from dpconfig.service_layer.ui_ports import ConnectPorts, DeviceInfo, FwGatePorts, SavePorts
from dpconfig.service_layer.worker import JobRunner


__all__ = ['offload_connect', 'offload_drive_wait', 'offload_fw_gate', 'offload_save']


def _offloaded[**P, T](function: Callable[P, T], jobs: JobRunner, pump: Callable[[], object]) -> Callable[P, T]:
    """``function``, run through ``jobs``."""

    def call(*args: P.args, **kwargs: P.kwargs) -> T:
        return jobs.run(lambda _report: function(*args, **kwargs), pump)

    return call


def offload_connect(ports: ConnectPorts, jobs: JobRunner) -> ConnectPorts:
    """``ports`` whose scan, waits, RTC, SD dump and tree load run through ``jobs``; progress shows on the Tk thread."""
    deps, pump = ports.deps, ports.status.update

    def dump_sd(hid_path: bytes, dump_path: str, backup_path: str, progress: ProgressCallback | None) -> bool:
        return jobs.run(lambda report: deps.dump_sd(hid_path, dump_path, backup_path, report), pump, progress)

    def wait_for_start(info: DeviceInfo, progress: ProgressCallback | None) -> object:
        return jobs.run(lambda report: deps.wait_for_start(info, report), pump, progress)

    return replace(
        ports,
        deps=replace(
            deps,
            wait_for_start=wait_for_start,
            scan=_offloaded(deps.scan, jobs, pump),
            sync_rtc=_offloaded(deps.sync_rtc, jobs, pump),
            sleep=_offloaded(deps.sleep, jobs, pump),
            dump_sd=dump_sd,
            load_tree=_offloaded(deps.load_tree, jobs, pump),
        ),
    )


def offload_drive_wait(wait: MscWait, jobs: JobRunner) -> MscWait:
    """``wait`` whose drive lookup, reboot and sleep run through ``jobs``; its status and clock stay on the Tk thread.

    A lookup pumps the wait's tick, so the count moves while one lookup blocks the worker (B184).
    """

    def run_lookup(lookup: Callable[[], str | None], tick: Callable[[], object]) -> str | None:
        return jobs.run(lambda _report: lookup(), tick)

    return replace(
        wait,
        run_lookup=run_lookup,
        sw_reset=_offloaded(wait.sw_reset, jobs, wait.pump),
        sleep=_offloaded(wait.sleep, jobs, wait.pump),
    )


def offload_fw_gate(ports: FwGatePorts, jobs: JobRunner, pump: Callable[[], object]) -> FwGatePorts:
    """``ports`` whose firmware update check (a network call) runs through ``jobs``."""
    return replace(ports, fw_status=_offloaded(ports.fw_status, jobs, pump))


def offload_save(ports: SavePorts, jobs: JobRunner) -> SavePorts:
    """``ports`` whose file checks, plan, backups, sync, eject, reset, mirror refresh, profile switch and unzip run through ``jobs``."""
    deps, pump = ports.deps, ports.status.update

    def apply_sync(plan: SyncPlan, device: DuckyPadDevice, progress: ProgressCallback | None) -> object:
        return jobs.run(lambda report: deps.apply_sync(plan, device, report), pump, progress)

    def file_job[T](job: Callable[[], T], /) -> T:
        return jobs.run(lambda _report: deps.file_job(job), pump)

    return replace(
        ports,
        deps=replace(
            deps,
            linked_profiles=_offloaded(deps.linked_profiles, jobs, pump),
            linked_files=_offloaded(deps.linked_files, jobs, pump),
            plan_sync=_offloaded(deps.plan_sync, jobs, pump),
            free_backup_path=_offloaded(deps.free_backup_path, jobs, pump),
            back_up_tree=_offloaded(deps.back_up_tree, jobs, pump),
            apply_sync=apply_sync,
            eject=_offloaded(deps.eject, jobs, pump),
            sw_reset=_offloaded(deps.sw_reset, jobs, pump),
            refresh_hid_mirror=_offloaded(deps.refresh_hid_mirror, jobs, pump),
            import_zip=_offloaded(deps.import_zip, jobs, pump),
            prune_backups=_offloaded(deps.prune_backups, jobs, pump),
            file_job=file_job,
            show_profile=_offloaded(deps.show_profile, jobs, pump),
        ),
    )
