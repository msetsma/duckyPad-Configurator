"""What the MCP server's tools do, without the MCP SDK (F4).

Owner decision 2026-12-04: the server never talks to a device. No HID, no
writes to the duckyPad's USB drive, no reset or reboot. It compiles scripts
and reads and writes profile trees in local folders under the root folder the
user names when starting the server.

Writes follow Save's rules and never delete a file:

- A key's script is compiled exactly as Save compiles it (``compile_service``,
  with the tree's ``user_header.txt`` and the app's cached stdlib); a script that
  does not compile is not written. The ``.txt`` and ``.dsb`` files go together.
- Text files are UTF-8 with LF (``text_io``, B54); ``config.txt`` is written by
  ``profile_store.config_text``, the writer Save uses, and only when it changes.
- ``config.txt`` is rewritten only when the load read every line of it and the
  model writes back what is on disk (no lost lines, B4); otherwise the tool refuses.
- ``profile_info.txt`` is only appended to, so no line of it is lost.
- Names follow the app's rules (``profile_store.clean_input``, ``profile_names``,
  ``profile_limit``); a name the app would change is refused, not changed.
- A folder that looks like a mounted duckyPad drive (a ``DP<model>_<serial>``
  label, as ``drive_wait.msc_disk_label`` makes it, or ``DUCKYPAD_MS_MOUNTPOINT``),
  or one inside the app's data folder (backups, the 2020 mirror), is never written.

Reads and writes stay under the root also through symlinks (owner request 2026-12-04):

- Every tree folder and every file the server opens is resolved to its real path and must be inside the
  root (``_inside_root``); a link whose target is inside the root is followed, as on the write side.
- ``profile_store.load_tree`` opens whatever the tree names, links included, and the GUI relies on that, so
  the server looks first (``_escaping_links``, the entries the load touches) and every tool that loads a tree
  refuses one that holds a link out of the root, naming each link.

Every refusal raises ``RefusedError`` with the text the agent reads.
"""

import os
import re
import tempfile
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from dpconfig.adapters import ds_stdlib, profile_store, volume_label
from dpconfig.adapters.load_report import SkipReason
from dpconfig.adapters.profile_store import LoadedTree, clean_input, config_text
from dpconfig.adapters.text_io import read_text, write_text
from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD
from dpconfig.domain.domain_errors import CompileError, ProfileLoadError
from dpconfig.domain.dp_constants import (
    KEY_NAME_MAX_CHAR_PER_LINE,
    MAX_PROFILE_NAME_LEN,
    profile_info_dot_txt,
    user_header_dot_txt,
)
from dpconfig.domain.duck_objs import dp_global_settings, dp_key, dp_profile
from dpconfig.domain.key_layout import DP20_TO_DP24_LOOKUP_0IDX, get_appropriate_key_index
from dpconfig.domain.key_slots import SLOT_ORDER
from dpconfig.domain.profile_codec import Rgb, format_config, parse_config, parse_profile_order
from dpconfig.domain.profile_limit import max_profile_count
from dpconfig.domain.profile_names import is_name_taken, name_key
from dpconfig.domain.script_text import is_blank_script
from dpconfig.entrypoints.mcp_server import keywords
from dpconfig.service_layer import compile_service
from dpconfig.service_layer.app_config import ENV_MSC_MOUNTPOINT
from dpconfig.service_layer.ui_text import rgb_to_hex


__all__ = [
    'MODELS',
    'KeyEdit',
    'Model',
    'ProfileEdit',
    'RefusedError',
    'Target',
    'Workspace',
    'check_script',
    'create_profile',
    'device_drive_name',
    'list_profiles',
    'read_profile',
    'write_key',
    'write_profile_config',
]

