"""Read and write a duckyPad profile tree (the SD card layout), without Tk.

Writing mirrors the in-memory model to a folder: ``profile_info.txt``,
``user_header.txt``, and per profile ``config.txt``, ``key<N>.txt``,
``key<N>-release.txt`` and the compiled ``.dsb`` files (docs/data-model.md).
Scripts must be compiled first (``compile_service.compile_all_scripts``).
UI feedback goes through ``SaveHooks``; failures raise ``SaveError`` with the
text of the GUI's dialog. Known bugs are preserved and tagged with their
docs/tech-debt.md IDs.
"""

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import IO

import duck_objs
from domain_errors import SaveError
from duck_objs import dp_global_settings, dp_key, dp_profile
from hid_common import DP_MODEL_DUCKYPAD_PRO
from key_layout import dp20_keylist_to_dp24, get_appropriate_key_index
from shared import delete_path, ensure_dir, last_two_levels, profile_info_dot_txt, user_header_dot_txt


__all__ = [
    'INVALID_FILENAME_CHARACTERS',
    'NATIVE_TEXT',
    'LoadedTree',
    'SaveHooks',
    'SaveTarget',
    'TextFormat',
    'clean_input',
    'load_tree',
    'make_backup_dir_name',
    'read_user_header',
    'validate_data_objs',
    'write_profile_tree',
]

logger = logging.getLogger(__name__)

INVALID_FILENAME_CHARACTERS = frozenset({'<', '>', ':', '"', '/', '\\', '|', '?', '*'})
BACKUP_TIME_FORMAT = '%Y-%m-%dT%H-%M-%S'


@dataclass(frozen=True)
class TextFormat:
    """Encoding and newline for the files the app reads/writes with platform defaults.

    ``None`` means whatever ``open()`` picks on this machine, which is what the
    app has always done for ``profile_info.txt`` and ``user_header.txt``.
    """

    encoding: str | None = None
    newline: str | None = None


NATIVE_TEXT = TextFormat()


def _ignore_status(message: str) -> None:
    del message


def _no_pause() -> None:
    return


@dataclass(frozen=True)
class SaveHooks:
    """UI callbacks of a save: a status line before each file, a pause after each profile folder."""

    status: Callable[[str], None] = _ignore_status
    after_mkdir: Callable[[], None] = _no_pause


@dataclass(frozen=True)
class SaveTarget:
    """Where a tree is written and for which duckyPad model (``hid_common.DP_MODEL_*``)."""

    save_path: str
    device_type: int
    text: TextFormat = field(default=NATIVE_TEXT)


@dataclass(frozen=True)
class LoadedTree:
    """A profile tree read from disk.

    ``user_header`` is None when ``user_header.txt`` could not be read; the
    caller then keeps its current header (B16).
    """

    profiles: list[dp_profile]
    user_header: list[str] | None


# ---------------------------------------------------------------- names


def clean_input(str_input: str, len_limit: int | None = None, *, is_filename: bool = True) -> str:
    """Keep printable ASCII (minus filename-unsafe characters), squeeze spaces, cut and strip."""
    result = ''.join([x for x in str_input if 32 <= ord(x) <= 126 and x not in INVALID_FILENAME_CHARACTERS])
    if is_filename is False:
        result = ''.join([x for x in str_input if 32 <= ord(x) <= 126])
    while '  ' in result:
        result = result.replace('  ', ' ')
    if len_limit is not None:
        result = result[:len_limit]
    return result.strip()


def make_backup_dir_name(device_type: int, now: datetime) -> str:
    """Folder name of a timestamped backup for a ``device_type`` duckyPad."""
    prefix = 'duckyPad_Pro_backup_' if device_type == DP_MODEL_DUCKYPAD_PRO else 'duckyPad_backup_'
    return prefix + now.strftime(BACKUP_TIME_FORMAT)


# ---------------------------------------------------------------- loading


