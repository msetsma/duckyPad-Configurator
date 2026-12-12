"""A snippet: a whole key (``KeyClip``) kept under a name in the app's snippet library (F22d, pure).

Owner decision 6: a snippet is the key as Copy key copies it, its two name lines, its colour,
its options and both scripts, so it fits every model. ``id`` names its file in the library
(``snippet_store``) and never changes; ``name`` is what the user typed and can change.

A name is NFC text without outer spaces, 1 to ``SNIPPET_NAME_MAX`` characters on one line, with no
control, format or surrogate character (``snippet_name``). Names are unique in the library,
compared as ``name_key`` (NFC, case folded): a save or rename to a name another snippet has is
refused (``SnippetError``), so the list never shows two equal names; ``unique_snippets`` drops
the later of two loaded files with one name. The order is by ``name_key``, then by ``id``.
"""

import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass

from dpconfig.domain.domain_errors import DuckypadError
from dpconfig.domain.key_clip import KeyClip


__all__ = [
    'SNIPPET_NAME_MAX',
    'Snippet',
    'SnippetError',
    'check_new_name',
    'name_key',
    'snippet_name',
    'sorted_snippets',
    'unique_snippets',
]

SNIPPET_NAME_MAX = 40  # characters, after the outer spaces are cut


class SnippetError(DuckypadError):
    """A snippet name that is empty, too long, holds a control character or is taken; or a snippet that is gone."""


@dataclass(frozen=True)
class Snippet:
    """A key (``clip``) under ``name``; ``id`` names its file and stays the same for its life."""

    id: str
    name: str
    clip: KeyClip


def snippet_name(text: str) -> str:
    """``text`` in NFC without its outer spaces, as a snippet name; ``SnippetError`` when it cannot be one."""
    name = unicodedata.normalize('NFC', text).strip()
    if not name:
        raise SnippetError('a snippet needs a name')
    if len(name) > SNIPPET_NAME_MAX:
        raise SnippetError(f'a snippet name has at most {SNIPPET_NAME_MAX} characters')
    if any(unicodedata.category(char) in {'Cc', 'Cf', 'Cs', 'Zl', 'Zp'} for char in name):
        raise SnippetError('a snippet name is one line of text')
    return name


def check_new_name(name: str, library: Iterable[Snippet], *, renamed: str | None = None) -> None:
    """``SnippetError`` when a snippet other than ``renamed`` (an id) already has ``name`` (``name_key``)."""
    key = name_key(name)
    for snippet in library:
        if snippet.id != renamed and name_key(snippet.name) == key:
            raise SnippetError(f'a snippet named "{snippet.name}" exists: pick another name')


def name_key(name: str) -> str:
    """What two equal names share: NFC, outer spaces cut, case folded."""
    return unicodedata.normalize('NFC', name).strip().casefold()


def sorted_snippets(library: Iterable[Snippet]) -> tuple[Snippet, ...]:
    """``library`` in the order the list shows it: by ``name_key``, then by id."""
    return tuple(sorted(library, key=lambda snippet: (name_key(snippet.name), snippet.id)))


def unique_snippets(library: Iterable[Snippet]) -> tuple[tuple[Snippet, ...], tuple[Snippet, ...]]:
    """``library`` in list order without a snippet whose name an earlier one has; then the dropped ones."""
    kept: dict[str, Snippet] = {}
    dropped: list[Snippet] = []
    for snippet in sorted_snippets(library):
        if name_key(snippet.name) in kept:
            dropped.append(snippet)
        else:
            kept[name_key(snippet.name)] = snippet
    return tuple(kept.values()), tuple(dropped)
