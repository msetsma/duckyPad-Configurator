"""Shared helpers for the profile characterization tests.

Goldens live under ``tests/fixtures/profile/goldens``. Set
``DUCKYPAD_REGEN_GOLDENS=1`` to rewrite them from the current (unmodified)
``src`` code instead of asserting.
"""

import builtins
import codecs
import hashlib
import json
import locale
import os
import re
from collections.abc import Callable, Collection, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Any

from profile_services import service_load, service_save

import ds_stdlib
import duck_objs
from domain_errors import DuckypadError
from hid_common import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD, dp_type
from profile_store import TextFormat


__all__ = [
    'GOLDENS',
    'NATIVE',
    'PLATFORMS',
    'PLATFORM_NEWLINE_FILES',
    'POSIX_UTF8',
    'TARGETS',
    'TREES',
    'TREE_SOURCES',
    'WINDOWS_CP1252',
    'SaveCase',
    'check_golden',
    'error_snapshot',
    'file_entry',
    'is_regen',
    'key_at',
    'load_tree',
    'locale_encoding',
    'make_dp_type',
    'make_setting',
    'model_diff',
    'model_snapshot',
    'native_emulation_name',
    'portable_message',
    'save_case_snapshot',
    'tree_snapshot',
]

REGEN_ENV = 'DUCKYPAD_REGEN_GOLDENS'
PROFILE_FIXTURES = Path(__file__).resolve().parents[1] / 'fixtures' / 'profile'
TREES = PROFILE_FIXTURES / 'trees'
GOLDENS = PROFILE_FIXTURES / 'goldens'

# Emulated platforms. Linux and macOS both behave like POSIX_UTF8.
POSIX_UTF8 = TextFormat(encoding='utf-8', newline='\n')
WINDOWS_CP1252 = TextFormat(encoding='cp1252', newline='\r\n')
# 'native' is whatever this machine does (what the GUI uses).
NATIVE = TextFormat()
PLATFORMS = {'posix_utf8': POSIX_UTF8, 'windows_cp1252': WINDOWS_CP1252, 'native': NATIVE}


def native_emulation_name() -> str | None:
    """The emulated platform this machine's text defaults equal, or None when neither does."""
    encoding = codecs.lookup(locale.getpreferredencoding(do_setlocale=False)).name
    for name in ('posix_utf8', 'windows_cp1252'):
        platform = PLATFORMS[name]
        if platform.encoding == encoding and platform.newline == os.linesep:
            return name
    return None


# Written by the save in text mode with the platform newline.
PLATFORM_NEWLINE_FILES = ('profile_info.txt', 'user_header.txt')

TARGETS = {'pro': DP_MODEL_DUCKYPAD_PRO, 'dp20': DP_MODEL_OG_DUCKYPAD}

# Tree name -> is_dir_for_dp24 (the model the folder was made for).
TREE_SOURCES = {
    'pro_typical': True,
    'dp20_typical': False,
    'many_profiles_64': True,
    'malformed_config': True,
    'orphan_keys': True,
    'non_ascii': True,
    'legacy_layout': True,
    'empty_profiles': True,
    'empty_card': True,
}

# The offline fallback stdlib: deterministic, unlike the fetched one.
STDLIB_LINES = ds_stdlib.default_stdlib_code.splitlines()


def is_regen() -> bool:
    """True when goldens should be rewritten instead of checked."""
    return os.environ.get(REGEN_ENV) == '1'


def check_golden(rel_name: str, data: object, *, writable: bool = True) -> None:
    """Compare ``data`` with a JSON golden, or rewrite it in regen mode.

    ``writable=False`` only compares (for checks that reuse another golden).
    """
    path = GOLDENS / rel_name
    text = json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + '\n'
    if is_regen() and writable:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode('utf-8'))
        return
    assert path.is_file(), f'missing golden {rel_name}; run with {REGEN_ENV}=1 on unmodified src'
    expected = json.loads(path.read_bytes().decode('utf-8'))
    assert json.loads(text) == expected


_MISSING = '<missing>'