Model = Literal['pro', '2020']
MODELS: dict[str, int] = {'pro': DP_MODEL_DUCKYPAD_PRO, '2020': DP_MODEL_OG_DUCKYPAD}
CONFIG_FILE = 'config.txt'
PROFILE_PREFIX = 'profile_'
# The label drive_wait.msc_disk_label gives the Pro's drive: DP<model>_<serial, 4 hex digits>.
_DRIVE_LABEL = re.compile(r'DP\d+_[0-9A-F]{4}', re.IGNORECASE)
_HEX_COLOR = re.compile(r'#?([0-9A-Fa-f]{6})')
_DP20_KEY_COUNT = len(DP20_TO_DP24_LOOKUP_0IDX)
_PRO_SLOTS = frozenset((*SLOT_ORDER.grid, *SLOT_ORDER.rotary, *SLOT_ORDER.expansion))
# The process umask, read once at import (single-threaded then): a written file gets the mode open() would give it.
_UMASK = os.umask(0)
os.umask(_UMASK)


class RefusedError(Exception):
    """A call the server refuses; the message says why and what to do instead."""


@dataclass(frozen=True)
class Workspace:
    """The root folder the user named, and what the server reads outside it.

    ``app_data`` is the app's data folder (``shared.app_save_path``), never written; ``stdlib_dir`` the
    app's stdlib cache (``shared.ext_lib_path``), only read; ``label_of`` gives the volume label of a
    path's drive (Windows only; tests replace it).
    """

    root: Path
    app_data: str
    stdlib_dir: str
    label_of: Callable[[str], str | None] = volume_label.volume_label


@dataclass(frozen=True)
class Target:
    """A tree folder under the root (``.`` is the root itself) and the duckyPad model whose layout it has."""

    tree: str = '.'
    model: Model = 'pro'


@dataclass(frozen=True)
class KeyEdit:
    """What a key write changes; None leaves a field as it is. ``color=''`` removes the key's own colour.

    ``check_script`` compiles ``script``, ``release_script`` and the two flags (None is '' or False there).
    """

    script: str | None = None
    release_script: str | None = None
    name: str | None = None
    name_line2: str | None = None
    color: str | None = None
    allow_abort: bool | None = None
    dont_repeat: bool | None = None


@dataclass(frozen=True)
class ProfileEdit:
    """What a profile settings write changes; None leaves a setting as it is. ``keydown_color=''`` removes it."""

    bg_color: str | None = None
    keydown_color: str | None = None
    dim_unused_keys: bool | None = None
    landscape: bool | None = None
    upper_encoder_halfstep: bool | None = None
    lower_encoder_halfstep: bool | None = None


# --- paths and the write guards ---


def _under_root(ws: Workspace, real: Path) -> Path | None:
    """The path of ``real`` below the root, or None when it is not inside.

    The test is on identity (``samefile`` of ``real`` and each of its parents with the root), so a root
    given in other letter case than the folder has, or through a firmlink (``/System/Volumes/Data``), still
    holds the paths that lead into it. It does not lower-case the paths, as ``_path_text`` does for the
    mount-point match: that would let ``/data/Root`` pass for ``/data/root`` on a case-sensitive file system.
    """
    root = ws.root.resolve()
    if real.is_relative_to(root):
        return real.relative_to(root)
    return next((real.relative_to(p) for p in (real, *real.parents) if _same_folder(root, p)), None)


def _same_folder(first: Path, second: Path) -> bool:
    try:
        return first.samefile(second)
    except OSError:  # a path that is not there is not the root
        return False


def _inside_root(ws: Workspace, path: Path, given: str, hint: str | None = None) -> Path:
    """``path`` with every symlink followed; refused when that leads out of the root."""
    try:
        real = path.resolve()
    except OSError as e:
        raise RefusedError(f'{given!r} cannot be resolved ({e}).') from e
    if _under_root(ws, real) is None:
        raise RefusedError(
            f'{given!r} is outside the root folder {ws.root}. '
            + (hint or 'Give a folder under it, or "." for the root.')
        )
    return real


def _tree_path(ws: Workspace, tree: str) -> Path:
    return _inside_root(ws, ws.root / tree, tree)


def _existing_tree(ws: Workspace, tree: str) -> Path:
    path = _tree_path(ws, tree)
    if not path.is_dir():
        raise RefusedError(f'There is no folder {path}. Give a profile tree folder under the root.')
    return path


def _escapes(ws: Workspace, entry: Path) -> bool:
    """True when the real path of ``entry`` is outside the root.

    Every entry is resolved, not only those ``is_symlink`` reports: a Windows junction is not one for Python
    and the load follows it all the same.
    """
    try:
        _inside_root(ws, entry, entry.name)
    except RefusedError:
        return True
    return False


