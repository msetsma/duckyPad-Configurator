"""Export after the user picked profiles and a folder (F2 preparation slice 3)."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import partial

from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.domain.duck_objs import dp_profile
from dpconfig.service_layer import save_flow, startup_checks
from dpconfig.service_layer.app_state import AppState
from dpconfig.service_layer.ui_ports import SavePorts


__all__ = ['EXPORTED_TEXT', 'EXPORTED_TITLE', 'ExportDeps', 'save_and_zip']

EXPORTED_TITLE = 'Info'
EXPORTED_TEXT = 'Export Complete!\n\nFeel Free to Share Them!\n\nSee the Files?'


@dataclass(frozen=True)
class ExportDeps:
    """What Export calls besides the save ports.

    ``zip_profiles(profiles, selection, output_dir, zip_folder)`` zips each selected profile folder of the temp save;
    ``zip_directory(source, zip_path, model)`` zips one and marks it with the model it is for (dpc-7yv);
    ``ask_yesno(title, text)`` is the last question; ``open_folder`` shows a folder in the file browser.
    """

    zip_profiles: Callable[[Sequence[dp_profile], Sequence[int], str, Callable[[str, str], object]], object]
    zip_directory: Callable[[str, str, int], object]
    ask_yesno: Callable[[str, str], bool]
    open_folder: Callable[[str], object]


def save_and_zip(
    state: AppState, ports: SavePorts, deps: ExportDeps, selected_profiles: Sequence[int], zip_output_dir: str
) -> None:
    """Save every profile to the temp folder, zip the selected ones into ``zip_output_dir``, offer to show them.

    The zips are made by ``ports.deps.file_job``, so on the worker when ``offload`` wrapped the ports (B11).
    Each is marked with the open profiles' model, so Import refuses it on the other model (dpc-7yv).
    """
    model = state.session.device.device_type

    def zip_folder(source: str, zip_path: str) -> None:
        ports.deps.file_job(partial(deps.zip_directory, source, zip_path, model))

    startup_checks.finish_stdlib_fetch(state, ports.status)
    temp_dp = DuckyPadDevice()
    temp_dp.device_type = temp_dp.dp24
    if save_flow.save_profile_to_temp_dir(state.session, ports, temp_dp):
        deps.zip_profiles(state.session.profiles, selected_profiles, zip_output_dir, zip_folder)
        if deps.ask_yesno(EXPORTED_TITLE, EXPORTED_TEXT):
            deps.open_folder(zip_output_dir)
