"""A test launcher: the core as ``core.main`` runs it, with a Save whose sync waits for a file before it writes.

Run as a script with ``src`` on the path; argv[1] is the gate file. Save's
``apply_sync`` creates ``<gate>.reached``, then waits until ``<gate>`` exists
(at most 60 s) and runs the real sync. A test can so act at a known point in
the writes: send commands, close stdin, or kill the shell. Every other adapter
is the app's own, so use it on a local folder only, never with a device plugged in.
The stdlib is the cached one, without a fetch (no network in tests).
"""

import os
import sys
import time
from dataclasses import replace
from pathlib import Path

from app_data_guard import require_temp_app_data

from dpconfig.adapters import ds_stdlib
from dpconfig.adapters.progress_report import ProgressCallback
from dpconfig.adapters.shared import ext_lib_path
from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.domain.sync_plan import SyncPlan
from dpconfig.entrypoints.common import app_bootstrap, device_wiring
from dpconfig.entrypoints.core_process import core, operations, transport
from dpconfig.service_layer.app_config import AppConfig
from dpconfig.service_layer.app_state import AppState
from dpconfig.service_layer.ui_ports import SaveDeps


GATE = Path(sys.argv[1])
WAIT_S = 60


def _cached_stdlib(app: AppState) -> None:
    ds_stdlib.ensure_dpds_stdlib(ext_lib_path)
    app.session.settings.stdlib_line_list = ds_stdlib.get_latest_stdlib_lines(ext_lib_path)


def _slow_save_deps(real: operations.Adapters, ui: device_wiring.SaveUi, keep: int) -> SaveDeps:
    deps = real.save_deps(ui, keep)
    apply_sync = deps.apply_sync

    def slow(plan: SyncPlan, device: DuckyPadDevice, progress: ProgressCallback | None) -> object:
        GATE.with_name(GATE.name + '.reached').touch()
        deadline = time.monotonic() + WAIT_S
        while not GATE.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        return apply_sync(plan, device, progress)

    return replace(deps, apply_sync=slow)


require_temp_app_data()
out = transport.claim_stdout()
app_bootstrap.configure_process()
real = operations.Adapters.real(AppConfig.from_env(os.environ))
adapters = replace(real, save_deps=lambda ui, keep: _slow_save_deps(real, ui, keep), load_stdlib=_cached_stdlib)
core.serve_stdio(out, adapters)
