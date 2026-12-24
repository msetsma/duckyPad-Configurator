"""What a profile-tree load skipped (B4).

Save makes the device equal to the in-memory model, and the loader does not
read everything on the card: profile folders missing from
``profile_info.txt``, key files with no ``z<N>`` line in ``config.txt``,
``config.txt`` lines it cannot parse, and names it does not know. Before the
data-loss pass (B4) the sync deleted all of that. A key whose script file
cannot be read is left out of the model too (B57): its files are listed and
its ``config.txt`` lines are lost lines.

``scan_load`` lists, after a load, every path under the tree root that the
sync would delete although the model never held it. The sync keeps those
paths (``sync_scan.get_file_sync_ops(protected=...)``) and the GUI tells the
user about them once (``load_notice``). Lines of ``config.txt`` and
``profile_info.txt`` that were not loaded are listed too: Save rewrites both
files from the model, so those lines are not written back.

Paths are POSIX, relative to the tree root (``profile_X/key3.txt``).
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from enum import Enum
from pathlib import Path

from dpconfig.adapters import profile_reader
from dpconfig.domain.dp_constants import MAX_KEY_COUNT, profile_info_dot_txt, user_header_dot_txt
from dpconfig.domain.duck_objs import dp_profile
from dpconfig.domain.key_layout import DP20_TO_DP24_LOOKUP_0IDX
from dpconfig.domain.sync_plan import is_duckypad_file


__all__ = ['LoadReport', 'LostLine', 'SkipReason', 'SkippedPath', 'follow', 'scan_load']

CONFIG_FILE_NAME = 'config.txt'
PROFILE_DIR_PREFIX = 'profile_'
_ROOT_MODEL_FILES = frozenset({profile_info_dot_txt, user_header_dot_txt})
_KEY_FILE = re.compile(r'key(\d+)(?:-release)?\.(?:txt|dsb)')


class SkipReason(Enum):
    """Why a path on the card is not part of the loaded model."""

    UNLISTED_PROFILE = 'profile folder not loaded'
    KEY_NOT_LOADED = 'key file with no key in config.txt'
    UNRECOGNIZED = 'not a file this app reads'
    UNREADABLE = 'file could not be read'


def follow(path: str, renamed: Mapping[str, str]) -> str:
    """``path`` after the top folders in ``renamed`` got their new names."""
    top, slash, rest = path.partition('/')
    return f'{renamed.get(top, top)}{slash}{rest}'


@dataclass(frozen=True)
class SkippedPath:
    """A file or folder the load left out; the sync never deletes it."""

    path: str
    reason: SkipReason


@dataclass(frozen=True)
class LostLine:
    """A line of ``config.txt`` or ``profile_info.txt`` the load did not use.

    Save rewrites the file from the model, so the line is not written back.
    """

    file: str
    line_number: int
    text: str


@dataclass(frozen=True)
class LoadReport:
    """Everything one load skipped. Empty for a tree the app wrote itself."""

    skipped: tuple[SkippedPath, ...] = ()
    lost_lines: tuple[LostLine, ...] = ()

    @property
    def protected_paths(self) -> frozenset[str]:
        """Relative paths the sync must not delete (folders cover everything inside)."""
        return frozenset(item.path for item in self.skipped)

    @property
    def unlisted_folders(self) -> frozenset[str]:
        """The profile folders on disk that no loaded profile came from."""
        return frozenset(item.path for item in self.skipped if item.reason is SkipReason.UNLISTED_PROFILE)

    @property
    def is_empty(self) -> bool:
        """True when the load skipped nothing."""
        return not self.skipped and not self.lost_lines

    def with_skipped(self, item: SkippedPath) -> 'LoadReport':
        """A copy that also lists ``item``."""
        return replace(self, skipped=(*self.skipped, item))

    def following(self, renamed: Mapping[str, str]) -> 'LoadReport':
        """A copy whose paths follow the top folders that a Save ``renamed``, {old name: new name} (B118)."""
        return replace(self, skipped=tuple(replace(item, path=follow(item.path, renamed)) for item in self.skipped))

    def released_by(self, model_root: str) -> 'LoadReport':
        """A copy without the skipped files that the model tree at ``model_root`` also holds.

        After a sync from that tree the device holds the model's version of
        such a file: the unread original is gone, so the path is no longer
        protected and a later Save may delete it (a key added in a slot that
        had an orphan file, then removed again). Folders stay protected: their
        other unread files are still on the device. Lost lines are kept.
        """
        root = Path(model_root)
        kept = tuple(item for item in self.skipped if not (root / item.path).is_file())
        return replace(self, skipped=kept)


def _is_key_loaded(profile: dp_profile, key_number: int, *, is_dir_for_dp24: bool) -> bool:
    """True when key ``key_number`` (1-based, as on disk) is in the model after the load."""
    slot = key_number - 1
    if not 0 <= slot < MAX_KEY_COUNT or profile.keylist[slot] is None:
        return False
    return is_dir_for_dp24 or slot in DP20_TO_DP24_LOOKUP_0IDX


def _profile_file_skip(profile: dp_profile, name: str, *, is_dir_for_dp24: bool) -> SkipReason | None:
    if name in profile.unreadable_key_files:
        return SkipReason.UNREADABLE
    if not is_duckypad_file(name) or name == CONFIG_FILE_NAME:
        return None
    match = _KEY_FILE.fullmatch(name)
    if match is None:
        return SkipReason.UNRECOGNIZED
    key_number = int(match[1])
    if _is_key_loaded(profile, key_number, is_dir_for_dp24=is_dir_for_dp24):
        return None
    if 1 <= key_number <= MAX_KEY_COUNT:
        return SkipReason.KEY_NOT_LOADED
    return SkipReason.UNRECOGNIZED


def _scan_profile_dir(folder: Path, profile: dp_profile, *, is_dir_for_dp24: bool) -> list[SkippedPath]:
    """Files in a loaded profile folder that the sync would delete although the model never held them.

    Sub-folders are left out: the sync never deletes a sub-folder of a kept
    profile. One named like a key file is listed as unreadable (B57).
    """
    skipped: list[SkippedPath] = []
    for entry in sorted(folder.iterdir(), key=lambda p: p.name):
        if entry.is_dir() and entry.name not in profile.unreadable_key_files:
            continue
        reason = _profile_file_skip(profile, entry.name, is_dir_for_dp24=is_dir_for_dp24)
        if reason is not None:
            skipped.append(SkippedPath(f'{folder.name}/{entry.name}', reason))
    return skipped


def _root_skip(entry: Path, loaded_dirs: frozenset[str]) -> SkipReason | None:
    name = entry.name
    if not is_duckypad_file(name) or name.lower() in _ROOT_MODEL_FILES:
        return None
    if entry.is_dir():
        if name in loaded_dirs:
            return None
        if name.lower().startswith(PROFILE_DIR_PREFIX):
            return SkipReason.UNLISTED_PROFILE
    return SkipReason.UNRECOGNIZED


def _config_lost_lines(folder_name: str, profile: dp_profile) -> list[LostLine]:
    rel = f'{folder_name}/{CONFIG_FILE_NAME}'
    return [LostLine(rel, number, text) for number, text in profile.unparsed_config_lines]


def _profile_info_lost_lines(root: Path) -> list[LostLine]:
    path = root / profile_info_dot_txt
    if not path.is_file():
        return []
    return [LostLine(profile_info_dot_txt, n, text) for n, text in profile_reader.read_profile_order_skips(str(path))]


def scan_load(root_path: str, profiles: Sequence[dp_profile], *, is_dir_for_dp24: bool) -> LoadReport:
    """Compare the tree at ``root_path`` with the ``profiles`` loaded from it.

    ``profiles`` must be fresh from ``profile_reader.build_profile`` (before the
    2020 -> Pro key conversion): ``path`` is the folder each was read from and
    the key list uses the slot numbers on disk.
    """
    root = Path(root_path)
    loaded = {Path(p.path).name: p for p in profiles if p.path is not None}
    loaded_dirs = frozenset(loaded)
    skipped: list[SkippedPath] = []
    lost_lines = _profile_info_lost_lines(root)
    for entry in sorted(root.iterdir(), key=lambda p: p.name):
        reason = _root_skip(entry, loaded_dirs)
        if reason is not None:
            skipped.append(SkippedPath(entry.name, reason))
    for folder_name, profile in sorted(loaded.items()):
        if is_duckypad_file(folder_name):
            skipped += _scan_profile_dir(root / folder_name, profile, is_dir_for_dp24=is_dir_for_dp24)
        lost_lines += _config_lost_lines(folder_name, profile)
    return LoadReport(skipped=tuple(skipped), lost_lines=tuple(lost_lines))
