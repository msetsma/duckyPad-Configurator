"""Profile name rules, without Tk: clashes (B12) and length (B105).

Each profile is saved to the folder ``profile_<name>``. The duckyPad's SD card
(FAT) and the default Windows and macOS file systems ignore letter case, so two
names that differ only in case name one folder, and Save failed on ``mkdir``
after it had written ``profile_info.txt``. Windows and FAT also drop trailing
dots and spaces from a folder name. These rules treat names that are equal
ignoring case and trailing dots or spaces as one name on every OS, so a tree saved on Linux still
fits on the card.

``is_name_taken`` is the check for one new or changed name (Rename now; New
and Duplicate in ``profile_list_flow``, Import in ``save_flow`` (step 7.12)). ``find_name_clashes``
and ``clash_text`` let Save refuse a model with clashing names before it
writes anything. ``find_long_names`` does the same for names too long to load.
"""

from collections.abc import Sequence

from dpconfig.domain.dp_constants import MAX_PROFILE_NAME_LEN


__all__ = ['clash_text', 'find_long_names', 'find_name_clashes', 'is_name_taken', 'name_key']


def name_key(name: str) -> str:
    """The form two names are compared in: equal keys name the same profile folder.

    ``lower`` (not ``casefold``, which joins names such as 'ß' and 'ss' that the
    file systems keep apart). Trailing dots and spaces are dropped because
    Windows and the card's FAT drop them from a folder name.
    """
    return name.rstrip('. ').lower()


def is_name_taken(name: str, names: Sequence[str], skip_index: int | None = None) -> bool:
    """True when ``name`` clashes with one of ``names``, ignoring ``names[skip_index]``.

    Rename passes the renamed profile's index, so a profile may change the case
    of its own name.
    """
    key = name_key(name)
    return any(name_key(other) == key for index, other in enumerate(names) if index != skip_index)


def find_name_clashes(names: Sequence[str]) -> tuple[tuple[str, ...], ...]:
    """Each group of two or more ``names`` that clash, in the order the groups first appear."""
    keys = [name_key(name) for name in names]
    groups = (
        tuple(name for name, key in zip(names, keys, strict=True) if key == first) for first in dict.fromkeys(keys)
    )
    return tuple(group for group in groups if len(group) > 1)


def find_long_names(names: Sequence[str]) -> tuple[str, ...]:
    """The ``names`` no duckyPad loads: more than ``MAX_PROFILE_NAME_LEN`` UTF-8 bytes (B105)."""
    return tuple(name for name in names if len(name.encode('utf-8', 'surrogatepass')) > MAX_PROFILE_NAME_LEN)


def clash_text(clashes: Sequence[Sequence[str]]) -> str:
    """The dialog text for clashing names: one line per group."""
    lines = '\n'.join(', '.join(group) for group in clashes)
    return (
        'Two or more profiles have the same name. Upper and lower case count as the same.\n\n'
        f'{lines}\n\n'
        'Rename them and save again.'
    )
