"""Which files of the target a Save could write or delete, by name, before anything is compiled (B110)."""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from dpconfig.domain.dp_constants import profile_info_dot_txt, user_header_dot_txt
from dpconfig.domain.duck_objs import dp_global_settings, dp_profile
from dpconfig.domain.key_layout import get_appropriate_key_index
from dpconfig.domain.sync_plan import STATE_SPS_NAME, is_duckypad_file, is_protected


__all__ = ['SaveScope', 'make_save_scope']

_KEY_FILE_SUFFIXES = ('.txt', '.dsb', '-release.txt', '-release.dsb')


@dataclass(frozen=True)
class SaveScope:
    """The model's profile ``folders``, the ``files`` it owns and the ``protected`` paths the sync never deletes (B4).

    Paths are relative to the target, with '/' separators. ``files`` is
    casefolded: on FAT and NTFS a write to ``key1.txt`` lands in ``KEY1.TXT``.
    """

    folders: frozenset[str]
    files: frozenset[str]
    protected: frozenset[str]

    def may_touch(self, rel_path: str) -> bool:
        """True when Save could write or delete the file ``rel_path``, whatever the two versions hold."""
        top, _, rest = rel_path.partition('/')
        if not is_duckypad_file(top):
            return False
        if rel_path.casefold() in self.files:
            return True
        if is_protected(rel_path, self.protected):
            return False
        if top in self.folders and rest:
            return is_duckypad_file(rest) or rest == STATE_SPS_NAME
        return True

    def may_enter(self, rel_path: str) -> bool:
        """True when Save could touch files in the folder ``rel_path``; sub-folders of a kept one stay as they are."""
        top, _, rest = rel_path.partition('/')
        return is_duckypad_file(top) and not (rest and top in self.folders)


def _profile_files(profile: dp_profile, device_type: int) -> Iterator[str]:
    folder = f'profile_{profile.name}'
    yield f'{folder}/config.txt'
    for slot, this_key in enumerate(profile.keylist):
        number = None if this_key is None else get_appropriate_key_index(slot + 1, device_type)
        if number is not None:
            yield from (f'{folder}/key{number}{suffix}' for suffix in _KEY_FILE_SUFFIXES)


def make_save_scope(
    profiles: Sequence[dp_profile], settings: dp_global_settings, device_type: int, protected: frozenset[str]
) -> SaveScope:
    """The scope of saving ``profiles`` to a ``device_type`` target; a key owns its release files even without a script.

    Those are the old files Save may ask to delete (``stale_key_files``).
    """
    root_files = [profile_info_dot_txt, *([user_header_dot_txt] if settings.user_header_line_list else [])]
    files = [*root_files, *(path for profile in profiles for path in _profile_files(profile, device_type))]
    return SaveScope(
        folders=frozenset(f'profile_{profile.name}' for profile in profiles),
        files=frozenset(path.casefold() for path in files),
        protected=protected,
    )
