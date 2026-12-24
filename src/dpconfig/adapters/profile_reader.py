"""Read profiles from a duckyPad profile tree (the SD card layout) into the model.

Step L1c: the file readers that were methods and functions of ``duck_objs``.
``duck_objs`` keeps the model classes; this module reads ``profile_info.txt``,
each profile's ``config.txt`` and the key script files, through ``text_io``
(B54). The ``config.txt`` / ``profile_info.txt`` grammar is ``profile_codec``.
Known bugs are preserved and tagged with their docs/archive/tech-debt-fixed.md IDs.
"""

import logging
import os
from pathlib import Path

from dpconfig.adapters.console_log import console
from dpconfig.adapters.text_io import open_text_reader, read_text
from dpconfig.domain import profile_codec
from dpconfig.domain.domain_errors import ProfileLoadError
from dpconfig.domain.dp_constants import MAX_PROFILE_COUNT, profile_info_dot_txt
from dpconfig.domain.duck_objs import dp_key, dp_profile
from dpconfig.domain.profile_names import same_folder


__all__ = [
    'build_profile',
    'get_script',
    'import_profile_single',
    'listed_folders',
    'load_profile',
    'read_profile_order_file',
    'read_profile_order_skips',
]

LEGACY_PREFIX = 'profile'
NAMED_PREFIX = 'profile_'

logger = logging.getLogger(__name__)


def _key_from_config(key_config: profile_codec.KeyConfig, slot: int) -> dp_key:
    """A loaded key in key-list ``slot`` holding the config.txt lines of ``key_config``."""
    key = dp_key()
    key.index = slot + 1
    key.name = key_config.name
    key.name_line2 = key_config.name_line2
    key.color = key_config.color
    key.allow_abort = key_config.allow_abort
    key.dont_repeat = key_config.dont_repeat
    return key


def get_script(path: str | None) -> str:
    """The key script in ``path``; '' when there is no such file.

    B57 fixed: a file that exists but cannot be read raises OSError or
    ValueError (it used to read as '', and the next Save wrote that over it).
    """
    if path is None or not Path(path).exists():
        return ''
    return read_text(path)


def _key_file_names(number: int) -> tuple[str, str]:
    """The press and release script file names of key ``number``."""
    return f'key{number}.txt', f'key{number}-release.txt'


def _read_script_or_none(path: Path) -> str | None:
    """``get_script(path)``, or None (logged) when the file exists but cannot be read (B57)."""
    try:
        return get_script(str(path))
    except (OSError, ValueError) as e:
        logger.warning('load_profile: cannot read %s: %s', path, e)
        return None


def _apply_settings(profile: dp_profile, settings: profile_codec.ProfileSettings) -> None:
    profile.bg_color = settings.bg_color
    profile.kd_color = settings.kd_color
    profile.dim_unused = settings.dim_unused
    profile.is_landscape = settings.is_landscape
    profile.is_upper_re_halfstep = settings.is_upper_re_halfstep
    profile.is_lower_re_halfstep = settings.is_lower_re_halfstep


def _read_config(profile: dp_profile, path: str) -> profile_codec.ParsedConfig:
    """Load config.txt in ``path`` into ``profile``; stop at the first line that does not parse.

    B4: the lines not loaded go to ``unparsed_config_lines`` as (line
    number, text) for the load report; Save does not write them back.
    A missing file is an empty one. B172: one that cannot be read is a ``ProfileLoadError``; as an
    empty one the next Save would have written over it.
    Returns what was read; ``load_profile`` adds its keys.
    """
    profile.unparsed_config_lines = ()
    try:
        with open_text_reader(Path(path) / 'config.txt') as configfile:
            config_lines = [line.rstrip('\r\n') for line in configfile]
    except FileNotFoundError as e:
        logger.info('read_config: %s %s', path, e)
        return profile_codec.ParsedConfig()
    except (OSError, ValueError) as e:
        raise ProfileLoadError(
            f'config.txt of a profile cannot be read:\n\n{path}\n{e}\n\n'
            'Check the SD card or replace the file with the one from a backup, then try again.'
        ) from e
    parsed = profile_codec.parse_config(config_lines)
    if parsed.error is not None:
        logger.info('read_config: %s %s', path, parsed.error)
    _apply_settings(profile, parsed.settings)
    profile.unparsed_config_lines = parsed.unparsed_lines
    return parsed


def _read_key_scripts(profile: dp_profile, path: str, number: int) -> tuple[str, str] | None:
    """The press and release scripts of key ``number``; None when either file cannot be read.

    B57 fixed: the file names that failed go to ``profile.unreadable_key_files``.
    """
    press_name, release_name = _key_file_names(number)
    press = _read_script_or_none(Path(path) / press_name)
    release = _read_script_or_none(Path(path) / release_name)
    if press is None or release is None:
        failed = tuple(name for name, text in ((press_name, press), (release_name, release)) if text is None)
        profile.unreadable_key_files = (*profile.unreadable_key_files, *failed)
        return None
    return press, release


def _leave_key_out(profile: dp_profile, key_lines: tuple[profile_codec.NumberedLine, ...]) -> None:
    """B57 fixed: a key with an unreadable file stays out of the model.

    Its files are then protected by the load report and Save writes
    nothing over them; its ``config.txt`` lines are reported as lost.
    """
    profile.unparsed_config_lines = tuple(sorted((*profile.unparsed_config_lines, *key_lines)))


