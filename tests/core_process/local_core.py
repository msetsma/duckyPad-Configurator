"""A test launcher: the core as ``core.main`` runs it, with the cached stdlib and no fetch (no network in tests).

Run as a script with ``src`` on the path. Every other adapter is the app's own, so
use it on a local folder only, never with a device plugged in.
"""

import os
from dataclasses import replace

from app_data_guard import require_temp_app_data

from dpconfig.adapters import ds_stdlib
from dpconfig.adapters.shared import ext_lib_path
from dpconfig.entrypoints.common import app_bootstrap
from dpconfig.entrypoints.core_process import core, operations, transport
from dpconfig.service_layer.app_config import AppConfig
from dpconfig.service_layer.app_state import AppState


def _cached_stdlib(app: AppState) -> None:
    ds_stdlib.ensure_dpds_stdlib(ext_lib_path)
    app.session.settings.stdlib_line_list = ds_stdlib.get_latest_stdlib_lines(ext_lib_path)


require_temp_app_data()
out = transport.claim_stdout()
app_bootstrap.configure_process()
adapters = replace(operations.Adapters.real(AppConfig.from_env(os.environ)), load_stdlib=_cached_stdlib)
core.serve_stdio(out, adapters)