def _escaping_links(ws: Workspace, tree: Path) -> list[Path]:
    """The links in ``tree`` and in its ``profile*`` folders that lead out of the root, sorted.

    These are the entries ``profile_store.load_tree`` and ``load_report.scan_load`` touch: the tree's own
    entries and the entries of each profile folder. A folder that links out is not looked into; a folder
    that cannot be listed is left to the load, which meets the same error and says so.
    """
    found: list[Path] = []
    try:
        entries = sorted(tree.iterdir())
    except OSError:
        return found
    for entry in entries:
        if _escapes(ws, entry):
            found.append(entry)
        elif entry.is_dir() and entry.name.lower().startswith('profile'):
            try:
                found += [child for child in sorted(entry.iterdir()) if _escapes(ws, child)]
            except OSError:
                continue
    return found


def _link_text(ws: Workspace, link: Path) -> str:
    return f'{_relative(ws, link)} (a symlink to {link.resolve()})'


def _refuse_escaping_links(ws: Workspace, tree: Path) -> None:
    links = _escaping_links(ws, tree)
    if links:
        raise RefusedError(
            f'The profile tree {tree} has symlinks that lead outside the root folder {ws.root}, so this server '
            f'does not read or write it: {"; ".join(_link_text(ws, link) for link in links)}. '
            'Ask the user to remove these links, or to point them at files inside the root.'
        )


def device_drive_name(path: Path, label_of: Callable[[str], str | None], mountpoint: str | None) -> str | None:
    """The part of ``path`` (a folder name, or its drive's label) that names a duckyPad drive; None if none does.

    The match is the one the app uses to find the drive: a label ``DP<model>_<serial>``, or the
    ``DUCKYPAD_MS_MOUNTPOINT`` text, anywhere in a name or in the whole path (the app matches it
    against the whole mount point, ``hid_op.get_duckypad_drive_mac``), ignoring case.
    """
    names = [*path.parts, label_of(str(path)) or '', str(path)]
    wanted = _path_text(mountpoint or '')
    for name in names:
        if _DRIVE_LABEL.search(name) or (wanted and wanted in _path_text(name)):
            return name
    return None


def _path_text(text: str) -> str:
    """``text`` in NFC (APFS opens NFC and NFD names as one), lower case, with the OS's separators (``/`` and ``\\`` both on Windows), for the mount-point match."""
    text = unicodedata.normalize('NFC', text.strip())
    return os.path.normcase(os.path.normpath(text)).lower() if text else ''


def _writable(ws: Workspace, path: Path, given: str) -> Path:
    """``path`` with every symlink followed, after the folder-only rule (owner decision 2026-12-04).

    Every write goes through here, for the tree folder and for each file and folder it writes, so a
    symlink inside the tree cannot lead a write out of the root, onto a drive or into the app's data.
    """
    path = _inside_root(ws, path, given)
    mountpoint = os.environ.get(ENV_MSC_MOUNTPOINT)
    if mountpoint and not mountpoint.strip():
        # The app takes a blank value as set, and its stripped text then matches every mount point.
        raise RefusedError(
            f'{ENV_MSC_MOUNTPOINT} is blank (only whitespace), so this server cannot tell which folder is the '
            "duckyPad drive. Unset it, or set it to the drive's mount point."
        )
    drive = device_drive_name(path, ws.label_of, mountpoint)
    if drive is not None:
        raise RefusedError(
            f'{path} looks like a mounted duckyPad drive ({drive!r}). This server never writes to a device. '
            'Write to a local folder. To put a Pro profile on the pad, zip its profile_<name> folder, then in the '
            'duckyPad Configurator Connect the pad, Import the zip and Save. Import reads the Pro layout: for a '
            '"2020" tree, follow the 2020 steps in the server instructions instead.'
        )
    if path.is_relative_to(Path(ws.app_data).resolve()):
        raise RefusedError(
            f'{path} is inside the duckyPad Configurator data folder (backups and the duckyPad 2020 mirror). '
            'Write to another folder.'
        )
    return path


