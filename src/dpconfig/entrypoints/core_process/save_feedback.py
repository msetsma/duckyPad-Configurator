"""Save's progress steps and its result line for the UI (F18 R9), heard from Save, never steering it.

``save_flow`` names each timed step as it starts (``SaveDeps.step_started``); the steps the UI shows are a few of
them (``STEP_OF``). The result is ``save_changes`` of the plan Save hands to ``apply_sync``, sent once the sync
returned. Neither changes an argument, a return value, an order or a question of Save.
"""

import logging
from collections.abc import Callable, Mapping
from dataclasses import replace
from functools import partial
from types import MappingProxyType

from dpconfig.adapters.progress_report import ProgressCallback
from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.domain.sync_plan import SyncPlan
from dpconfig.entrypoints.core_process.protocol import SaveResult, SaveStep, SaveStepName
from dpconfig.service_layer.save_changes import save_changes
from dpconfig.service_layer.ui_ports import SaveDeps, SavePorts


__all__ = ['STEP_OF', 'SaveFeedback', 'planned_steps']

logger = logging.getLogger(__name__)

Send = Callable[[SaveStep | SaveResult], object]

# ``save_flow``'s timed steps the UI shows. ``write_tree`` writes the new backup and ``device_backup`` copies the
# target's files; both are the backup. The other steps (find_target, plan, check_target, mirror, show_profile, prune)
# keep the step before them.
STEP_OF: Mapping[str, SaveStepName] = MappingProxyType(
    {
        'compile': SaveStepName.COMPILE,
        'write_tree': SaveStepName.BACKUP,
        'device_backup': SaveStepName.BACKUP,
        'sync': SaveStepName.WRITE,
        'eject': SaveStepName.EJECT,
        'reboot': SaveStepName.REBOOT,
    }
)

_TO_FOLDER = (SaveStepName.COMPILE, SaveStepName.BACKUP, SaveStepName.WRITE)


def planned_steps(device: DuckyPadDevice) -> tuple[SaveStepName, ...]:
    """The steps a Save that ends well runs on ``device``'s target, as ``save_flow._reboot_device`` branches."""
    if device.connection_type == device.usbmsc:
        return (*_TO_FOLDER, SaveStepName.EJECT, SaveStepName.REBOOT)
    if device.connection_type == device.hidmsg:
        return (*_TO_FOLDER, SaveStepName.REBOOT)
    return _TO_FOLDER


class SaveFeedback:
    """Sends one ``SaveStep`` per shown step and the ``SaveResult`` of one Save to ``device``'s target."""

    def __init__(self, send: Send, device: DuckyPadDevice) -> None:
        self._send = send
        self._steps = planned_steps(device)
        self._shown: SaveStepName | None = None

    def observe(self, ports: SavePorts) -> SavePorts:
        """``ports`` whose Save reports here. Wrap the offloaded ports, so these calls stay on the flow thread."""
        deps = ports.deps
        sync = partial(self._apply_sync, deps)
        return replace(ports, deps=replace(deps, step_started=self._step_started, apply_sync=sync))

    def _step_started(self, step: str, /) -> None:
        shown = STEP_OF.get(step)
        if shown is None or shown == self._shown:
            return
        self._shown = shown
        self._send(SaveStep(step=shown, steps=self._steps))

    def _apply_sync(
        self, deps: SaveDeps, plan: SyncPlan, device: DuckyPadDevice, progress: ProgressCallback | None
    ) -> object:
        """``deps.apply_sync``, then the plan's changes. A plan that cannot be read for them sends none."""
        try:
            changes = deps.file_job(partial(save_changes, plan))
        except OSError:  # the result line is lost, never the Save: the sync below reports its own errors
            logger.warning('save feedback: the changes of the plan could not be read', exc_info=True)
            changes = None
        done = deps.apply_sync(plan, device, progress)
        if changes is not None:
            self._send(
                SaveResult(added=changes.added, changed=changes.changed, removed=changes.removed, other=changes.other)
            )
        return done
