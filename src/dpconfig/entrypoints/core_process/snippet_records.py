"""The snippet library's commands and its view in ``State`` (F22d).

Part of the message contract: ``protocol`` re-exports every name here, and the TypeScript
types are generated from ``protocol``. A snippet is a whole key under a name, kept in the app's
data folder across restarts (owner decision 6); ``State.snippets`` lists the library.
"""

from typing import Annotated, ClassVar, Literal

from pydantic import Field

from dpconfig.entrypoints.core_process.records import CommandKind, Record


__all__ = [
    'SNIPPET_ID_PATTERN',
    'InsertSnippet',
    'RemoveSnippet',
    'RenameSnippet',
    'SaveSnippet',
    'SnippetId',
    'SnippetView',
]

SNIPPET_ID_PATTERN = r'^[0-9a-f]{32}$'
SnippetId = Annotated[str, Field(pattern=SNIPPET_ID_PATTERN)]
"""A snippet's id (``SnippetView.id``): 32 lower-case hex digits."""


class SnippetView(Record):
    """A snippet as the library lists it: its ``id``, its ``name``, and its key's look.

    ``key_name`` and ``key_name_line2`` are the key's label lines; ``color`` its own colour
    (``#rrggbb``), None for the colour of the profile it goes into.
    """

    id: str
    name: str
    key_name: str | None
    key_name_line2: str | None
    color: str | None


class SaveSnippet(Record):
    """Keep a key in the snippet library as ``snippet_name``: the key in ``slot`` of the selected profile, or with ``slot``
    None the clipboard's key (``State.clipboard``).

    ``snippet_name`` is taken in NFC without its outer spaces; it must be 1 to 40 characters on one line, and no
    other snippet may have it (case ignored). ``invalid`` for a bad or taken name, an empty slot, an empty
    clipboard, a key too large for a snippet file (1 MiB), or a disk error;
    then the library is as it was. A save from the clipboard works with nothing loaded.
    """

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['save_snippet'] = 'save_snippet'
    snippet_name: str
    slot: int | None


class InsertSnippet(Record):
    """Put snippet ``id``'s key in ``slot`` of the selected profile and select it, as ``paste_key`` does.

    A key in ``slot`` is replaced; ``undo_key_edit`` brings it back (``State.key_undo`` kind ``paste``).
    The clipboard does not change. ``invalid`` for an unknown ``id`` or a slot the grid does not show.
    """

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['insert_snippet'] = 'insert_snippet'
    id: SnippetId
    slot: int


class RenameSnippet(Record):
    """Rename snippet ``id`` to ``snippet_name`` (the rules of ``SaveSnippet``). Works with nothing loaded."""

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['rename_snippet'] = 'rename_snippet'
    id: SnippetId
    snippet_name: str


class RemoveSnippet(Record):
    """Delete snippet ``id`` from the library and its file. No undo. Works with nothing loaded."""

    kind: ClassVar[CommandKind] = CommandKind.EDIT
    name: Literal['remove_snippet'] = 'remove_snippet'
    id: SnippetId
