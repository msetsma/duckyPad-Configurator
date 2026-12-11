"""Old key files a Save would revive, and the dialog text that asks about them (B4).

Save keeps on the device every path the load skipped (``load_report``), for
example ``profile_X/key3-release.dsb`` left by an old key 3 that has no ``z3``
line in ``config.txt``. When the user then assigns key 3 in the app, Save
writes ``z3``, ``key3.txt`` and ``key3.dsb`` but no release files (the new key
has no on-release script), so the kept ``key3-release.dsb`` would belong to the
new key and the firmware may run the old on-release macro.

``find_stale`` lists those files: protected key files in a profile folder
where the new model tree holds the same key number, that the model tree does
not hold itself (files the model writes are overwritten by the sync anyway,
see ``LoadReport.released_by``).

A protected profile folder was not loaded at all, for example the rest of a
stopped Save. When the model now has a folder of that name, Save lists it, and
the firmware runs every ``key<N>.dsb`` it finds in it. So every key file in it
that the model does not write is stale, also for a key the model does not have.

A file may be only a placeholder in the mirror of a 2020's card (``stopped_save``).
The copy made before the sync leaves it out, so the question says so (B148).

``release`` gives the protected set without the stale files, so a new plan
deletes them and nothing else.
"""

import logging
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from dpconfig.adapters import stopped_save
from dpconfig.domain.profile_names import same_folder
from dpconfig.domain.save_scope import KEY_FILE
from dpconfig.service_layer.ui_ports import Buttons


__all__ = ['MAX_LISTED', 'STALE_BUTTONS', 'STALE_TITLE', 'StaleKeyFile', 'find_stale', 'release', 'stale_question_text']

_logger = logging.getLogger(__name__)

STALE_TITLE = 'Delete old key files?'
# No keeps the files and goes on writing (D17).
STALE_BUTTONS = Buttons(yes='Delete old files', no='Keep them', danger=True)
MAX_LISTED = 12
PROFILE_DIR_PREFIX = 'profile_'
_MODEL_KEY_FILES = ('key{}.txt', 'key{}.dsb')

_HEADER = (
    'The {target} still holds old key files that the app did not load, in profiles this Save writes. '
    'Save keeps them unless you say otherwise:'
)
_RISK = 'If they stay, the duckyPad may run the old macro when that key is pressed or released.'
_ANSWERS = (
    f'{STALE_BUTTONS.yes}: delete them from the {{target}}.{{copies}}\n'
    f'{STALE_BUTTONS.no}: Save will not ask about these files again until the next load.'
)
_IN_COPY = ' They are in the copy of the {target} this Save makes first.'
_NOT_IN_COPY = (
    '\nNot in the copy of the {target} this Save makes first: {files}. An earlier Save stopped while it changed them, '
    'so only the copy that Save made first can hold their old content: '
    'a backup folder whose name ends in "_device_before_save".'
)
_OTHERS_IN_COPY = ' The other files are in the copy this Save makes first.'


@dataclass(frozen=True)
class StaleKeyFile:
    """A protected key file on the device that the firmware would run for key ``key_number`` after this Save.

    ``is_unknown``: the mirror has only a placeholder, so this Save's copy of the device leaves the file out.
    """

    path: str
    profile: str
    key_number: int
    is_release: bool
    is_unknown: bool = False

    @property
    def label(self) -> str:
        """What the file is, as the dialog names it."""
        return 'old on-release macro' if self.is_release else 'old macro'


def _profile_name(folder: str) -> str:
    return folder[len(PROFILE_DIR_PREFIX) :] if folder.lower().startswith(PROFILE_DIR_PREFIX) else folder


def _model_has_key(model_folder: Path, key_number: int) -> bool:
    return any((model_folder / pattern.format(key_number)).is_file() for pattern in _MODEL_KEY_FILES)


def _names(root: Path) -> list[str]:
    return [entry.name for entry in root.iterdir()] if root.is_dir() else []


def _model_folder(folder: str, protected: Collection[str], device_root: Path, model_root: Path) -> Path | None:
    """The model's folder that Save writes into the device folder ``folder``, also under another spelling (B118).

    Under another spelling only when the device takes both names for one folder,
    or has only ``folder`` and it was loaded (the sync then renames it).
    """
    if (model_root / folder).is_dir():
        return model_root / folder
    name = same_folder(folder, _names(model_root))
    if name is None:
        return None
    on_device = device_root / name
    if on_device.is_dir() and (device_root / folder).is_dir():
        is_same = on_device.samefile(device_root / folder)
    else:
        is_same = folder not in protected
    return model_root / name if is_same else None


