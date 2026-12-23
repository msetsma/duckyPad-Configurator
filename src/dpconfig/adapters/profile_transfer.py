"""Import one profile from a ``.zip`` and export profiles as ``.zip`` files.

Export writes every profile to a temporary tree first (the GUI does that with
its normal save path, Pro layout) and then zips the selected profile folders.
Each zip's comment names the model the profiles were made for (``model_fit.MODEL_TOKENS``),
and Import refuses a zip of the other model (dpc-7yv).
"""

import zipfile
import zlib
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import cast

from dpconfig.adapters import profile_reader
from dpconfig.adapters.shared import get_profile_dir, unzip_to_own_directory, zip_directory
from dpconfig.domain import model_fit
from dpconfig.domain.domain_errors import ProfileImportError, ProfileLoadError
from dpconfig.domain.duck_objs import dp_profile


try:
    from lzma import LZMAError
except ImportError:  # a Python built without liblzma; zipfile then refuses LZMA members with RuntimeError
    LZMAError = zipfile.BadZipFile


__all__ = ['import_profile_zip', 'zip_profile_folder', 'zip_profiles']

# What a bad zip, or a disk that refuses the unzip, can raise (B97, fixed); each has a test in test_import_bad_zip.py.
_UNZIP_ERRORS = (
    zipfile.BadZipFile,  # not a zip, truncated, wrong CRC, overlapping members
    zlib.error,  # corrupt deflate data
    LZMAError,  # corrupt LZMA data
    EOFError,  # member data ends early
    MemoryError,  # an LZMA member that declares a dictionary of up to 4 GB
    OSError,  # missing or unreadable file, corrupt bzip2 data, a member name the OS refuses
    RuntimeError,  # encrypted; NotImplementedError: unknown compression; RecursionError: very deep path
    ValueError,  # the limits and path check in shared, a name that is not UTF-8, an impossible offset
    ProfileImportError,  # no profile folder inside
)


_MARK = 'duckyPad model: '


def zip_profile_folder(source_dir_path: str, output_zip_path: str, model: int) -> None:
    """Zip one profile folder as Export does, with a comment that names ``model``, the model it is for."""
    zip_directory(source_dir_path, output_zip_path)
    token = next(name for name, value in model_fit.MODEL_TOKENS.items() if value == model)
    with zipfile.ZipFile(output_zip_path, 'a') as zipf:
        zipf.comment = f'{_MARK}{token}'.encode('ascii')


def _marked_model(zip_path: str) -> int | None:
    """The model Export named in the zip's comment; None for a zip with no such mark."""
    with zipfile.ZipFile(zip_path) as zipf:
        text = zipf.comment.decode('ascii', errors='replace').strip()
    return model_fit.MODEL_TOKENS.get(text.removeprefix(_MARK)) if text.startswith(_MARK) else None


def _unzip_profile_dir(zip_path: str, temp_dir_path: str) -> str:
    unzip_to_own_directory(zip_path, temp_dir_path)
    profile_dir = get_profile_dir(temp_dir_path)
    if profile_dir is None:
        raise ProfileImportError('Profile not found')
    return profile_dir


def import_profile_zip(zip_path: str, temp_dir_path: str, target: int) -> dp_profile:
    """Unzip ``zip_path`` into ``temp_dir_path`` and load the profile inside, for a ``target`` model.

    Raises ``ProfileImportError`` with the dialog text for any bad zip, and for a profile made
    for the other model (``model_fit.import_refusal``); another error is a bug and propagates.
    The caller appends the returned profile to its list.
    """
    try:
        profile_dir = _unzip_profile_dir(zip_path, temp_dir_path)
        made_for = _marked_model(zip_path)
    except _UNZIP_ERRORS as e:
        raise ProfileImportError(f'Import Failed:\n\n{e!s}') from e
    try:
        this_profile = profile_reader.import_profile_single(profile_dir)
    except ProfileLoadError as e:
        raise ProfileImportError(f'Import Failed:\n\n{e!s}') from e
    if this_profile.name is None:
        raise ProfileImportError('Invalid Profile')
    refusal = model_fit.import_refusal(this_profile, made_for, target)
    if refusal is not None:
        raise ProfileImportError(refusal)
    return this_profile


def zip_profiles(
    profiles: Sequence[dp_profile],
    selection: Sequence[int],
    output_dir: str,
    zip_folder: Callable[[str, str], object] = zip_directory,
) -> None:
    """Zip each selected (already saved) profile folder to ``duckyPad_Profile_<name>.zip``.

    Indices outside ``profiles`` are skipped. ``zip_folder`` gets only paths, so it can run on a worker (B11).
    """
    for pfidx in selection:
        if pfidx < 0 or pfidx >= len(profiles):
            continue
        this_profile = profiles[pfidx]
        full_output_path = str(Path(output_dir) / f'duckyPad_Profile_{this_profile.name}.zip')
        zip_folder(cast('str', this_profile.path), full_output_path)
