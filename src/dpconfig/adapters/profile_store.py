"""Read and write a duckyPad profile tree (the SD card layout).

Writing mirrors the in-memory model to a folder: ``profile_info.txt``,
``user_header.txt``, and per profile ``config.txt``, ``key<N>.txt``,
``key<N>-release.txt`` and the compiled ``.dsb`` files.
Text files are UTF-8 with LF line endings on every OS (``text_io``, B54).
Scripts must be compiled first (``compile_service.compile_all_scripts``).
UI feedback goes through ``SaveHooks``; failures raise ``SaveError`` with the
text of the GUI's dialog.
"""

import errno
import logging
import os
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from dpconfig.adapters import device_backup, load_report, pad_copy_store, profile_reader
from dpconfig.adapters.disk_files import DiskFiles, read_files
from dpconfig.adapters.load_report import LoadReport, SkippedPath, SkipReason
from dpconfig.adapters.shared import delete_path, ensure_dir, last_two_levels
from dpconfig.adapters.text_io import open_text_reader, open_text_writer, write_text
from dpconfig.domain import model_fit
from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD
from dpconfig.domain.domain_errors import ProfileLoadError, SaveError
from dpconfig.domain.dp_constants import profile_info_dot_txt, user_header_dot_txt
from dpconfig.domain.duck_objs import dp_global_settings, dp_key, dp_profile
from dpconfig.domain.key_layout import dp20_keylist_to_dp24, get_appropriate_key_index
from dpconfig.domain.profile_codec import KeyConfig, ProfileSettings, format_config, format_profile_info
from dpconfig.domain.profile_names import clash_text, drop_invalid_characters, find_name_clashes, trim_name
from dpconfig.domain.script_text import is_blank_script


__all__ = [
    'LoadedTree',
    'SaveHooks',
    'SaveTarget',
    'clean_input',
    'config_text',
    'folder_model',
    'load_tree',
    'make_backup_dir_name',
    'read_user_header',
    'validate_data_objs',
    'write_profile_tree',
]

logger = logging.getLogger(__name__)

BACKUP_TIME_FORMAT = '%Y-%m-%dT%H-%M-%S'
_PRO_BACKUP_PREFIX = 'duckyPad_Pro_backup_'
_DP20_BACKUP_PREFIX = 'duckyPad_backup_'
_PAD_COPY_NAME = re.compile(r'^(pro|2020)-[0-9A-F]{8}$')
_BACKUP_NAME = re.compile(
    rf'^(?P<prefix>{_PRO_BACKUP_PREFIX}|{_DP20_BACKUP_PREFIX})\d{{4}}-\d\d-\d\dT\d\d-\d\d-\d\d'
    rf'(?P<copy>(?:_\d+)?{device_backup.DEVICE_BACKUP_SUFFIX})?$'
)

# What a tree write can raise on real input (B78). OSError: the folder exists or cannot be made, the disk is full or
# gone, a file is locked. ValueError: a name or script that is not valid UTF-8 text (UnicodeEncodeError), or a NUL in
# a path. Any other error is a bug and propagates, which also ends Save before the sync.
_WRITE_ERRORS = (OSError, ValueError)


def _ignore_status(message: str) -> None:
    del message


@dataclass(frozen=True)
class SaveHooks:
    """UI callback of a save: a status line before each file."""

    status: Callable[[str], None] = _ignore_status


@dataclass(frozen=True)
class SaveTarget:
    """Where a tree is written and for which duckyPad model (``device_model.DP_MODEL_*``).

    F8, for a pad copy: ``compiled`` False writes the sources only, with no ``.dsb`` and no compile check (the
    copy filled from a pad that may not compile; the next Save or Deploy compiles); ``header_file`` True writes
    ``user_header.txt`` also when the header is empty, so the copy's header is what Deploy writes.
    """

    save_path: str
    device_type: int
    compiled: bool = True
    header_file: bool = False