def _writable_tree(ws: Workspace, tree: str) -> Path:
    return _writable(ws, ws.root / tree, tree)


def _write(ws: Workspace, path: Path, content: str | bytes) -> str:
    """Write one file after ``_writable``; text as UTF-8 with LF (``text_io``). Returns its path under the root.

    The content goes to a new file in the same folder, renamed onto the target: a hard link from the tree
    to a file outside it is replaced, not written through, and so is a symlink put in place after the check.
    """
    real = _writable(ws, path, _relative(ws, path))
    fd, tmp = tempfile.mkstemp(prefix=f'.{real.name}.', suffix='.tmp', dir=real.parent)
    os.close(fd)
    try:
        Path(tmp).chmod(0o666 & ~_UMASK)
        if isinstance(content, str):
            write_text(tmp, content)
        else:
            Path(tmp).write_bytes(content)
        Path(tmp).replace(real)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)  # only the server's own temp file
        raise
    return _relative(ws, path)


# --- loading ---


def _load(path: Path, model: Model) -> LoadedTree:
    try:
        return profile_store.load_tree(str(path), is_dir_for_dp24=model == 'pro')
    except ProfileLoadError as e:
        raise RefusedError(str(e)) from e
    except (OSError, ValueError) as e:
        raise RefusedError(f'The profile tree {path} cannot be read: {e}') from e


def _load_checked(ws: Workspace, path: Path, model: Model) -> LoadedTree:
    """``_load`` of a tree that has no link out of the root; one that has is refused, naming the links."""
    _refuse_escaping_links(ws, path)
    return _load(path, model)


def _find_profile(loaded: LoadedTree, name: str) -> dp_profile:
    """The profile called ``name``; one that differs only in case or in dots and spaces at the end also counts."""
    for this_profile in loaded.profiles:
        if this_profile.name == name:
            return this_profile
    same = [p for p in loaded.profiles if name_key(str(p.name)) == name_key(name)]
    if len(same) == 1:
        return same[0]
    names = ', '.join(repr(p.name) for p in loaded.profiles) or 'none'
    raise RefusedError(f'There is no profile {name!r}. Profiles: {names}.')


def _folder(this_profile: dp_profile) -> Path:
    return Path(str(this_profile.path))


def _lost_text(lines: tuple[tuple[int, str], ...]) -> str:
    return '; '.join(f'line {number}: {text!r}' for number, text in lines)


def _require_lossless_config(this_profile: dp_profile, device_type: int) -> None:
    """Refuse when rewriting ``config.txt`` from the model would drop or change something on disk (B4)."""
    folder = _folder(this_profile)
    if this_profile.unparsed_config_lines:
        raise RefusedError(
            f'{folder.name}/{CONFIG_FILE} has lines the app does not read ({_lost_text(this_profile.unparsed_config_lines)}). '
            'Rewriting it would drop them, so this server does not. Fix the file, or open the tree in the app.'
        )
    path = folder / CONFIG_FILE
    lines = read_text(path).split('\n') if path.is_file() else []
    on_disk = parse_config(lines)
    as_on_disk = format_config(on_disk.settings, [on_disk.keys[slot] for slot in sorted(on_disk.keys)])
    if as_on_disk != config_text(this_profile, device_type):
        raise RefusedError(
            f'{folder.name}/{CONFIG_FILE} does not load the same way as the {_model_of(device_type)} layout reads it, '
            'so rewriting it would lose keys. Check the model argument ("pro" or "2020").'
        )


def _model_of(device_type: int) -> str:
    return next(name for name, value in MODELS.items() if value == device_type)


def _require_readable_header(loaded: LoadedTree) -> None:
    if any(s.path == user_header_dot_txt and s.reason is SkipReason.UNREADABLE for s in loaded.report.skipped):
        raise RefusedError(f'{user_header_dot_txt} cannot be read, so scripts cannot be compiled as the app would.')


# --- keys and slots ---


