"""``AppState`` as the GUI builds it at startup, for the flow tests (``connect_flow``, ``save_flow``).

Moved from the retired ``gui_glue_extract`` in step 7.7.
"""

from app_state import AppState
from dpconfig.domain import duck_objs
from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.service_layer import load_notice


__all__ = ['make_app_state']


def make_app_state(
    *,
    device: DuckyPadDevice | None = None,
    settings: duck_objs.dp_global_settings | None = None,
    profiles: list[duck_objs.dp_profile] | None = None,
    root_path: str = '',
    skipped_on_load: load_notice.SkippedOnLoad | None = None,
) -> AppState:
    """An ``AppState`` as the GUI creates it at startup, with the given fields replaced."""
    return AppState(
        device=device if device is not None else DuckyPadDevice(),
        settings=settings if settings is not None else duck_objs.dp_global_settings([], []),
        profiles=profiles if profiles is not None else [],
        root_path=root_path,
        skipped_on_load=skipped_on_load if skipped_on_load is not None else load_notice.SkippedOnLoad(),
    )