@dataclass(frozen=True)
class LoadedTree:
    """A profile tree read from disk.

    ``user_header`` is empty when the tree has no ``user_header.txt`` or it
    could not be read; an unreadable one is listed in ``report``, so the sync
    keeps it (B16 fixed). ``report`` lists what the load left out on disk
    (B4); the sync keeps those paths. ``files`` is what was on disk (dpc-267).
    """

    profiles: list[dp_profile]
    user_header: list[str]
    report: LoadReport = field(default_factory=LoadReport)
    files: DiskFiles = field(default_factory=dict)

    def require_profile_list(self, root_path: str) -> None:
        """Raise ``ProfileLoadError`` when no profile loaded because ``profile_info.txt`` is missing (dpc-3tz).

        Opened as an empty tree, a new profile named like a folder on disk would be saved over that folder.
        """
        unlisted = [item.path for item in self.report.skipped if item.reason is SkipReason.UNLISTED_PROFILE]
        info_path = Path(root_path) / profile_info_dot_txt
        if self.profiles or not unlisted or info_path.exists():
            return
        raise ProfileLoadError(
            f'{profile_info_dot_txt}, the list of profiles, is missing:\n\n{info_path}\n\n'
            'The profile folders are still there. Put the file back from a backup or an earlier Git commit, '
            'or write it in a text editor with a number and a name on each line, one line per profile folder, '
            f'such as:\n\n1 {unlisted[0][len(profile_reader.NAMED_PREFIX) :] or "Name"}\n\nThen try again.'
        )


def clean_input(str_input: str, len_limit: int | None = None, *, is_filename: bool = True) -> str:
    """Keep printable ASCII (minus filename-unsafe characters), squeeze spaces, cut and strip.

    A filename also loses the dots at its end (B120).
    """
    result = ''.join([x for x in str_input if 32 <= ord(x) <= 126])
    if is_filename:
        result = drop_invalid_characters(result)
    while '  ' in result:
        result = result.replace('  ', ' ')
    if len_limit is not None:
        result = result[:len_limit]
    return trim_name(result.strip()) if is_filename else result.strip()


def make_backup_dir_name(device_type: int, now: datetime) -> str:
    """Folder name of a timestamped backup for a ``device_type`` duckyPad."""
    prefix = _PRO_BACKUP_PREFIX if device_type == DP_MODEL_DUCKYPAD_PRO else _DP20_BACKUP_PREFIX
    return prefix + now.strftime(BACKUP_TIME_FORMAT)


def _real_name(root_path: str) -> str:
    """The folder's own name as its parent lists it: also for '.', 'x/..', a link, or the name typed in another case.

    A path that cannot be resolved keeps the name of its absolute path; one whose parent cannot be listed, its
    resolved name.
    """
    try:
        path = Path(root_path).resolve()
    except (OSError, RuntimeError, ValueError):
        return Path(root_path).absolute().name
    try:
        names = [entry.name for entry in path.parent.iterdir()]
    except OSError:
        return path.name
    same = [name for name in names if name.casefold() == path.name.casefold()]
    return path.name if path.name in names or len(same) != 1 else same[0]


def _sign_by_name(name: str) -> model_fit.FolderSign | None:
    """The model a name the app writes tells: a Save's backup (``make_backup_dir_name``), the device copy next to
    it (``device_backup.free_device_backup_path``), or a linked pad copy (``pad_copy_store``); None for any other."""
    backup = _BACKUP_NAME.match(name)
    if backup is not None:
        model = DP_MODEL_DUCKYPAD_PRO if backup.group('prefix') == _PRO_BACKUP_PREFIX else DP_MODEL_OG_DUCKYPAD
        return model_fit.FolderSign(model, by_name=True, device_copy=backup.group('copy') is not None)
    linked = _PAD_COPY_NAME.match(name)
    return None if linked is None else model_fit.FolderSign(model_fit.MODEL_TOKENS[linked.group(1)], by_name=True)


def folder_model(root_path: str) -> model_fit.FolderSign | None:
    """The model ``root_path`` says it is for (dpc-7yv): by its name, by its ``pad.json``; None when nothing says.

    ``ProfileLoadError`` when the name and ``pad.json`` disagree: the app does not guess which is right.
    """
    by_name = _sign_by_name(_real_name(root_path))
    record_path = Path(root_path) / pad_copy_store.PAD_FILE
    record = pad_copy_store.read_record(Path(root_path))
    if record is None:
        return by_name
    by_record = model_fit.MODEL_TOKENS[record.model]
    if by_name is not None and by_name.model != by_record:
        raise ProfileLoadError(
            model_fit.sign_conflict_text(root_path, (by_name.model, 'its name'), (by_record, f'its {record_path}'))
        )
    return model_fit.FolderSign(by_record, by_name=by_name is not None, record=str(record_path))


def read_user_header(path: str) -> list[str] | None:
    """The lines of ``user_header.txt`` without line endings; [] when absent, None when it cannot be read."""
    try:
        with open_text_reader(path) as f:
            return [line.rstrip('\r\n') for line in f]
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as e:
        logger.info('load_user_header: %s', e)
        return None