def load_profile(path: str) -> dp_profile:
    """The profile in folder ``path``; an empty profile when the folder name does not start with ``profile``."""
    profile = dp_profile()
    folder_name = Path(os.path.normpath(path)).name
    if not folder_name.startswith(LEGACY_PREFIX):
        console.info('invalid profile folder: %s', folder_name)
        return profile
    profile.path = path
    profile.name = folder_name.split('_', 1)[-1]
    parsed = _read_config(profile, path)
    for slot, key_config in parsed.keys.items():
        scripts = _read_key_scripts(profile, path, key_config.number)
        if scripts is None:
            _leave_key_out(profile, parsed.key_lines.get(slot, ()))
            continue
        this_key = _key_from_config(key_config, slot)
        this_key.script, this_key.script_on_release = scripts
        profile.keylist[slot] = this_key
    return profile


def _read_profile_order_lines(txt_path: str) -> list[str]:
    text = read_text(txt_path)
    # In UTF-16 of either byte order, with or without a mark, the space after a number follows a NUL.
    if '\0 ' in text:
        raise UnicodeError('The file is saved as UTF-16, not UTF-8.')
    return text.split('\n')


def read_profile_order_file(txt_path: str) -> list[tuple[int, str]]:
    """(number, name) per profile in profile_info.txt, sorted by number."""
    return profile_codec.parse_profile_order(_read_profile_order_lines(txt_path))


def read_profile_order_skips(txt_path: str) -> list[tuple[int, str]]:
    """Non-blank profile_info.txt lines the loader ignores, as (line number, text) (B4)."""
    return profile_codec.profile_order_skips(_read_profile_order_lines(txt_path))


def _sub_dirs(root_dir_path: str) -> list[str]:
    return [d.name for d in Path(root_dir_path).iterdir() if d.is_dir()]


def listed_folders(root_dir_path: str, profile_info_txt_path: str) -> list[tuple[str, str]]:
    """(profile name, folder name) of each profile in ``profile_info.txt`` that has a folder, in order.

    B118, B120: a folder under another spelling counts when the card takes both
    names for one folder (``profile_names.same_folder``), as the firmware does:
    ``Work.`` is in ``profile_Work``. A folder belongs to one profile, and the
    profile of its exact name comes first.
    """
    names = [name for _, name in read_profile_order_file(profile_info_txt_path)]
    free = {d for d in _sub_dirs(root_dir_path) if d.startswith(NAMED_PREFIX)}
    folders = {name: f'{NAMED_PREFIX}{name}' for name in names if f'{NAMED_PREFIX}{name}' in free}
    free -= set(folders.values())
    for name in names:
        folder = None if name in folders else same_folder(f'{NAMED_PREFIX}{name}', free)
        if folder is not None:
            folders[name] = folder
            free.discard(folder)
    return [(name, folders[name]) for name in names if name in folders]


def _build_profile_with_pfinfo_txt(root_dir_path: str, profile_info_txt_path: str) -> list[dp_profile]:
    profile_list = []
    for name, folder in listed_folders(root_dir_path, profile_info_txt_path):
        this_profile = load_profile(str(Path(root_dir_path) / folder))
        this_profile.name = name
        profile_list.append(this_profile)
    return profile_list


def _legacy_profile_number(folder_name: str) -> int | None:
    """The number of a legacy ``profile<N>_<name>`` folder, or None when it is not one.

    B34 fixed: a folder named exactly ``profile``, or with no valid number
    before the first ``_``, is skipped instead of raising.
    """
    prefix_len = len(LEGACY_PREFIX)
    if len(folder_name) <= prefix_len or not folder_name.startswith(LEGACY_PREFIX) or '_' not in folder_name:
        return None
    if not folder_name[prefix_len].isnumeric():
        return None
    try:
        return int(folder_name[prefix_len:].split('_')[0])
    except ValueError:
        return None


def _build_profile_without_pfinfo_txt(root_dir_path: str) -> list[dp_profile]:
    numbered = [(number, d) for d in _sub_dirs(root_dir_path) if (number := _legacy_profile_number(d)) is not None]
    my_dirs = [d for _, d in sorted(numbered, key=lambda item: item[0])]
    my_dirs = [str(Path(root_dir_path) / d) for d in my_dirs if d.startswith(LEGACY_PREFIX)]
    return [load_profile(item) for item in my_dirs[:MAX_PROFILE_COUNT]]


def build_profile(root_dir_path: str) -> list[dp_profile]:
    """Every profile under ``root_dir_path``, in ``profile_info.txt`` order or, without it, legacy folder order.

    Raises ``ProfileLoadError`` when ``profile_info.txt`` is a folder (B65) or cannot be decoded (B171, dpc-ego).
    """
    profile_info_txt_path = str(Path(root_dir_path) / profile_info_dot_txt)
    if Path(profile_info_txt_path).is_file():
        try:
            return _build_profile_with_pfinfo_txt(root_dir_path, profile_info_txt_path)
        except UnicodeError as e:
            raise ProfileLoadError(
                f'{profile_info_dot_txt} is damaged or in an unknown text encoding:\n\n{profile_info_txt_path}\n{e}\n\n'
                'Save it as UTF-8 in a text editor or replace it with the one from a backup, then try again.'
            ) from e
    if Path(profile_info_txt_path).exists():
        raise ProfileLoadError(
            f'{profile_info_dot_txt} is a folder, not a file:\n\n{profile_info_txt_path}\n\n'
            'Rename or remove that folder, then try again.'
        )
    return _build_profile_without_pfinfo_txt(root_dir_path)


def import_profile_single(root_dir_path: str) -> dp_profile:
    """The profile in folder ``root_dir_path`` (an unzipped import)."""
    return load_profile(root_dir_path)