def read_user_header(path: str, text: TextFormat = NATIVE_TEXT) -> list[str] | None:
    """The lines of ``user_header.txt`` without line endings, or None if it cannot be read."""
    try:
        with open(path, encoding=text.encoding) as f:
            return [line.rstrip('\r\n') for line in f]
    except (OSError, ValueError) as e:
        # B16: a missing or unreadable header keeps the previous one.
        logger.info('load_user_header: %s', e)
        return None


def load_tree(root_path: str, *, is_dir_for_dp24: bool, text: TextFormat = NATIVE_TEXT) -> LoadedTree:
    """Load every profile and the user header under ``root_path``.

    A tree saved from a duckyPad 2020 is converted to the Pro key layout.
    """
    profiles = duck_objs.build_profile(root_path)
    user_header = read_user_header(str(Path(root_path) / user_header_dot_txt), text)
    if is_dir_for_dp24 is False:
        # The freshly built profiles are owned here; their key lists are replaced.
        for this_profile in profiles:
            this_profile.keylist = dp20_keylist_to_dp24(this_profile.keylist)
    return LoadedTree(profiles=profiles, user_header=user_header)


# ---------------------------------------------------------------- saving


def _profile_dir(save_path: str, this_profile: dp_profile) -> str:
    return str(Path(save_path) / f'profile_{this_profile.name}')


def validate_data_objs(profiles: Sequence[dp_profile], save_path: str) -> None:
    """Point each profile at its folder under ``save_path`` and renumber its keys.

    B26: ``dp_key.index`` becomes 1-based here (it is 0-based after loading).
    """
    for this_profile in profiles:
        this_profile.path = _profile_dir(save_path, this_profile)
        for key_index, this_key in enumerate(this_profile.keylist):
            if this_key is None:
                continue
            if this_key.script is None:
                this_key.script = ''
            if this_key.script_on_release is None:
                this_key.script_on_release = ''
            this_key.index = key_index + 1


def _fmt_rgb(color: Sequence[int]) -> str:
    red, green, blue = color
    return f'{int(red)} {int(green)} {int(blue)}'


def _write_profile_info(profiles: Sequence[dp_profile], target: SaveTarget) -> None:
    path = Path(target.save_path) / profile_info_dot_txt
    with open(path, 'w', encoding=target.text.encoding, newline=target.text.newline) as pf_info_file:
        # B3: written 1-based, so the 64th profile is "64", which the loader drops.
        pf_info_file.writelines(f'{index + 1} {this_profile.name}\n' for index, this_profile in enumerate(profiles))


def _write_user_header(setting: dp_global_settings, target: SaveTarget) -> None:
    path = Path(target.save_path) / user_header_dot_txt
    if len(setting.user_header_line_list):
        with open(path, 'w', encoding=target.text.encoding, newline=target.text.newline) as user_header_file:
            user_header_file.writelines(line + '\n' for line in setting.user_header_line_list)
    else:
        delete_path(path)


def _config_key_lines(this_profile: dp_profile, device_type: int) -> str:
    out = ''
    for this_key in this_profile.keylist:
        if this_key is None:
            continue
        correct_index = get_appropriate_key_index(this_key.index, device_type)
        if correct_index is None:
            continue
        out += f'z{correct_index} {this_key.name}\n'
        # B50: x<N> is written for a 2020 target too.
        if this_key.name_line2 is not None and len(this_key.name_line2) > 0:
            out += f'x{correct_index} {this_key.name_line2}\n'
        if this_key.allow_abort:
            out += f'ab {correct_index}\n'
        if this_key.dont_repeat:
            out += f'dr {correct_index}\n'
    return out


def _config_profile_lines(this_profile: dp_profile) -> str:
    out = f'BG_COLOR {_fmt_rgb(this_profile.bg_color)}\n'
    if this_profile.kd_color is not None:
        out += f'KEYDOWN_COLOR {_fmt_rgb(this_profile.kd_color)}\n'
    if this_profile.dim_unused is False:
        out += 'DIM_UNUSED_KEYS 0\n'
    if this_profile.is_landscape:
        out += 'IS_LANDSCAPE 1\n'
    if this_profile.is_upper_re_halfstep:
        out += 'UPPER_HS 1\n'
    if this_profile.is_lower_re_halfstep:
        out += 'LOWER_HS 1\n'
    return out