def model_diff(before: object, after: object, prefix: str = '') -> list[str]:
    """Readable list of differences between two JSON-like snapshots."""
    if isinstance(before, dict) and isinstance(after, dict):
        out: list[str] = []
        for k in sorted(set(before) | set(after), key=str):
            out += model_diff(before.get(k, _MISSING), after.get(k, _MISSING), f'{prefix}/{k}')
        return out
    if isinstance(before, list) and isinstance(after, list):
        out = []
        for i in range(max(len(before), len(after))):
            b_item = before[i] if i < len(before) else _MISSING
            a_item = after[i] if i < len(after) else _MISSING
            out += model_diff(b_item, a_item, f'{prefix}/{i}')
        return out
    if before != after:
        return [f'{prefix}: {before!r} -> {after!r}']
    return []


def _make_open(default_encoding: str) -> Callable[..., IO[Any]]:
    # duck_objs only calls open(path) and open(path, encoding='utf8').
    def _open(file: str, encoding: str | None = None) -> IO[Any]:
        return builtins.open(file, encoding=encoding or default_encoding)

    return _open


@contextmanager
def locale_encoding(platform: TextFormat) -> Iterator[None]:
    """Make ``duck_objs``' encoding-less ``open()`` calls use ``platform.encoding``.

    duck_objs reads ``config.txt`` and ``profile_info.txt`` with the locale
    encoding (B4). Shadowing ``open`` in its module namespace emulates a given
    locale on any CI machine. ``TextFormat()`` (encoding None) patches nothing.
    """
    if platform.encoding is None:
        yield
        return
    namespace = vars(duck_objs)
    namespace['open'] = _make_open(platform.encoding)
    try:
        yield
    finally:
        del namespace['open']


def key_at(profile: duck_objs.dp_profile, slot: int) -> duck_objs.dp_key:
    """The key in ``slot``; fails the test if the slot is empty."""
    key = profile.keylist[slot]
    assert key is not None, f'slot {slot} of {profile.name} is empty'
    return key


def make_setting(header: Sequence[str] = ()) -> duck_objs.dp_global_settings:
    """Fresh global settings with explicit lists (avoids the B35 shared default)."""
    return duck_objs.dp_global_settings(user_header_line_list=list(header), stdlib_line_list=list(STDLIB_LINES))


def make_dp_type(device_type: int) -> dp_type:
    """A ``dp_type`` with ``device_type`` set, as Connect / export do."""
    dp_obj = dp_type()
    dp_obj.device_type = device_type
    return dp_obj


def load_tree(
    root: Path, is_dir_for_dp24: bool, platform: TextFormat = POSIX_UTF8
) -> tuple[list[duck_objs.dp_profile], duck_objs.dp_global_settings]:
    """Load a folder the way Connect / local-folder select does."""
    setting = make_setting()
    with locale_encoding(platform):
        profiles = service_load(str(root), is_dir_for_dp24, setting, platform)
    return profiles, setting


def _rel(path: str | None, root: Path) -> str | None:
    if path is None:
        return None
    return os.path.relpath(path, root).replace(os.sep, '/')


def _hex(data: bytes | None) -> str | None:
    return None if data is None else bytes(data).hex()


def _color(color: Sequence[int] | None) -> list[int] | None:
    return None if color is None else list(color)


def _key_snapshot(key: duck_objs.dp_key, root: Path) -> dict[str, object]:
    return {
        'path': _rel(key.path, root),
        'path_on_release': _rel(key.path_on_release, root),
        'name': key.name,
        'name_line2': key.name_line2,
        'index': key.index,
        'color': _color(key.color),
        'script': key.script,
        'script_on_release': key.script_on_release,
        'binary_array': _hex(key.binary_array),
        'binary_array_on_release': _hex(key.binary_array_on_release),
        'allow_abort': key.allow_abort,
        'dont_repeat': key.dont_repeat,
    }


def _profile_snapshot(profile: duck_objs.dp_profile, root: Path) -> dict[str, object]:
    return {
        'path': _rel(profile.path, root),
        'name': profile.name,
        'bg_color': _color(profile.bg_color),
        'kd_color': _color(profile.kd_color),
        'dim_unused': profile.dim_unused,
        'is_landscape': profile.is_landscape,
        'is_upper_re_halfstep': profile.is_upper_re_halfstep,
        'is_lower_re_halfstep': profile.is_lower_re_halfstep,
        'keylist_len': len(profile.keylist),
        'keys': {str(slot): _key_snapshot(key, root) for slot, key in enumerate(profile.keylist) if key is not None},
    }


