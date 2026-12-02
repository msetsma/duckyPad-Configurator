"""The state as the GUI builds it at startup: a ``Session`` for Connect and Save, an ``AppState`` for the UI flows.

Moved from the retired ``gui_glue_extract`` in step 7.7; split in two with ``AppState`` in step L4b.
"""

from dpconfig.domain import duck_objs
from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.entrypoints.tk.app_state import AppState
from dpconfig.service_layer import load_notice
from dpconfig.service_layer.session import Session


__all__ = ['make_app_state', 'make_session']


def make_session(
    *,
    device: DuckyPadDevice | None = None,
    settings: duck_objs.dp_global_settings | None = None,
    profiles: list[duck_objs.dp_profile] | None = None,
    root_path: str = '',
    skipped_on_load: load_notice.SkippedOnLoad | None = None,
) -> Session:
    """A ``Session`` as the GUI creates it at startup, with the given fields replaced."""
    return Session(
        device=device if device is not None else DuckyPadDevice(),
        settings=settings if settings is not None else duck_objs.dp_global_settings([], []),
        profiles=profiles if profiles is not None else [],
        root_path=root_path,
        skipped_on_load=skipped_on_load if skipped_on_load is not None else load_notice.SkippedOnLoad(),
    )


def make_app_state(
    *,
    device: DuckyPadDevice | None = None,
    settings: duck_objs.dp_global_settings | None = None,
    profiles: list[duck_objs.dp_profile] | None = None,
) -> AppState:
    """An ``AppState`` as the GUI creates it at startup, with the given session fields replaced."""
    return AppState(session=make_session(device=device, settings=settings, profiles=profiles))
