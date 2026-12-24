"""What the MCP server's tools do, without the MCP SDK (F4).

Owner decision 2026-12-04: the server never talks to a device. No HID, no
writes to the duckyPad's USB drive, no reset or reboot. It compiles scripts
and reads and writes profile trees in local folders under the root folder the
user names when starting the server.

Writes follow Save's rules. Only ``clear_key`` deletes, and only the files of the key it clears
(owner decision 2026-12-05):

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
- ``clear_key`` removes one key the load read: its lines in ``config.txt`` (rewritten as above), then its
  ``key<N>.txt``, ``key<N>.dsb``, ``key<N>-release.txt`` and ``key<N>-release.dsb``. Files the load left out
  (no key ``N`` in ``config.txt``) are never deleted.
- A call's files change as one (``tree_change.apply``): every path is checked first, and a failure part way
  takes back what the call changed, so the tree is as the call found it, or the error names what is left.
- A folder that looks like a mounted duckyPad drive (a ``DP<model>_<serial>``
  label, as ``drive_wait.msc_disk_label`` makes it, or ``DUCKYPAD_MS_MOUNTPOINT``),
  or one inside the app's data folder (backups, the 2020 mirror), is never written.

Reads and writes stay under the root also through symlinks (owner request 2026-12-04):

- Every tree folder and every file the server opens is resolved to its real path and must be inside the
  root (``paths.inside_root``); a link whose target is inside the root is followed, as on the write side.
- ``profile_store.load_tree`` opens whatever the tree names, links included, and the GUI relies on that, so
  the server looks first (``paths.escaping_links``, the entries the load touches) and every tool that loads a tree
  refuses one that holds a link out of the root, naming each link.

The root and write guards are in ``paths``. Every refusal raises ``RefusedError`` with the text the agent reads.
It names paths under the root, never the root's own path (``'.' (the root folder)`` is the root itself);
``paths.shorten`` does the same for messages the server passes on.
"""

import re
from dataclasses import dataclass
from itertools import takewhile
from pathlib import Path
from typing import Any, Literal

from dpconfig.adapters import ds_stdlib, profile_store
from dpconfig.adapters.load_report import SkipReason
from dpconfig.adapters.profile_store import LoadedTree, clean_input, config_text
from dpconfig.adapters.text_io import read_text
from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD
from dpconfig.domain.domain_errors import CompileError, ProfileLoadError
from dpconfig.domain.dp_constants import (
    CHANNELS_PER_EXPANSION_MODULE,
    KEY_NAME_MAX_CHAR_PER_LINE,
    MAX_PROFILE_NAME_LEN,
    profile_info_dot_txt,
    user_header_dot_txt,
)
from dpconfig.domain.duck_objs import dp_global_settings, dp_key, dp_profile
from dpconfig.domain.key_layout import DP20_TO_DP24_LOOKUP_0IDX, get_appropriate_key_index
from dpconfig.domain.key_slots import SLOT_ORDER
from dpconfig.domain.profile_codec import Rgb, format_config, parse_config, parse_profile_order, profile_order_lines
from dpconfig.domain.profile_limit import max_profile_count
from dpconfig.domain.profile_names import is_name_taken, name_key
from dpconfig.domain.script_text import is_blank_script
from dpconfig.entrypoints.mcp_server import keywords, paths, tree_change
from dpconfig.entrypoints.mcp_server.paths import RefusedError, Workspace, device_drive_name, shorten
from dpconfig.entrypoints.mcp_server.tree_change import MakeFolder, Put, Remove
from dpconfig.service_layer import compile_service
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
    'clear_key',
    'create_profile',
    'device_drive_name',
    'list_profiles',
    'read_profile',
    'shorten',
    'write_key',
    'write_profile_config',
]

Model = Literal['pro', '2020']
MODELS: dict[str, int] = {'pro': DP_MODEL_DUCKYPAD_PRO, '2020': DP_MODEL_OG_DUCKYPAD}
CONFIG_FILE = 'config.txt'
PROFILE_PREFIX = 'profile_'
_HEX_COLOR = re.compile(r'#?([0-9A-Fa-f]{6})')
_DP20_KEY_COUNT = len(DP20_TO_DP24_LOOKUP_0IDX)
_PRO_COLUMNS, _DP20_COLUMNS = 4, 3  # keys per row in portrait; key 1 is top left (upstream duckyscript_info.md)
_PRO_SLOTS = frozenset((*SLOT_ORDER.grid, *SLOT_ORDER.rotary, *SLOT_ORDER.expansion))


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