def _slot_of(number: int, model: Model) -> int:
    """The key-list slot (Pro layout) of key ``number`` as the tree numbers it on disk."""
    if model == '2020':
        if not 1 <= number <= _DP20_KEY_COUNT:
            raise RefusedError(f'A duckyPad 2020 has keys 1 to {_DP20_KEY_COUNT}; there is no key {number}.')
        return DP20_TO_DP24_LOOKUP_0IDX[number - 1]
    if number - 1 not in _PRO_SLOTS:
        raise RefusedError(
            f'A duckyPad Pro has keys 1 to 20, encoder keys 21 to 26 and expansion keys 37 to 68; there is no key {number}.'
        )
    return number - 1


def _number_of(slot: int, device_type: int) -> int:
    number = get_appropriate_key_index(slot + 1, device_type)
    if number is None:
        raise RuntimeError(f'slot {slot} has no key number on this model')
    return number


def _kind(slot: int) -> str:
    if slot in SLOT_ORDER.rotary:
        return 'encoder'
    if slot in SLOT_ORDER.expansion:
        return 'expansion'
    return 'key'


def _hex(color: Rgb | None) -> str | None:
    return None if color is None else rgb_to_hex(color)


def _rgb(text: str, what: str) -> Rgb:
    match = _HEX_COLOR.fullmatch(text.strip())
    if match is None:
        raise RefusedError(f'{what} must be a colour like "#ff8800"; got {text!r}.')
    value = match[1]
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def _key_label(text: str, what: str) -> str:
    cleaned = clean_input(text, KEY_NAME_MAX_CHAR_PER_LINE, is_filename=False)
    if cleaned != text:
        raise RefusedError(
            f'{what} {text!r} is not allowed; the app would save it as {cleaned!r}. '
            f'A label line is at most {KEY_NAME_MAX_CHAR_PER_LINE} printable ASCII characters, single spaces, '
            'no space at either end.'
        )
    return cleaned


def _lf(text: str) -> str:
    return text.replace('\r\n', '\n').replace('\r', '\n')


# --- compiling ---


def _settings(user_header: list[str], ws: Workspace) -> dp_global_settings:
    return dp_global_settings(list(user_header), ds_stdlib.get_latest_stdlib_lines(ws.stdlib_dir))


def _error_record(which: str, script: str, settings: dp_global_settings, flags: dp_key) -> dict[str, Any] | None:
    if which == 'release' and is_blank_script(script):
        return None
    result = compile_service.compile_save_listing(script, flags, compile_service.build_import_dict(settings))
    if result.is_success:
        return None
    line = result.error_line_number_starting_from_1
    record: dict[str, Any] = {
        'script': which,
        'line': line if line > 0 else None,
        'message': result.error_comment or compile_service.COMPILE_FAILED_MESSAGE,
        'text': compile_service.describe_error(result, script, on_release=which == 'release'),
    }
    hint = keywords.hint(record['message'], script, line)
    if hint is not None:
        record['hint'] = hint
    if line < 0:
        record['imported_from'] = result.error_source_fn or 'USE_UH'
        record['imported_line'] = -line
    return record


def _compile(this_key: dp_key, slot: int, settings: dp_global_settings, device_type: int) -> list[dict[str, Any]]:
    """[] when the key compiles as Save compiles it (its bytecode is then set), else what failed."""
    try:
        compile_service.compile_key(this_key, settings)
    except CompileError as e:
        records = [
            _error_record(w, s, settings, this_key)
            for w, s in (('press', this_key.script), ('release', this_key.script_on_release))
        ]
        found = [record for record in records if record is not None]
        return found or [{'script': 'press', 'line': None, 'message': str(e), 'text': str(e)}]
    too_large = compile_service.size_error(this_key, slot, device_type)
    if too_large is not None:
        return [{'script': 'press', 'line': None, 'message': too_large, 'text': too_large}]
    return []


def _sizes(this_key: dp_key) -> dict[str, int | None]:
    release = this_key.binary_array_on_release
    return {
        'press_bytes': len(this_key.binary_array or b''),
        'release_bytes': None if release is None else len(release),
    }


# --- tools ---