def _is_unknown(path: Path) -> bool:
    try:
        return stopped_save.is_placeholder(path)
    except OSError as e:
        _logger.warning('%s cannot be read; the copy before the sync will refuse it: %s', path, e)
        return False


def _as_stale(rel_path: str, protected: Collection[str], device_root: Path, model_root: Path) -> StaleKeyFile | None:
    """``rel_path`` (``profile_X/keyN...``) as a stale file, or None when the model does not revive it."""
    folder, _, name = rel_path.partition('/')
    match = KEY_FILE.fullmatch(name)
    if match is None or '/' in name or not folder.lower().startswith(PROFILE_DIR_PREFIX):
        return None
    model_folder = _model_folder(folder, protected, device_root, model_root)
    if model_folder is None or not (device_root / rel_path).is_file() or (model_folder / name).is_file():
        return None
    key_number = int(match['number'])
    if folder not in protected and not _model_has_key(model_folder, key_number):
        return None
    return StaleKeyFile(
        rel_path,
        _profile_name(folder),
        key_number,
        is_release=match['release'] is not None,
        is_unknown=_is_unknown(device_root / rel_path),
    )


def _candidates(protected: Collection[str], device_root: Path, model_root: Path) -> list[str]:
    """Protected files one level inside a profile folder, plus the files of protected folders the model also has."""
    paths: set[str] = set()
    for item in protected:
        if '/' in item:
            paths.add(item)
        elif (device_root / item).is_dir() and _model_folder(item, protected, device_root, model_root) is not None:
            paths.update(f'{item}/{entry.name}' for entry in (device_root / item).iterdir())
    return sorted(paths)


def find_stale(protected: Collection[str], device_root: str, model_root: str) -> tuple[StaleKeyFile, ...]:
    """Protected key files under ``device_root`` that the model tree at ``model_root`` would revive, sorted by path.

    Empty when the model tree does not exist (nothing was written).
    """
    device, model = Path(device_root), Path(model_root)
    if not protected or not model.is_dir():
        return ()
    found = (_as_stale(path, protected, device, model) for path in _candidates(protected, device, model))
    return tuple(item for item in found if item is not None)


def _folder_entries(device_root: Path, folder: str, dropped: frozenset[str]) -> set[str]:
    """Every entry of the device folder ``folder`` except ``dropped``, as protected paths."""
    entries = {f'{folder}/{entry.name}' for entry in (device_root / folder).iterdir()}
    return entries - dropped


def release(protected: Collection[str], paths: Iterable[str], device_root: str) -> frozenset[str]:
    """``protected`` without ``paths``, so a new plan deletes those files and keeps everything else.

    A path inside a protected folder replaces the folder with its other entries
    on the device (``device_root``), each still protected.
    """
    dropped = frozenset(paths)
    kept = set(protected) - dropped
    for folder in {item for item in kept if any(path.startswith(item + '/') for path in dropped)}:
        kept.discard(folder)
        kept |= _folder_entries(Path(device_root), folder, dropped)
    return frozenset(kept)


def _entries(stale: Sequence[StaleKeyFile]) -> list[str]:
    """One line per profile, key and kind, naming its files."""
    grouped: dict[tuple[str, int, str], list[str]] = {}
    for item in stale:
        grouped.setdefault((item.profile, item.key_number, item.label), []).append(item.path.rpartition('/')[2])
    return [
        f'Profile {profile}, key {number}: {label} ({", ".join(names)})'
        for (profile, number, label), names in sorted(grouped.items())
    ]


def _copies_text(stale: Sequence[StaleKeyFile], target: str, limit: int) -> str:
    """Which copy of the target holds the files that ``STALE_BUTTONS.yes`` deletes."""
    unknown = [item.path for item in stale if item.is_unknown]
    if not unknown:
        return _IN_COPY.format(target=target)
    files = ', '.join(unknown[:limit])
    if len(unknown) > limit:
        files += f' and {len(unknown) - limit} more'
    others = _OTHERS_IN_COPY if len(unknown) < len(stale) else ''
    return _NOT_IN_COPY.format(target=target, files=files) + others


def stale_question_text(stale: Sequence[StaleKeyFile], target: str = 'duckyPad', limit: int = MAX_LISTED) -> str:
    """The question for ``stale`` (``target``: 'duckyPad' or 'folder'), the list cut at ``limit``."""
    entries = _entries(stale)
    shown = [f'- {entry}' for entry in entries[:limit]]
    hidden = len(entries) - limit
    if hidden > 0:
        shown.append(f'...and {hidden} more')
    answers = _ANSWERS.format(target=target, copies=_copies_text(stale, target, limit))
    sections = ['\n'.join([_HEADER.format(target=target), *shown]), _RISK, answers]
    return '\n\n'.join(sections)