def model_snapshot(
    profiles: Sequence[duck_objs.dp_profile], setting: duck_objs.dp_global_settings, root: Path
) -> dict[str, object]:
    """JSON-ready view of the in-memory model, paths relative to ``root``."""
    return {
        'user_header_line_list': list(setting.user_header_line_list),
        'profiles': [_profile_snapshot(p, root) for p in profiles],
    }


def file_entry(data: bytes, rel: str) -> dict[str, object]:
    entry: dict[str, object] = {'sha256': hashlib.sha256(data).hexdigest(), 'size': len(data)}
    if rel.endswith('.dsb'):
        entry['hex'] = data.hex()
        return entry
    try:
        entry['text'] = data.decode('utf-8')
    except UnicodeDecodeError:
        entry['hex'] = data.hex()
    return entry


def tree_snapshot(root: Path, platform_newline_files: Collection[str] = ()) -> dict[str, object]:
    """Every directory and file under ``root``, sorted, byte-exact.

    ``platform_newline_files`` lists relative paths written in text mode with
    the platform newline; their ``os.linesep`` is folded to LF first.
    """
    dirs: list[str] = []
    files: dict[str, object] = {}
    for path in sorted(root.rglob('*')):
        rel = path.relative_to(root).as_posix()
        if path.is_dir():
            dirs.append(rel)
            continue
        data = path.read_bytes()
        if rel in platform_newline_files:
            data = data.replace(os.linesep.encode('ascii'), b'\n')
        files[rel] = file_entry(data, rel)
    return {'dirs': sorted(dirs), 'files': dict(sorted(files.items()))}


_OS_ERROR_PREFIX = re.compile(r"\[(?:WinError|Errno) \d+\] [^:']+:")


def portable_message(message: str, root: Path) -> str:
    """Dialog text with ``root`` as ``<ROOT>/`` and the OS-specific error number and wording folded.

    An ``OSError`` message holds ``repr(path)`` (doubled backslashes on Windows)
    and the OS's own wording, e.g. ``[WinError 183] Cannot create ...:`` versus
    ``[Errno 17] File exists:``; both become ``<os error>:``.
    """
    for form in (repr(str(root))[1:-1], str(root)):
        message = message.replace(form, '<ROOT>')
    for sep in ('\\\\', '\\'):
        message = message.replace('<ROOT>' + sep, '<ROOT>/')
    return _OS_ERROR_PREFIX.sub('<os error>:', message)


def error_snapshot(error: BaseException, root: Path) -> dict[str, object]:
    """Exception type, cause type and message with ``root`` made relative."""
    message = str(error).replace(str(root), '<ROOT>').replace(os.sep, '/')
    cause = error.__cause__
    return {'type': type(error).__name__, 'cause': None if cause is None else type(cause).__name__, 'message': message}


@dataclass(frozen=True)
class SaveCase:
    """One load-then-save run."""

    tree: str
    target: str
    platform_name: str = 'posix_utf8'

    @property
    def golden_name(self) -> str:
        """Relative golden path for this case."""
        return f'save/{self.tree}__{self.target}__{self.platform_name}.json'


def save_case_snapshot(case: SaveCase, out_dir: Path, *, fold_native_newlines: bool = True) -> dict[str, object]:
    """Load ``case.tree``, save it into ``out_dir``, snapshot both.

    For the ``native`` platform the two files written with the platform newline
    are folded to LF (unless ``fold_native_newlines`` is False), so the result
    is comparable with the ``posix_utf8`` golden.
    """
    platform = PLATFORMS[case.platform_name]
    profiles, setting = load_tree(TREES / case.tree, TREE_SOURCES[case.tree], platform)
    try:
        service_save(profiles, str(out_dir), TARGETS[case.target], setting, platform)
    except DuckypadError as e:
        return {'error': error_snapshot(e, out_dir), 'files': tree_snapshot(out_dir) if out_dir.exists() else None}
    newline_files = PLATFORM_NEWLINE_FILES if case.platform_name == 'native' and fold_native_newlines else ()
    return {
        'files': tree_snapshot(out_dir, newline_files),
        'model_after_save': model_snapshot(profiles, setting, out_dir),
    }