def check_script(ws: Workspace, edit: KeyEdit, tree: str | None = None, model: Model = 'pro') -> dict[str, Any]:
    """Compile a script as Save would; ``tree`` supplies the ``user_header.txt`` for ``USE_UH``. Writes nothing."""
    header: list[str] = []
    if tree is not None:
        header_path = _existing_tree(ws, tree) / user_header_dot_txt
        header_path = _inside_root(
            ws, header_path, f'{tree}/{user_header_dot_txt}', 'Replace the link with a file inside it.'
        )
        lines = profile_store.read_user_header(str(header_path))
        if lines is None:
            raise RefusedError(f'{user_header_dot_txt} in {tree!r} cannot be read.')
        header = lines
    this_key = dp_key()
    this_key.name = 'check'
    this_key.script = _lf(edit.script or '')
    this_key.script_on_release = _lf(edit.release_script or '')
    this_key.allow_abort, this_key.dont_repeat = bool(edit.allow_abort), bool(edit.dont_repeat)
    errors = _compile(this_key, 0, _settings(header, ws), MODELS[model])
    return {'ok': not errors, 'errors': errors, **(_sizes(this_key) if not errors else {})}


def _report_lines(loaded: LoadedTree, folder: str | None = None) -> dict[str, list[str]]:
    def wanted(path: str) -> bool:
        return folder is None or path == folder or path.startswith(f'{folder}/')

    return {
        'not_loaded': [f'{s.path} ({s.reason.value})' for s in loaded.report.skipped if wanted(s.path)],
        'lost_lines': [
            f'{line.file} line {line.line_number}: {line.text}'
            for line in loaded.report.lost_lines
            if wanted(line.file)
        ],
    }


def list_profiles(ws: Workspace, target: Target) -> dict[str, Any]:
    """The profiles of a tree in order, its user header, and what the load left out."""
    path = _existing_tree(ws, target.tree)
    loaded = _load_checked(ws, path, target.model)
    device_type = MODELS[target.model]
    profiles = [
        {
            'number': number,
            'name': p.name,
            'folder': _folder(p).name,
            'keys': [_number_of(slot, device_type) for slot, k in enumerate(p.keylist) if k is not None],
        }
        for number, p in enumerate(loaded.profiles, start=1)
    ]
    return {
        'tree': str(path),
        'model': target.model,
        'max_profiles': max_profile_count(device_type),
        'profiles': profiles,
        'user_header': '\n'.join(loaded.user_header),
        **_report_lines(loaded),
    }


def _key_record(this_key: dp_key, slot: int, device_type: int) -> dict[str, Any]:
    return {
        'number': _number_of(slot, device_type),
        'kind': _kind(slot),
        'name': this_key.name,
        'name_line2': this_key.name_line2,
        'color': _hex(this_key.color),
        'allow_abort': this_key.allow_abort,
        'dont_repeat': this_key.dont_repeat,
        'script': this_key.script,
        'release_script': this_key.script_on_release,
    }


def read_profile(ws: Workspace, profile: str, target: Target) -> dict[str, Any]:
    """One profile: its settings and every key with its scripts."""
    loaded = _load_checked(ws, _existing_tree(ws, target.tree), target.model)
    this_profile = _find_profile(loaded, profile)
    device_type = MODELS[target.model]
    return {
        'name': this_profile.name,
        'folder': _folder(this_profile).name,
        'bg_color': _hex(this_profile.bg_color),
        'keydown_color': _hex(this_profile.kd_color),
        'dim_unused_keys': this_profile.dim_unused,
        'landscape': this_profile.is_landscape,
        'upper_encoder_halfstep': this_profile.is_upper_re_halfstep,
        'lower_encoder_halfstep': this_profile.is_lower_re_halfstep,
        'keys': [_key_record(k, slot, device_type) for slot, k in enumerate(this_profile.keylist) if k is not None],
        **_report_lines(loaded, _folder(this_profile).name),
    }


def _relative(ws: Workspace, path: Path) -> str:
    under = _under_root(ws, path)
    return str(path) if under is None else under.as_posix()


def _write_config_if_changed(ws: Workspace, this_profile: dp_profile, device_type: int, before: str) -> list[str]:
    after = config_text(this_profile, device_type)
    if after == before:
        return []
    return [_write(ws, _folder(this_profile) / CONFIG_FILE, after)]


