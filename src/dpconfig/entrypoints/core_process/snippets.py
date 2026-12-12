"""The snippet library's commands (F22d): save, insert, rename and remove a snippet.

A snippet is a whole key under a name (owner decision 6), kept as one file per snippet by
``snippet_store``. The core loads the library at start (``load_library``) into
``EditorView.snippets`` (again when the gate of a core that waited for the one-core lock opens,
as the core that held it may have changed it) and changes it only after its file was written or deleted, so the list
the UI sees is what a restart loads.

``insert_snippet`` goes through ``Editor.paste``, the path of ``paste_key``: the key replaces
the slot's, is selected, gets compiled and checked as any key, and ``undo_key_edit`` undoes it.
Insert and a save from a slot read the model, so they are refused while the edit controls
are off (``Editor.guarded``); a save from the clipboard, a rename and a remove touch only the
library and work with nothing loaded.

Names are unique, case ignored (``snippet.check_new_name``): a save or a rename to a taken name
is ``invalid`` and the user picks another. A refused command changes neither the library nor its files.
"""

from collections.abc import Callable, Mapping
from dataclasses import replace
from typing import Any

from dpconfig.adapters.console_log import console
from dpconfig.domain.key_clip import KeyClip, KeyClipError, copy_key
from dpconfig.domain.snippet import (
    Snippet,
    SnippetError,
    check_new_name,
    snippet_name,
    sorted_snippets,
    unique_snippets,
)
from dpconfig.entrypoints.core_process.editor import NOTHING_TO_EDIT_TEXT, Editor, InvalidCommandError
from dpconfig.entrypoints.core_process.key_clipboard import EMPTY_CLIPBOARD_TEXT
from dpconfig.entrypoints.core_process.protocol import (
    InsertSnippet,
    Record,
    RemoveSnippet,
    RenameSnippet,
    SaveSnippet,
    SnippetView,
)
from dpconfig.entrypoints.core_process.snippet_store import SnippetStore, new_snippet_id
from dpconfig.service_layer.ui_text import rgb_to_hex


__all__ = ['SnippetCommands', 'load_library', 'snippet_views']


def load_library(store: SnippetStore) -> tuple[Snippet, ...]:
    """The library at core start, in list order; a bad file is skipped (``SnippetStore.load``).

    Of two files with one name (``snippet.name_key``: a copied file), the later is skipped with a
    WARNING and stays on disk, so the list never shows a name twice.
    """
    library, dropped = unique_snippets(store.load())
    for snippet in dropped:
        console.warning('snippets: skipped %s.json: another snippet is named %r', snippet.id, snippet.name)
    console.info('snippets: %d loaded from %s', len(library), store.folder)
    return library


def snippet_views(library: tuple[Snippet, ...]) -> tuple[SnippetView, ...]:
    """``State.snippets``: each snippet's id, name and key look, in list order."""
    return tuple(
        SnippetView(
            id=snippet.id,
            name=snippet.name,
            key_name=snippet.clip.name,
            key_name_line2=snippet.clip.name_line2,
            color=None if snippet.clip.color is None else rgb_to_hex(snippet.clip.color),
        )
        for snippet in library
    )


class SnippetCommands:
    """The handlers of the snippet commands over the core's ``Editor`` and the snippet files in ``store``."""

    def __init__(self, editor: Editor, store: SnippetStore) -> None:
        self._editor = editor
        self._store = store

    def handlers(self) -> Mapping[type[Record], Callable[[Any], object]]:
        return {
            SaveSnippet: self._save,
            InsertSnippet: self._editor.guarded(self._insert),
            RenameSnippet: self._rename,
            RemoveSnippet: self._remove,
        }

    @property
    def _library(self) -> tuple[Snippet, ...]:
        return self._editor.view.snippets

    def _find(self, snippet_id: str) -> Snippet:
        found = next((snippet for snippet in self._library if snippet.id == snippet_id), None)
        if found is None:
            raise InvalidCommandError(f'there is no snippet {snippet_id}')
        return found

    def _name(self, text: str, renamed: str | None = None) -> str:
        try:
            name = snippet_name(text)
            check_new_name(name, self._library, renamed=renamed)
        except SnippetError as e:
            raise InvalidCommandError(str(e)) from e
        return name

    def _keep(self, snippet: Snippet, others: tuple[Snippet, ...]) -> None:
        """Write ``snippet``'s file, then show it with ``others``; ``invalid`` (nothing changed) on a disk error."""
        try:
            self._store.write(snippet)
        except SnippetError as e:
            raise InvalidCommandError(str(e)) from e
        self._editor.view.snippets = sorted_snippets((*others, snippet))

    def _save(self, command: SaveSnippet) -> None:
        name = self._name(command.snippet_name)
        if command.slot is None:
            clip = self._editor.app.session.clipboard
            if clip is None:
                raise InvalidCommandError(EMPTY_CLIPBOARD_TEXT)
        else:
            clip = self._slot_clip(command.slot)
        snippet = Snippet(id=new_snippet_id(), name=name, clip=clip)
        self._keep(snippet, self._library)
        console.info('snippets: saved %r as %s', name, snippet.id)

    def _slot_clip(self, slot: int) -> KeyClip:
        """The key in ``slot`` of the selected profile, as ``copy_key`` copies it; refused while nothing is editable."""
        if not self._editor.view.editable:
            raise InvalidCommandError(NOTHING_TO_EDIT_TEXT)
        profile, shown = self._editor.clip_target(slot)
        try:
            return copy_key(profile, shown)
        except KeyClipError as e:
            raise InvalidCommandError(str(e)) from e

    def _insert(self, command: InsertSnippet) -> None:
        self._editor.paste(command.slot, self._find(command.id).clip)

    def _rename(self, command: RenameSnippet) -> None:
        snippet = self._find(command.id)
        name = self._name(command.snippet_name, renamed=snippet.id)
        others = tuple(other for other in self._library if other.id != snippet.id)
        self._keep(replace(snippet, name=name), others)
        console.info('snippets: renamed %s to %r', snippet.id, name)

    def _remove(self, command: RemoveSnippet) -> None:
        snippet = self._find(command.id)
        try:
            self._store.delete(snippet.id)
        except SnippetError as e:
            raise InvalidCommandError(str(e)) from e
        self._editor.view.snippets = tuple(other for other in self._library if other.id != snippet.id)
        console.info('snippets: removed %s', snippet.id)