# --- loading ---


def _refuse_other_model(ws: Workspace, path: Path, model: Model) -> None:
    """``ProfileLoadError`` when the tree's name or ``pad.json`` says another model than ``model`` (dpc-7yv)."""
    sign = profile_store.folder_model(str(path))
    if sign is not None and sign.model != MODELS[model]:
        instead = f'Pass model "{_model_of(sign.model)}" for it.'
        raise ProfileLoadError(sign.refusal(paths.shown(ws, path), MODELS[model], instead))


def _load(ws: Workspace, path: Path, model: Model) -> LoadedTree:
    """The tree at ``path`` read as ``model``; refused when it says the other model (``_refuse_other_model``)."""
    try:
        _refuse_other_model(ws, path, model)
        return profile_store.load_tree(str(path), is_dir_for_dp24=model == 'pro')
    except ProfileLoadError as e:
        raise RefusedError(shorten(ws, str(e))) from e
    except (OSError, ValueError) as e:
        raise RefusedError(f'The profile tree {paths.shown(ws, path)} cannot be read: {shorten(ws, str(e))}') from e


def _load_checked(ws: Workspace, path: Path, model: Model) -> LoadedTree:
    """``_load`` of a tree that has no link out of the root; one that has is refused, naming the links."""
    paths.refuse_escaping_links(ws, path)
    return _load(ws, path, model)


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
            raise RefusedError(
                f'A duckyPad 2020 has keys 1 to {_DP20_KEY_COUNT} and no rotary encoders or expansion modules; '
                f'there is no key {number}.'
            )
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


