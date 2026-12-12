"""A snippet: a whole key (``KeyClip``) kept under a name in the app's snippet library (F22d, pure).

Owner decision 6: a snippet is the key as Copy key copies it, its two name lines, its colour,
its options and both scripts, so it fits every model. ``id`` names its file in the library
(``snippet_store``) and never changes; ``name`` is what the user typed and can change.

Names are unique in the library, compared without case and outer spaces: a save or rename to a
name another snippet has is refused (``SnippetError``), so the list never shows two equal names.
The order is by name without case, then by ``id``.
"""

import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass

from dpconfig.domain.domain_errors import DuckypadError
from dpconfig.domain.key_clip import KeyClip


__all__ = ['SNIPPET_NAME_MAX', 'Snippet', 'SnippetError', 'check_new_name', 'snippet_name', 'sorted_snippets']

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
    """``text`` without its outer spaces, as a snippet name; ``SnippetError`` when it cannot be one."""
    name = text.strip()
    if not name:
        raise SnippetError('a snippet needs a name')
    if len(name) > SNIPPET_NAME_MAX:
        raise SnippetError(f'a snippet name has at most {SNIPPET_NAME_MAX} characters')
    if any(unicodedata.category(char) in {'Cc', 'Cf', 'Zl', 'Zp'} for char in name):
        raise SnippetError('a snippet name is one line of text')
    return name


def check_new_name(name: str, library: Iterable[Snippet], *, renamed: str | None = None) -> None:
    """``SnippetError`` when a snippet other than ``renamed`` (an id) already has ``name``, case ignored."""
    folded = name.casefold()
    for snippet in library:
        if snippet.id != renamed and snippet.name.strip().casefold() == folded:
            raise SnippetError(f'a snippet named "{snippet.name}" exists: pick another name')


def sorted_snippets(library: Iterable[Snippet]) -> tuple[Snippet, ...]:
    """``library`` in the order the list shows it: by name without case, then by id."""
    return tuple(sorted(library, key=lambda snippet: (snippet.name.casefold(), snippet.id)))
