"""Profile name rules: clashes (B12), length (B105), letters (B180) and dots or spaces at the end (B120).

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
writes anything. ``find_long_names`` does the same for names too long to load,
``find_non_ascii_names`` for names with a character a duckyPad does not load,
``find_untrimmed_names`` for names the card stores without their end.
``drop_invalid_characters`` is the one rule for the characters a folder name
cannot hold: New, Duplicate and Rename drop them, Import refuses a name with one (B191).

``folder_key`` is stricter than ``name_key``: equal keys are one folder on every
FAT card, whatever its code page. The load and the sync use it to find the folder
of a profile under another spelling (B118, B120).
"""

from collections.abc import Iterable, Sequence

from dpconfig.domain.dp_constants import MAX_PROFILE_NAME_LEN


__all__ = [
    'INVALID_FILENAME_CHARACTERS',
    'clash_text',
    'drop_invalid_characters',
    'find_long_names',
    'find_name_clashes',
    'find_non_ascii_names',
    'find_untrimmed_names',
    'folder_key',
    'is_name_taken',
    'name_key',
    'same_folder',
    'trim_name',
]

INVALID_FILENAME_CHARACTERS = frozenset({'<', '>', ':', '"', '/', '\\', '|', '?', '*'})


def drop_invalid_characters(name: str) -> str:
    """``name`` without the characters a folder name cannot hold on Windows or the card's FAT."""
    return ''.join(char for char in name if char not in INVALID_FILENAME_CHARACTERS)


def trim_name(name: str) -> str:
    """``name`` without the dots and spaces at its end, which Windows and the card's FAT drop (B120)."""
    return name.rstrip('. ')


def folder_key(name: str) -> str:
    """Names with equal keys are one folder on a FAT card: no dots or spaces at the end, ASCII letters in lower case.

    Other letters stay: which of them the firmware folds depends on its code page.
    """
    return ''.join(char.lower() if char.isascii() else char for char in trim_name(name))


def same_folder(name: str, names: Iterable[str]) -> str | None:
    """``name`` when ``names`` holds it, else the only one of ``names`` with its ``folder_key``, else None."""
    others = frozenset(names)
    if name in others:
        return name
    found = [other for other in others if folder_key(other) == folder_key(name)]
    return found[0] if len(found) == 1 else None


def name_key(name: str) -> str:
    """The form two names are compared in: equal keys name the same profile folder.

    ``lower`` (not ``casefold``, which joins names such as 'ß' and 'ss' that the
    file systems keep apart). Trailing dots and spaces are dropped because
    Windows and the card's FAT drop them from a folder name.
    """
    return trim_name(name).lower()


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


def find_non_ascii_names(names: Sequence[str]) -> tuple[str, ...]:
    """The ``names`` with a character outside printable ASCII, which the Pro does not load (B180).

    New, Duplicate and Rename keep only these characters (``profile_store.clean_input``); a name read
    from disk keeps whatever it had.
    """
    return tuple(name for name in names if not all(' ' <= char <= '~' for char in name))


def find_untrimmed_names(names: Sequence[str]) -> tuple[str, ...]:
    """The ``names`` that end in a dot or a space: their folder has another name on the card (B120)."""
    return tuple(name for name in names if name != trim_name(name))


def clash_text(clashes: Sequence[Sequence[str]]) -> str:
    """The dialog text for clashing names: one line per group."""
    lines = '\n'.join(', '.join(group) for group in clashes)
    return (
        'Two or more profiles have the same name. Upper and lower case count as the same.\n\n'
        f'{lines}\n\n'
        'Rename them and save again.'
    )
