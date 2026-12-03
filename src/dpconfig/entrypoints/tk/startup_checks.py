"""The stdlib fetches and the startup app update check, off the Tk thread (step 8.5, B20). Tk-free.

The window opens with the cached stdlib. ``AppState.background`` runs the startup
fetch, the header window's "Fetch Latest" and the update check, and applies their
results on the Tk thread: in ``tk_gui.repeat_func`` while no
operation runs, and in ``finish_stdlib_fetch`` for Save and Export, which wait
for a running fetch before they compile (owner decision 5).
"""

from collections.abc import Callable
from dataclasses import replace

from dpconfig.adapters import check_update, ds_stdlib
from dpconfig.entrypoints.tk.app_state import AppState
from dpconfig.service_layer.ui_ports import StatusLine


__all__ = [
    'APP_UPDATE_CHECK',
    'STDLIB_FETCH',
    'STDLIB_WAIT_STATUS',
    'fetch_latest_stdlib',
    'finish_stdlib_fetch',
    'load_stdlib',
    'start_app_update_check',
]

STDLIB_FETCH = 'stdlib-fetch'
APP_UPDATE_CHECK = 'app-update-check'
STDLIB_WAIT_STATUS = 'Fetching standard library...'


def load_stdlib(state: AppState, lib_path: str) -> None:
    """Put the cached stdlib's lines into the settings, then start the fetch of a newer one."""
    ds_stdlib.ensure_dpds_stdlib(lib_path)
    state.session.settings.stdlib_line_list = ds_stdlib.get_latest_stdlib_lines(lib_path)

    def fetch() -> ds_stdlib.stdlib_fetch_result:
        return ds_stdlib.fetch_update(lib_path, timeout_s=ds_stdlib.STARTUP_FETCH_TIMEOUT_S)

    # Whatever the result is, another instance of the app may have replaced the cache meanwhile.
    state.background.start(STDLIB_FETCH, fetch, lambda _result: _use_cache(state, lib_path))


def _use_cache(state: AppState, lib_path: str) -> None:
    """Put the cached stdlib into the settings; when it differs, the next idle tick checks the shown script again."""
    lines = ds_stdlib.get_latest_stdlib_lines(lib_path)
    if lines == state.session.settings.stdlib_line_list:
        return
    state.session.settings.stdlib_line_list = lines
    state.editor = replace(state.editor, last_listing=())


def fetch_latest_stdlib(
    state: AppState, lib_path: str, show: Callable[[ds_stdlib.stdlib_fetch_result], object]
) -> None:
    """Start the download of the latest stdlib ("Fetch Latest") and return at once.

    When it has ended, the cache goes into the settings and ``show`` gets the result, on the
    Tk thread (``OTHER_ERROR`` if the fetch raised). ``show`` may run inside Save's or Export's
    wait, so it must not open a dialog itself. It has the startup fetch's name, so
    ``finish_stdlib_fetch`` waits for both.
    """

    def fetch() -> ds_stdlib.stdlib_fetch_result:
        return ds_stdlib.fetch_update(lib_path, force_fetch=True)

    def use_fetched(result: ds_stdlib.stdlib_fetch_result | None) -> None:
        _use_cache(state, lib_path)
        show(ds_stdlib.stdlib_fetch_result.OTHER_ERROR if result is None else result)

    state.background.start(STDLIB_FETCH, fetch, use_fetched)


def finish_stdlib_fetch(state: AppState, status: StatusLine) -> None:
    """Wait for the running stdlib fetches (startup, "Fetch Latest") and use their results.

    ``status`` says so and repaints the window meanwhile, then gets its old text back:
    Save may end right after this without a text of its own (the B69 question).
    """
    if not state.background.is_running(STDLIB_FETCH):
        state.background.finish(STDLIB_FETCH, state.jobs, status.update)
        return
    shown = status.get()
    status.set(STDLIB_WAIT_STATUS)
    try:
        state.background.finish(STDLIB_FETCH, state.jobs, status.update)
    finally:
        status.set(shown)


def start_app_update_check(state: AppState, version: str, show: Callable[[check_update.UpdateStatus], object]) -> None:
    """Check for a newer app release; ``show`` gets the status later, on the Tk thread (``UNKNOWN`` if it raised)."""

    def check() -> check_update.UpdateStatus:
        return check_update.get_pc_app_update_status(version)

    def show_status(status: check_update.UpdateStatus | None) -> None:
        show(check_update.UpdateStatus.UNKNOWN if status is None else status)

    state.background.start(APP_UPDATE_CHECK, check, show_status)
