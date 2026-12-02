"""Connect's and Save's ports with the blocking file and device calls on a worker (step 8.3, B11). Tk-free.

``tk_gui`` wraps the ports at click time, so ``connect_ports`` and ``save_ports``
still carry the real callables. Each wrapped call blocks its flow as before and
pumps ``ports.status.update`` (``root.update``) while it waits. Dialogs, the
compile, the tree write, the scan, the RTC, the reset, the eject and the drive
wait stay on the Tk thread.
"""

from collections.abc import Callable
from dataclasses import replace

from dpconfig.adapters.progress_report import ProgressCallback
from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.domain.sync_plan import SyncPlan
from dpconfig.service_layer.ui_ports import ConnectPorts, SavePorts
from dpconfig.service_layer.worker import JobRunner


__all__ = ['offload_connect', 'offload_save']


def _offloaded[**P, T](function: Callable[P, T], jobs: JobRunner, pump: Callable[[], object]) -> Callable[P, T]:
    """``function``, run through ``jobs``."""

    def call(*args: P.args, **kwargs: P.kwargs) -> T:
        return jobs.run(lambda _report: function(*args, **kwargs), pump)

    return call


def offload_connect(ports: ConnectPorts, jobs: JobRunner) -> ConnectPorts:
    """``ports`` whose SD dump and tree load run through ``jobs``; the dump's progress is shown on the Tk thread."""
    deps, pump = ports.deps, ports.status.update

    def dump_sd(hid_path: bytes, dump_path: str, backup_path: str, progress: ProgressCallback | None) -> bool:
        return jobs.run(lambda report: deps.dump_sd(hid_path, dump_path, backup_path, report), pump, progress)

    return replace(ports, deps=replace(deps, dump_sd=dump_sd, load_tree=_offloaded(deps.load_tree, jobs, pump)))


def offload_save(ports: SavePorts, jobs: JobRunner) -> SavePorts:
    """``ports`` whose link check, sync plan, device backup, sync and mirror refresh run through ``jobs``."""
    deps, pump = ports.deps, ports.status.update

    def apply_sync(plan: SyncPlan, device: DuckyPadDevice, progress: ProgressCallback | None) -> object:
        return jobs.run(lambda report: deps.apply_sync(plan, device, report), pump, progress)

    return replace(
        ports,
        deps=replace(
            deps,
            linked_profiles=_offloaded(deps.linked_profiles, jobs, pump),
            plan_sync=_offloaded(deps.plan_sync, jobs, pump),
            back_up_tree=_offloaded(deps.back_up_tree, jobs, pump),
            apply_sync=apply_sync,
            refresh_hid_mirror=_offloaded(deps.refresh_hid_mirror, jobs, pump),
        ),
    )