def _refuse_release_delete(folder: Path, number: int, old_release: str) -> None:
    """A cleared release script needs its files deleted, which this server never does."""
    if (folder / f'key{number}-release.dsb').exists() or not is_blank_script(old_release):
        raise RefusedError(
            f'Clearing the release script of key {number} needs its key{number}-release files deleted, '
            'and this server never deletes files. Clear it in the app instead.'
        )


def _apply_key_edit(this_key: dp_key, edit: KeyEdit) -> None:
    if edit.name is not None:
        if not edit.name:
            raise RefusedError('A key name cannot be empty.')
        this_key.name = _key_label(edit.name, 'Key name')
    if edit.name_line2 is not None:
        this_key.name_line2 = _key_label(edit.name_line2, 'Key name line 2')
    if edit.color is not None:
        this_key.color = None if edit.color == '' else _rgb(edit.color, 'color')
    if edit.allow_abort is not None:
        this_key.allow_abort = edit.allow_abort
    if edit.dont_repeat is not None:
        this_key.dont_repeat = edit.dont_repeat
    if edit.script is not None:
        this_key.script = _lf(edit.script)
    if edit.release_script is not None:
        this_key.script_on_release = _lf(edit.release_script)


def _write_key_files(ws: Workspace, folder: Path, number: int, this_key: dp_key) -> list[str]:
    files: list[tuple[Path, str | bytes]] = [
        (folder / f'key{number}.txt', this_key.script),
        (folder / f'key{number}.dsb', this_key.binary_array or b''),
    ]
    if not is_blank_script(this_key.script_on_release):
        files += [
            (folder / f'key{number}-release.txt', this_key.script_on_release),
            (folder / f'key{number}-release.dsb', this_key.binary_array_on_release or b''),
        ]
    return [_write(ws, path, content) for path, content in files]


def _key_files(number: int) -> tuple[str, ...]:
    return tuple(f'key{number}{part}' for part in ('.txt', '.dsb', '-release.txt', '-release.dsb'))


def _key_to_edit(this_profile: dp_profile, slot: int, key: int, edit: KeyEdit) -> dp_key:
    """The key in ``slot``, made when the slot is empty and ``edit`` names it.

    B4: files of key ``key`` that the load left out (no key ``key`` in ``config.txt``) are never written over
    nor brought back as the new key's release script.
    """
    this_key = this_profile.keylist[slot]
    if this_key is not None:
        return this_key
    if edit.name is None:
        raise RefusedError(f'Key {key} of profile {this_profile.name!r} is empty; give a name to create it.')
    found = [name for name in _key_files(key) if (_folder(this_profile) / name).exists()]
    if found:
        raise RefusedError(
            f'{", ".join(found)} of profile {this_profile.name!r} {"is" if len(found) == 1 else "are"} in its folder, '
            f'but its config.txt has no key {key}, so the app does not load {"it" if len(found) == 1 else "them"}. '
            'This server never writes over or deletes such files: use another key, or move them away first.'
        )
    this_key = dp_key()
    this_key.index = slot + 1
    this_profile.keylist[slot] = this_key
    return this_key


def write_key(ws: Workspace, profile: str, key: int, edit: KeyEdit, target: Target) -> dict[str, Any]:
    """Create or change one key: compile it as Save does, then write its files and, if it changed, ``config.txt``.

    ``key`` is the key number as the tree's files use it. A script that does not compile writes nothing.
    """
    path = _writable_tree(ws, target.tree)
    if not path.is_dir():
        raise RefusedError(f'There is no folder {path}. Create a profile there first (create_profile).')
    device_type = MODELS[target.model]
    slot = _slot_of(key, target.model)
    loaded = _load_checked(ws, path, target.model)
    _require_readable_header(loaded)
    this_profile = _find_profile(loaded, profile)
    _require_lossless_config(this_profile, device_type)
    before = config_text(this_profile, device_type)
    this_key = _key_to_edit(this_profile, slot, key, edit)
    old_release = this_key.script_on_release
    _apply_key_edit(this_key, edit)
    if is_blank_script(this_key.script_on_release):
        _refuse_release_delete(_folder(this_profile), key, old_release)
    errors = _compile(this_key, slot, _settings(loaded.user_header, ws), device_type)
    if errors:
        return {'ok': False, 'errors': errors, 'written': []}
    written = _write_key_files(ws, _folder(this_profile), key, this_key)
    written += _write_config_if_changed(ws, this_profile, device_type, before)
    return {'ok': True, 'errors': [], 'written': written, **_sizes(this_key)}


