"""Which files of the target a Save could write or delete, by name, before anything is compiled (B110)."""

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from dpconfig.domain.dp_constants import profile_info_dot_txt, user_header_dot_txt
from dpconfig.domain.duck_objs import dp_global_settings, dp_profile
from dpconfig.domain.key_layout import get_appropriate_key_index
from dpconfig.domain.profile_names import folder_key, name_key
from dpconfig.domain.sync_plan import STATE_SPS_NAME, is_duckypad_file, is_protected


__all__ = ['KEY_FILE', 'SaveScope', 'make_save_scope']

KEY_FILE = re.compile(r'key(?P<number>\d+)(?P<release>-release)?\.(?:txt|dsb)')

_KEY_FILE_SUFFIXES = ('.txt', '.dsb', '-release.txt', '-release.dsb')


def _file_key(rel_path: str) -> str:
    """Equal for two paths that may be one file: no case, and no dots or spaces after the folder name (B120)."""
    top, slash, rest = rel_path.partition('/')
    return f'{name_key(top)}{slash}{rest}'.casefold()


@dataclass(frozen=True)
class SaveScope:
    """The model's profile ``folders``, the ``files`` it owns and the ``protected`` paths the sync never deletes (B4).

    Paths are relative to the target, with '/' separators. ``files`` is
    ``_file_key`` texts: on FAT and NTFS a write to ``key1.txt`` lands in ``KEY1.TXT``.
    """

    folders: frozenset[str]
    files: frozenset[str]
    protected: frozenset[str]

    def _is_kept_folder(self, top: str) -> bool:
        """True when ``sync_plan.pair_renamed_dirs`` keeps ``top`` in place instead of removing it."""
        return folder_key(top) in {folder_key(folder) for folder in self.folders}  # dpc-dz4

    def may_touch(self, rel_path: str) -> bool:
        """True when Save could write or delete the file ``rel_path``, whatever the two versions hold."""
        top, _, rest = rel_path.partition('/')
        if not is_duckypad_file(top):
            return False
        if _file_key(rel_path) in self.files:
            return True
        if is_protected(rel_path, self.protected):
            return self._is_deleted_in_skipped_folder(top, rest)
        if rest and self._is_kept_folder(top):
            return '/' not in rest and (is_duckypad_file(rest) or rest.lower() == STATE_SPS_NAME)
        return True

    def _is_deleted_in_skipped_folder(self, top: str, rest: str) -> bool:
        """True for what Save may delete in a skipped folder the model has too.

        Key files, after a question (``stale_key_files``), and the state file (B149).
        """
        is_model_folder = _file_key(top) in {_file_key(folder) for folder in self.folders}
        folded_rest = rest.lower()
        return (
            top in self.protected
            and is_model_folder
            and (folded_rest == STATE_SPS_NAME or KEY_FILE.fullmatch(folded_rest) is not None)
        )

    def may_enter(self, rel_path: str) -> bool:
        """True when Save could touch files in the folder ``rel_path``; sub-folders of a kept one stay as they are."""
        top, _, rest = rel_path.partition('/')
        return is_duckypad_file(top) and not (rest and self._is_kept_folder(top))


def _profile_files(profile: dp_profile, device_type: int) -> Iterator[str]:
    folder = f'profile_{profile.name}'
    yield f'{folder}/config.txt'
    for slot, this_key in enumerate(profile.keylist):
        number = None if this_key is None else get_appropriate_key_index(slot + 1, device_type)
        if number is not None:
            yield from (f'{folder}/key{number}{suffix}' for suffix in _KEY_FILE_SUFFIXES)


def make_save_scope(
    profiles: Sequence[dp_profile],
    settings: dp_global_settings,
    device_type: int,
    protected: frozenset[str],
    *,
    header_file: bool = False,
) -> SaveScope:
    """The scope of saving ``profiles`` to a ``device_type`` target; a key owns its release files even without a script.

    Those are the old files Save may ask to delete (``stale_key_files``).
    """
    root_files = [
        profile_info_dot_txt,
        *([user_header_dot_txt] if settings.user_header_line_list or header_file else []),
    ]
    files = [*root_files, *(path for profile in profiles for path in _profile_files(profile, device_type))]
    return SaveScope(
        folders=frozenset(f'profile_{profile.name}' for profile in profiles),
        files=frozenset(_file_key(path) for path in files),
        protected=protected,
    )