def _write_text_lf(path: str, content: str, hooks: SaveHooks) -> None:
    # newline='' is important: it writes \n only, otherwise it reads back as double \n.
    with open(path, 'w', encoding='utf8', newline='') as key_file:
        hooks.status(f'Writing {last_two_levels(path)}...')
        key_file.write(content)


def _write_bytes(path: str, content: bytes | None, hooks: SaveHooks) -> None:
    with open(path, 'wb') as dsb_file:
        hooks.status(f'Writing {last_two_levels(path)}...')
        if content is None:
            # Not reachable after compile_all_scripts; the same error write(None) gave.
            raise TypeError("a bytes-like object is required, not 'NoneType'")
        dsb_file.write(content)


def _write_key_files(this_key: dp_key, profile_path: str, correct_index: int, hooks: SaveHooks) -> None:
    this_key.path = str(Path(profile_path) / f'key{correct_index}.txt')
    this_key.path_on_release = str(Path(profile_path) / f'key{correct_index}-release.txt')
    _write_text_lf(this_key.path, this_key.script, hooks)
    if len(this_key.script_on_release) > 0:
        _write_text_lf(this_key.path_on_release, this_key.script_on_release, hooks)
    # key<N>.txt -> key<N>.dsb and key<N>-release.dsb
    pre = str(Path(this_key.path).with_suffix(''))
    _write_bytes(pre + '.dsb', this_key.binary_array, hooks)
    if this_key.binary_array_on_release is not None:
        _write_bytes(pre + '-release.dsb', this_key.binary_array_on_release, hooks)


def _write_key_files_and_colors(
    this_profile: dp_profile, profile_path: str, config_file: IO[str], target: SaveTarget, hooks: SaveHooks
) -> None:
    for this_key in this_profile.keylist:
        if this_key is None:
            continue
        correct_index = get_appropriate_key_index(this_key.index, target.device_type)
        if correct_index is None:
            continue
        _write_key_files(this_key, profile_path, correct_index, hooks)
        if this_key.color is not None:
            config_file.write(f'SWCOLOR_{correct_index} {_fmt_rgb(this_key.color)}\n')


def _write_profile(this_profile: dp_profile, target: SaveTarget, hooks: SaveHooks) -> None:
    # The folder validate_data_objs stored in this_profile.path.
    profile_path = _profile_dir(target.save_path, this_profile)
    # B12: a duplicate profile name fails here, after profile_info.txt is written.
    Path(profile_path).mkdir()
    hooks.after_mkdir()
    # B22: the GUI left config.txt open on errors; here it is always closed. The
    # write order (key lines, profile lines, then SWCOLOR_ lines) is unchanged.
    with open(Path(profile_path) / 'config.txt', 'w', encoding='utf8', newline='') as config_file:
        config_file.write(_config_key_lines(this_profile, target.device_type))
        config_file.write(_config_profile_lines(this_profile))
        _write_key_files_and_colors(this_profile, profile_path, config_file, target, hooks)


def write_profile_tree(
    profiles: Sequence[dp_profile], setting: dp_global_settings, target: SaveTarget, hooks: SaveHooks
) -> None:
    """Write the compiled model to ``target.save_path``.

    Updates each profile's ``path`` and each key's ``index`` / ``path`` /
    ``path_on_release`` (the GUI reads them back). Raises ``SaveError`` with the
    dialog text on any failure; files written before the failure stay.
    """
    try:
        validate_data_objs(profiles, target.save_path)
        ensure_dir(target.save_path)
        _write_profile_info(profiles, target)
        _write_user_header(setting, target)
        for this_profile in profiles:
            _write_profile(this_profile, target, hooks)
    except Exception as e:
        # The GUI reported any exception here as a failed save.
        raise SaveError(f'Save Failed:\n\n{e}') from e