def _role(slot: int, number: int, model: Model, landscape: bool) -> str:
    """Where key ``number`` (in slot ``slot``) is on the pad, as upstream's key ID list names it.

    Grid keys count from the top left, row by row, in portrait. A Pro profile set to landscape turns the grid as the
    app draws it: portrait column ``c`` becomes row ``4 - c``, portrait row ``r``
    becomes column ``r`` (1-based), so key 1 is bottom left and key 4 top left. The 2020 grid is given in portrait. Encoder 1 is the upper knob: the firmware wires
    ``RE1_CW``, ``RE1_CCW``, ``RE1_SW`` (switch ids 20 to 22, keys 21 to 23) to the upper encoder and ``UPPER_HS`` to
    it (duckyPad-Pro ``input_task.h``, ``input_task.c``, ``profiles.c``; ``doc/duckyscript_info.md``, Key ID).
    """
    if slot in SLOT_ORDER.rotary:
        offset = slot - SLOT_ORDER.rotary.start
        encoder = ('encoder 1 (upper knob)', 'encoder 2 (lower knob)')[offset // 3]
        return f'{encoder} {("clockwise", "counter-clockwise", "push")[offset % 3]}'
    if slot in SLOT_ORDER.expansion:
        module, channel = divmod(slot - SLOT_ORDER.expansion.start, CHANNELS_PER_EXPANSION_MODULE)
        return f'expansion module {module + 1} channel {channel + 1}'
    row, column = divmod(number - 1, _PRO_COLUMNS if model == 'pro' else _DP20_COLUMNS)
    if model == 'pro' and landscape:
        return f'row {_PRO_COLUMNS - column}, column {row + 1} (landscape)'
    return f'row {row + 1}, column {column + 1} (portrait)'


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


def _no_header_message(message: str, header: list[str], tree: str) -> str | None:
    """The message for ``USE_UH`` in a tree with no user header; the compiler says only ``Unknown symbol``."""
    if message == 'Unknown symbol "USE_UH"' and not any(line.strip() for line in header):
        return f"USE_UH needs the tree's {user_header_dot_txt}; there is none in {tree}, or it is empty."
    return None


def _import_hint(message: str, script: str, settings: dp_global_settings) -> str | None:
    """For ``Function X() not found`` when the tree's user header or the stdlib defines ``X`` and the script lacks
    the line that imports it (``USE_UH``, ``USE_STDLIB``)."""
    found = re.fullmatch(r'Function (\w+)\(\) not found', message)
    if found is None:
        return None
    sources = (
        ('USE_UH', settings.user_header_line_list, f"the tree's {user_header_dot_txt}"),
        ('USE_STDLIB', settings.stdlib_line_list, 'the duckyScript standard library'),
    )
    for directive, lines, where in sources:
        if found[1] in keywords.defined_functions(lines) and directive not in script.split():
            return f'{found[1]}() is defined in {where}: add a {directive} line before the call.'
    return None


def _error_record(
    which: str, script: str, settings: dp_global_settings, flags: dp_key, tree: str
) -> dict[str, Any] | None:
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
    header = settings.user_header_line_list
    no_header = _no_header_message(record['message'], header, tree)
    if no_header is not None:
        record['message'] = no_header
    hint = _import_hint(record['message'], script, settings)
    if hint is None and no_header is None:
        hint = keywords.hint(record['message'], script, line)
    if hint is not None:
        record['hint'] = hint
    if line < 0:
        record['imported_from'] = result.error_source_fn or 'USE_UH'
        record['imported_line'] = -line
    return record


def _compile(
    this_key: dp_key, slot: int, settings: dp_global_settings, device_type: int, tree: str
) -> list[dict[str, Any]]:
    """[] when the key compiles as Save compiles it (its bytecode is then set), else what failed.

    ``tree`` names the tree whose user header ``settings`` holds, as ``paths.shown`` gives it, for the error texts.
    """
    try:
        compile_service.compile_key(this_key, settings)
    except CompileError as e:
        records = [
            _error_record(w, s, settings, this_key, tree)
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


def check_script(ws: Workspace, edit: KeyEdit, tree: str = '.', model: Model = 'pro') -> dict[str, Any]:
    """Compile a script as Save would; ``tree`` (the root by default) supplies the ``user_header.txt`` for ``USE_UH``,
    as ``write_key`` does. Writes nothing."""
    tree_path = paths.existing_tree(ws, tree)
    header_path = paths.inside_root(
        ws, tree_path / user_header_dot_txt, f'{tree}/{user_header_dot_txt}', 'Replace the link with a file inside it.'
    )
    header = profile_store.read_user_header(str(header_path))
    if header is None:
        raise RefusedError(f'{user_header_dot_txt} in {paths.shown(ws, tree_path)} cannot be read.')
    this_key = dp_key()
    this_key.name = 'check'
    this_key.script = _lf(edit.script or '')
    this_key.script_on_release = _lf(edit.release_script or '')
    this_key.allow_abort, this_key.dont_repeat = bool(edit.allow_abort), bool(edit.dont_repeat)
    errors = _compile(this_key, 0, _settings(header, ws), MODELS[model], paths.shown(ws, tree_path))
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
    path = paths.existing_tree(ws, target.tree)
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
        'tree': paths.relative(ws, path),
        'model': target.model,
        'max_profiles': max_profile_count(device_type),
        'profiles': profiles,
        'user_header': '\n'.join(loaded.user_header),
        **_report_lines(loaded),
    }


def _key_record(this_key: dp_key, slot: int, model: Model, landscape: bool) -> dict[str, Any]:
    number = _number_of(slot, MODELS[model])
    return {
        'number': number,
        'kind': _kind(slot),
        'role': _role(slot, number, model, landscape),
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
    loaded = _load_checked(ws, paths.existing_tree(ws, target.tree), target.model)
    this_profile = _find_profile(loaded, profile)
    return {
        'name': this_profile.name,
        'folder': _folder(this_profile).name,
        'bg_color': _hex(this_profile.bg_color),
        'keydown_color': _hex(this_profile.kd_color),
        'dim_unused_keys': this_profile.dim_unused,
        'landscape': this_profile.is_landscape,
        'upper_encoder_halfstep': this_profile.is_upper_re_halfstep,
        'lower_encoder_halfstep': this_profile.is_lower_re_halfstep,
        'keys': [
            _key_record(k, slot, target.model, this_profile.is_landscape)
            for slot, k in enumerate(this_profile.keylist)
            if k is not None
        ],
        **_report_lines(loaded, _folder(this_profile).name),
    }


def _config_change(this_profile: dp_profile, device_type: int, before: str) -> list[Put]:
    """``config.txt`` as Save writes it, when the edit changed it from ``before``; [] when it did not."""
    after = config_text(this_profile, device_type)
    return [] if after == before else [Put(_folder(this_profile) / CONFIG_FILE, after)]


def _refuse_release_delete(folder: Path, number: int, old_release: str) -> None:
    """A cleared release script needs its files deleted, which ``write_key`` never does."""
    if (folder / f'key{number}-release.dsb').exists() or not is_blank_script(old_release):
        raise RefusedError(
            f'Clearing the release script of key {number} needs its key{number}-release files deleted, and write_key '
            f"never deletes a file. Either clear_key {number} (it deletes all of the key's files and its config.txt "
            'lines) and then write_key it again with the script, label, colour and flags read_profile shows, or '
            'clear the release script in the duckyPad Configurator.'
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


def _key_file_changes(folder: Path, number: int, this_key: dp_key) -> list[Put]:
    """The key's script and bytecode files, the release pair too when its release script is not blank."""
    files = [
        Put(folder / f'key{number}.txt', this_key.script),
        Put(folder / f'key{number}.dsb', this_key.binary_array or b''),
    ]
    if is_blank_script(this_key.script_on_release):
        return files
    return [
        *files,
        Put(folder / f'key{number}-release.txt', this_key.script_on_release),
        Put(folder / f'key{number}-release.dsb', this_key.binary_array_on_release or b''),
    ]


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

    ``key`` is the key number as the tree's files use it. A script that does not compile writes nothing. The key
    files go before ``config.txt``, as one change (``tree_change.apply``).
    """
    path = paths.writable_tree(ws, target.tree)
    if not path.is_dir():
        raise RefusedError(
            f'There is no folder {paths.shown(ws, path)}. Create a profile there first (create_profile).'
        )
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
    errors = _compile(this_key, slot, _settings(loaded.user_header, ws), device_type, paths.shown(ws, path))
    if errors:
        return {'ok': False, 'errors': errors, 'written': []}
    changes = [
        *_key_file_changes(_folder(this_profile), key, this_key),
        *_config_change(this_profile, device_type, before),
    ]
    written = tree_change.apply(ws, changes).written
    return {'ok': True, 'errors': [], 'written': list(written), **_sizes(this_key)}


def clear_key(ws: Workspace, profile: str, key: int, target: Target) -> dict[str, Any]:
    """Remove one key (owner decision 2026-12-05): its lines in ``config.txt``, then its own files.

    The files are ``key<N>.txt``, ``key<N>.dsb``, ``key<N>-release.txt`` and ``key<N>-release.dsb``, those that
    exist, the four names Save writes for the key. Only a key the load read is cleared; files of a number with no
    key in ``config.txt`` are left (B4). It is one change (``tree_change.apply``): ``config.txt`` first, then each
    file moved aside, so a failure takes it all back. If taking back fails too, ``config.txt`` going first means
    any key file left is one the load reports as not loaded, never a key loaded without its script.
    """
    path = paths.writable_tree(ws, target.tree)
    if not path.is_dir():
        raise RefusedError(f'There is no folder {paths.shown(ws, path)}.')
    device_type = MODELS[target.model]
    slot = _slot_of(key, target.model)
    this_profile = _find_profile(_load_checked(ws, path, target.model), profile)
    _require_lossless_config(this_profile, device_type)
    folder = _folder(this_profile)
    found = [folder / name for name in _key_files(key) if (folder / name).exists() or (folder / name).is_symlink()]
    if this_profile.keylist[slot] is None:
        if found:
            raise RefusedError(
                f'{", ".join(p.name for p in found)} of profile {this_profile.name!r} {"is" if len(found) == 1 else "are"} '
                f'in its folder, but its config.txt has no key {key}, so the app does not load '
                f'{"it" if len(found) == 1 else "them"}. clear_key deletes only the files of a key the app loads; '
                'ask the user to remove these.'
            )
        raise RefusedError(f'Key {key} of profile {this_profile.name!r} is empty; there is nothing to clear.')
    folders = [p.name for p in found if p.is_dir() and not p.is_symlink()]
    if folders:
        raise RefusedError(
            f'{", ".join(folders)} in {paths.shown(ws, folder)} is a folder, not a key file; nothing was changed.'
        )
    before = config_text(this_profile, device_type)
    this_profile.keylist[slot] = None
    # Remove takes the entry in the profile folder: a link inside the root goes, not the file it points to.
    applied = tree_change.apply(ws, [*_config_change(this_profile, device_type, before), *map(Remove, found)])
    return {'deleted': list(applied.deleted), 'written': list(applied.written)}


def write_profile_config(ws: Workspace, profile: str, edit: ProfileEdit, target: Target) -> dict[str, Any]:
    """Change a profile's settings in its ``config.txt``; it is written only when it changes."""
    path = paths.writable_tree(ws, target.tree)
    if not path.is_dir():
        raise RefusedError(f'There is no folder {paths.shown(ws, path)}.')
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
    return {'written': list(tree_change.apply(ws, _config_change(this_profile, device_type, before)).written)}


def _profile_order(ws: Workspace, path: Path) -> list[tuple[int, str]]:
    """(number, name) of each profile in the tree's ``profile_info.txt``; [] for a tree with no profiles yet."""
    info = path / profile_info_dot_txt
    if info.is_file():
        try:
            return parse_profile_order(profile_order_lines(read_text(info)))
        except (OSError, ValueError) as e:
            raise RefusedError(f'{profile_info_dot_txt} cannot be read: {shorten(ws, str(e))}') from e
    if info.exists():
        raise RefusedError(f'{profile_info_dot_txt} in {paths.shown(ws, path)} is a folder, not a file.')
    if any(d.is_dir() and d.name.lower().startswith('profile') for d in path.iterdir()):
        raise RefusedError(
            f'{paths.shown(ws, path)} has profile folders but no {profile_info_dot_txt} (an old layout). '
            'Open it in the app: it loads an old layout, or says how to put the list back.'
        )
    return []


def create_profile(ws: Workspace, name: str, target: Target) -> dict[str, Any]:
    """Add an empty profile at the end of a tree; the tree folder is made when it does not exist yet.

    The folders, ``config.txt`` and the ``profile_info.txt`` line are one change (``tree_change.apply``); the line
    goes last, so the profile is listed only once its folder is complete.
    """
    path = paths.writable_tree(ws, target.tree)
    model = target.model
    cleaned = clean_input(name, MAX_PROFILE_NAME_LEN)
    if not cleaned or cleaned != name:
        raise RefusedError(
            f'Profile name {name!r} is not allowed; the app would save it as {cleaned!r}. A name is at most '
            f'{MAX_PROFILE_NAME_LEN} printable ASCII characters, without < > : " / \\ | ? *, single spaces, '
            'and no dot or space at the end.'
        )
    order, folders = _existing_profiles(ws, path, model)
    if is_name_taken(name, [n for _, n in order] + folders):
        raise RefusedError(
            f'A profile named {name!r} (upper and lower case count as the same) is already in {paths.shown(ws, path)}.'
        )
    limit = max_profile_count(MODELS[model])
    number = max((n for n, _ in order), default=0) + 1
    if number > limit:
        raise RefusedError(
            f'A duckyPad {model} loads profiles numbered up to {limit}; this tree has no free number left.'
        )
    folder = path / f'{PROFILE_PREFIX}{name}'
    info = path / profile_info_dot_txt
    text = read_text(info) if info.is_file() else ''
    if text and not text.endswith('\n'):
        text += '\n'
    applied = tree_change.apply(
        ws,
        [
            *map(MakeFolder, _missing_folders(path)),
            MakeFolder(folder),
            Put(folder / CONFIG_FILE, config_text(dp_profile(), MODELS[model])),
            Put(info, f'{text}{number} {name}\n'),
        ],
    )
    return {'number': number, 'written': list(applied.written)}


def _existing_profiles(ws: Workspace, path: Path, model: Model) -> tuple[list[tuple[int, str]], list[str]]:
    """(number, name) of each ``profile_info.txt`` line and the names of the ``profile_*`` folders of the tree.

    Both empty for a tree folder that does not exist yet; ``create_profile`` makes it. A tree that says another
    model than ``model`` is refused, as every read refuses it.
    """
    if not path.exists():
        return [], []
    paths.refuse_escaping_links(ws, path)
    try:
        _refuse_other_model(ws, path, model)
    except ProfileLoadError as e:
        raise RefusedError(shorten(ws, str(e))) from e
    order = _profile_order(ws, path)
    return order, [d.name[len(PROFILE_PREFIX) :] for d in path.iterdir() if d.name.lower().startswith(PROFILE_PREFIX)]


def _missing_folders(path: Path) -> list[Path]:
    """``path`` and its parents that do not exist, outermost first; they end below the root, which exists."""
    return list(takewhile(lambda p: not p.exists(), (path, *path.parents)))[::-1]
