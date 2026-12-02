"""Import one profile from a ``.zip`` and export profiles as ``.zip`` files, without Tk.

Export writes every profile to a temporary tree first (the GUI does that with
its normal save path, Pro layout) and then zips the selected profile folders.
"""

from collections.abc import Sequence
from pathlib import Path

from dpconfig.adapters import profile_reader
from dpconfig.adapters.shared import get_profile_dir, unzip_to_own_directory, zip_directory
from dpconfig.domain.domain_errors import ProfileImportError
from dpconfig.domain.duck_objs import dp_profile


__all__ = ['import_profile_zip', 'zip_profiles']


def _unzip_profile_dir(zip_path: str, temp_dir_path: str) -> str:
    unzip_to_own_directory(zip_path, temp_dir_path)
    profile_dir = get_profile_dir(temp_dir_path)
    if profile_dir is None:
        raise ProfileImportError('Profile not found')
    return profile_dir


def import_profile_zip(zip_path: str, temp_dir_path: str) -> dp_profile:
    """Unzip ``zip_path`` into ``temp_dir_path`` and load the profile inside.

    Raises ``ProfileImportError`` with the dialog text. The caller appends the
    returned profile to its list.
    """
    try:
        profile_dir = _unzip_profile_dir(zip_path, temp_dir_path)
    except Exception as e:
        # B97
        raise ProfileImportError(f'Import Failed:\n\n{e!s}') from e
    this_profile = profile_reader.import_profile_single(profile_dir)
    if this_profile.name is None:
        raise ProfileImportError('Invalid Profile')
    return this_profile


def zip_profiles(profiles: Sequence[dp_profile], selection: Sequence[int], output_dir: str) -> None:
    """Zip each selected (already saved) profile folder to ``duckyPad_Profile_<name>.zip``.

    Indices outside ``profiles`` are skipped.
    """
    for pfidx in selection:
        if pfidx < 0 or pfidx >= len(profiles):
            continue
        this_profile = profiles[pfidx]
        full_output_path = str(Path(output_dir) / f'duckyPad_Profile_{this_profile.name}.zip')
        zip_directory(this_profile.path, full_output_path)