def _load_user_header(root_path: str, report: LoadReport) -> tuple[list[str], LoadReport]:
    """The tree's header lines, and ``report`` plus the header file when it cannot be read.

    B16 (fixed): a missing or unreadable header loads as empty instead of
    keeping the previous folder's header. An unreadable file stays on the
    device: the sync never deletes it, and the first Save names it.
    """
    lines = read_user_header(str(Path(root_path) / user_header_dot_txt))
    if lines is not None:
        return lines, report
    return [], report.with_skipped(SkippedPath(user_header_dot_txt, SkipReason.UNREADABLE))


def _place_2020_keys(profiles: Sequence[dp_profile]) -> None:
    """Move the keys of a tree read in a 2020's key numbers to their Pro slots; refuse a Pro's tree (dpc-7yv)."""
    found = model_fit.pro_key(profiles)
    if found is not None:
        raise model_fit.ProKeysError(found)
    for this_profile in profiles:
        this_profile.keylist = dp20_keylist_to_dp24(this_profile.keylist)


def load_tree(root_path: str, *, is_dir_for_dp24: bool) -> LoadedTree:
    """Load every profile and the user header under ``root_path``.

    A tree saved from a duckyPad 2020 is held in the Pro key layout in memory (``key_layout``).
    ``ProfileLoadError`` when a tree read for a 2020 has a Pro's key numbers (dpc-7yv, ``model_fit``).
    The report is taken before that conversion, on the slot numbers on disk.
    ``FileNotFoundError`` when the folder went away meanwhile, or is now the empty mount
    point of a drive that did: a file that is gone reads as one that never was, and the
    next Save would delete it on the card (B170).
    """
    device_before = Path(root_path).stat().st_dev
    files = read_files(root_path)  # before the load: an edit in between is then asked about, not missed
    profiles = profile_reader.build_profile(root_path)
    report = load_report.scan_load(root_path, profiles, is_dir_for_dp24=is_dir_for_dp24)
    user_header, report = _load_user_header(root_path, report)
    if Path(root_path).stat().st_dev != device_before:
        raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), root_path)
    if is_dir_for_dp24 is False:
        _place_2020_keys(profiles)
    return LoadedTree(profiles=profiles, user_header=user_header, report=report, files=files)


def _profile_dir(save_path: str, this_profile: dp_profile) -> str:
    return str(Path(save_path) / f'profile_{this_profile.name}')


