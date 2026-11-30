"""Drive the real Tk-free services the way the GUI does, in ``legacy_oracle``'s shapes.

``src/duckypad_config.py`` delegates profile load, compile, save, import and
export to ``profile_store``, ``compile_service`` and ``profile_transfer``. The
functions below repeat the GUI's thin glue around them (``select_root_folder``,
``save_everything``, ``save_profile_to_temp_dir`` + ``zip_profiles``,
``import_profile_click``) so tests can compare them with the oracle and its
goldens. Errors surface as the ``domain_errors`` the GUI turns into dialogs.
"""

import shutil
from collections.abc import Sequence

from legacy_oracle import DEFAULT_PLATFORM, ExportJob, TextPlatform
from profile_support import Implementation

import compile_service
import duck_objs
import profile_store
import profile_transfer
from hid_common import DP_MODEL_DUCKYPAD_PRO
from profile_store import SaveHooks, SaveTarget, TextFormat


__all__ = ['SERVICES', 'service_export', 'service_import', 'service_load', 'service_save', 'text_format']


def text_format(platform: TextPlatform) -> TextFormat:
    """The service-side twin of an oracle ``TextPlatform``."""
    return TextFormat(encoding=platform.encoding, newline=platform.newline)


def service_load(
    root_path: str,
    is_dir_for_dp24: bool,
    setting: duck_objs.dp_global_settings,
    platform: TextPlatform = DEFAULT_PLATFORM,
) -> list[duck_objs.dp_profile]:
    """Data part of the GUI's ``select_root_folder``."""
    loaded = profile_store.load_tree(root_path, is_dir_for_dp24=is_dir_for_dp24, text=text_format(platform))
    if loaded.user_header is not None:
        setting.user_header_line_list = loaded.user_header
    return loaded.profiles


def service_save(
    profiles: Sequence[duck_objs.dp_profile],
    save_path: str,
    device_type: int,
    setting: duck_objs.dp_global_settings,
    platform: TextPlatform = DEFAULT_PLATFORM,
) -> None:
    """The GUI's ``save_everything``: compile all keys, then write the tree."""
    compile_service.compile_all_scripts(profiles, setting)
    target = SaveTarget(save_path=save_path, device_type=device_type, text=text_format(platform))
    profile_store.write_profile_tree(profiles, setting, target, SaveHooks())


def service_export(
    profiles: Sequence[duck_objs.dp_profile],
    setting: duck_objs.dp_global_settings,
    job: ExportJob,
    platform: TextPlatform = DEFAULT_PLATFORM,
) -> None:
    """The GUI's export: save everything to the temp dir (Pro layout), then zip the selection."""
    shutil.rmtree(job.temp_dir_path, ignore_errors=True)
    service_save(profiles, job.temp_dir_path, DP_MODEL_DUCKYPAD_PRO, setting, platform)
    profile_transfer.zip_profiles(profiles, job.selection, job.output_dir)


def service_import(zip_path: str, temp_dir_path: str) -> duck_objs.dp_profile:
    """The GUI's ``import_profile_click`` minus the dialogs."""
    return profile_transfer.import_profile_zip(zip_path, temp_dir_path)


SERVICES = Implementation(load=service_load, save=service_save)