def write_profile_config(ws: Workspace, profile: str, edit: ProfileEdit, target: Target) -> dict[str, Any]:
    """Change a profile's settings in its ``config.txt``; it is written only when it changes."""
    path = _writable_tree(ws, target.tree)
    if not path.is_dir():
        raise RefusedError(f'There is no folder {path}.')
    device_type = MODELS[target.model]
    this_profile = _find_profile(_load_checked(ws, path, target.model), profile)
    _require_lossless_config(this_profile, device_type)
    before = config_text(this_profile, device_type)
    if edit.bg_color is not None:
        this_profile.bg_color = _rgb(edit.bg_color, 'bg_color')
    if edit.keydown_color is not None:
        this_profile.kd_color = None if edit.keydown_color == '' else _rgb(edit.keydown_color, 'keydown_color')
    for attr, value in (
        ('dim_unused', edit.dim_unused_keys),
        ('is_landscape', edit.landscape),
        ('is_upper_re_halfstep', edit.upper_encoder_halfstep),
        ('is_lower_re_halfstep', edit.lower_encoder_halfstep),
    ):
        if value is not None:
            setattr(this_profile, attr, value)
    return {'written': _write_config_if_changed(ws, this_profile, device_type, before)}


def _profile_order(path: Path) -> list[tuple[int, str]]:
    """(number, name) of each profile in the tree's ``profile_info.txt``; [] for a tree with no profiles yet."""
    info = path / profile_info_dot_txt
    if info.is_file():
        try:
            return parse_profile_order(read_text(info).split('\n'))
        except (OSError, ValueError) as e:
            raise RefusedError(f'{profile_info_dot_txt} cannot be read: {e}') from e
    if info.exists():
        raise RefusedError(f'{profile_info_dot_txt} in {path} is a folder, not a file.')
    if any(d.is_dir() and d.name.lower().startswith('profile') for d in path.iterdir()):
        raise RefusedError(
            f'{path} has profile folders but no {profile_info_dot_txt} (an old layout). '
            'Open and save it once in the app, then try again.'
        )
    return []


def create_profile(ws: Workspace, name: str, target: Target) -> dict[str, Any]:
    """Add an empty profile at the end of a tree; the tree folder is made when it does not exist yet."""
    path = _writable_tree(ws, target.tree)
    model = target.model
    cleaned = clean_input(name, MAX_PROFILE_NAME_LEN)
    if not cleaned or cleaned != name:
        raise RefusedError(
            f'Profile name {name!r} is not allowed; the app would save it as {cleaned!r}. A name is at most '
            f'{MAX_PROFILE_NAME_LEN} printable ASCII characters, without < > : " / \\ | ? *, single spaces, '
            'and no dot or space at the end.'
        )
    path.mkdir(parents=True, exist_ok=True)
    _refuse_escaping_links(ws, path)
    order = _profile_order(path)
    folders = [d.name[len(PROFILE_PREFIX) :] for d in path.iterdir() if d.name.lower().startswith(PROFILE_PREFIX)]
    if is_name_taken(name, [n for _, n in order] + folders):
        raise RefusedError(f'A profile named {name!r} (upper and lower case count as the same) is already in {path}.')
    limit = max_profile_count(MODELS[model])
    number = max((n for n, _ in order), default=0) + 1
    if number > limit:
        raise RefusedError(
            f'A duckyPad {model} loads profiles numbered up to {limit}; this tree has no free number left.'
        )
    folder = path / f'{PROFILE_PREFIX}{name}'
    _writable(ws, folder, _relative(ws, folder)).mkdir()
    written = [_write(ws, folder / CONFIG_FILE, config_text(dp_profile(), MODELS[model]))]
    info = path / profile_info_dot_txt
    text = read_text(info) if info.is_file() else ''
    if text and not text.endswith('\n'):
        text += '\n'
    written.append(_write(ws, info, f'{text}{number} {name}\n'))
    return {'number': number, 'written': written}