def validate_data_objs(profiles: Sequence[dp_profile], save_path: str) -> None:
    """Point each profile at its folder under ``save_path`` and renumber its keys.

    ``dp_key.index`` is already the key's 1-based slot number (B26 fixed);
    renumbering keeps it so after any edit that moved a key.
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


def _write_profile_info(profiles: Sequence[dp_profile], target: SaveTarget) -> None:
    path = Path(target.save_path) / profile_info_dot_txt
    write_text(path, format_profile_info([str(this_profile.name) for this_profile in profiles]))


def _write_user_header(setting: dp_global_settings, target: SaveTarget) -> None:
    path = Path(target.save_path) / user_header_dot_txt
    if len(setting.user_header_line_list) or target.header_file:
        write_text(path, ''.join(line + '\n' for line in setting.user_header_line_list))
    else:
        delete_path(path)


def _key_config(this_key: dp_key, number: int) -> KeyConfig:
    return KeyConfig(
        number=number,
        name=this_key.name,
        name_line2=this_key.name_line2,
        color=this_key.color,
        allow_abort=this_key.allow_abort,
        dont_repeat=this_key.dont_repeat,
    )


def _profile_settings(this_profile: dp_profile) -> ProfileSettings:
    return ProfileSettings(
        bg_color=this_profile.bg_color,
        kd_color=this_profile.kd_color,
        dim_unused=this_profile.dim_unused,
        is_landscape=this_profile.is_landscape,
        is_upper_re_halfstep=this_profile.is_upper_re_halfstep,
        is_lower_re_halfstep=this_profile.is_lower_re_halfstep,
    )


def _key_configs(this_profile: dp_profile, device_type: int) -> list[KeyConfig]:
    """The config.txt records of the keys a ``device_type`` target gets, numbered for it, in key-list order."""
    configs = []
    for this_key in this_profile.keylist:
        if this_key is None:
            continue
        correct_index = get_appropriate_key_index(this_key.index, device_type)
        if correct_index is not None:
            configs.append(_key_config(this_key, correct_index))
    return configs


def config_text(this_profile: dp_profile, device_type: int) -> str:
    """The ``config.txt`` Save writes for ``this_profile`` on a ``device_type`` target.

    Each key's ``index`` must be its 1-based slot number, as the loader and ``validate_data_objs`` set it.
    """
    return format_config(_profile_settings(this_profile), _key_configs(this_profile, device_type))


def _write_text_lf(path: str, content: str, hooks: SaveHooks) -> None:
    # \n only: a CRLF would read back as a double \n.
    with open_text_writer(path) as key_file:
        hooks.status(f'Writing {last_two_levels(path)}...')
        key_file.write(content)


def _write_bytes(path: str, content: bytes, hooks: SaveHooks) -> None:
    with open(path, 'wb') as dsb_file:
        hooks.status(f'Writing {last_two_levels(path)}...')
        dsb_file.write(content)


def _write_key_files(this_key: dp_key, profile_path: str, correct_index: int, hooks: SaveHooks) -> str:
    """The key's script files; the press script's path."""
    this_key.path = str(Path(profile_path) / f'key{correct_index}.txt')
    this_key.path_on_release = str(Path(profile_path) / f'key{correct_index}-release.txt')
    _write_text_lf(this_key.path, this_key.script, hooks)
    if not is_blank_script(this_key.script_on_release):
        _write_text_lf(this_key.path_on_release, this_key.script_on_release, hooks)
    return this_key.path


def _write_key_bytes(this_key: dp_key, script_path: str, hooks: SaveHooks) -> None:
    """The key's ``.dsb`` files next to its press script at ``script_path``."""
    press = this_key.binary_array
    if press is None:  # write_profile_tree refuses an uncompiled key before any write (B77)
        raise SaveError(f'Save Failed:\n\nKey [{this_key.name}] is not compiled.')
    pre = str(Path(script_path).with_suffix(''))
    _write_bytes(pre + '.dsb', press, hooks)
    if this_key.binary_array_on_release is not None:
        _write_bytes(pre + '-release.dsb', this_key.binary_array_on_release, hooks)


def _write_profile(this_profile: dp_profile, target: SaveTarget, hooks: SaveHooks) -> None:
    profile_path = _profile_dir(target.save_path, this_profile)
    Path(profile_path).mkdir()
    write_text(Path(profile_path) / 'config.txt', config_text(this_profile, target.device_type))
    for this_key in this_profile.keylist:
        if this_key is None:
            continue
        correct_index = get_appropriate_key_index(this_key.index, target.device_type)
        if correct_index is not None:
            script_path = _write_key_files(this_key, profile_path, correct_index, hooks)
            if target.compiled:
                _write_key_bytes(this_key, script_path, hooks)


def _check_compiled(profiles: Sequence[dp_profile], device_type: int) -> None:
    """B77 (fixed): raise ``SaveError`` for a key the target gets that has no press bytecode."""
    for this_profile in profiles:
        for slot, this_key in enumerate(this_profile.keylist):
            if this_key is None or get_appropriate_key_index(slot + 1, device_type) is None:
                continue
            if this_key.binary_array is None:
                raise SaveError(f'Save Failed:\n\nProfile [{this_profile.name}] Key [{this_key.name}] is not compiled.')


def write_profile_tree(
    profiles: Sequence[dp_profile], setting: dp_global_settings, target: SaveTarget, hooks: SaveHooks
) -> None:
    """Write the compiled model to ``target.save_path``.

    Updates each profile's ``path`` and each key's ``index`` / ``path`` /
    ``path_on_release`` (the GUI reads them back). Raises ``SaveError`` with the
    dialog text on any of ``_WRITE_ERRORS``; files written before the failure
    stay. Profile names that clash ignoring case (B12) and keys that are not
    compiled (B77) fail before anything is written or changed.
    """
    clashes = find_name_clashes([str(this_profile.name) for this_profile in profiles])
    if clashes:
        raise SaveError(f'Save Failed:\n\n{clash_text(clashes)}')
    if target.compiled:
        _check_compiled(profiles, target.device_type)
    try:
        validate_data_objs(profiles, target.save_path)
        ensure_dir(target.save_path)
        _write_profile_info(profiles, target)
        _write_user_header(setting, target)
        for this_profile in profiles:
            _write_profile(this_profile, target, hooks)
    except _WRITE_ERRORS as e:
        raise SaveError(f'Save Failed:\n\n{e}') from e
