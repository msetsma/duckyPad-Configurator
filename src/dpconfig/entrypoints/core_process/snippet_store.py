"""The snippet library on disk (F22d): one JSON file per snippet in ``<app data>/snippets/``.

A file is ``<id>.json``, where ``id`` is 32 lower-case hex digits (``new_snippet_id``), so its
name is safe on Windows, macOS and Linux whatever the snippet is called; the name is inside the
file. ``SnippetFile`` is the Pydantic model of a file, the boundary: a file is read only through
it, and a file it refuses is never trusted.

``load`` never fails: a file that is not ``<id>.json``, cannot be read, is larger than
``MAX_FILE_BYTES``, is not JSON or does not fit ``SnippetFile`` is skipped with a WARNING
log line, and a folder that cannot be listed gives an empty library (WARNING too); a missing
folder is an empty library. ``write`` is atomic: the JSON goes to a temp file in the folder,
which then replaces ``<id>.json`` (``os.replace``), so a crash leaves the old file or the new
one, never half of one. ``write`` and ``delete`` raise ``SnippetError`` for an OS error, and then
the library on disk is as it was.

The store keeps no state: the core keeps the loaded library (``EditorView.snippets``).
"""

import os
import re
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from dpconfig.adapters.console_log import console
from dpconfig.domain.key_clip import KeyClip
from dpconfig.domain.snippet import SNIPPET_NAME_MAX, Snippet, SnippetError
from dpconfig.entrypoints.core_process.snippet_records import SNIPPET_ID_PATTERN


__all__ = ['FORMAT', 'MAX_FILE_BYTES', 'SnippetFile', 'SnippetKey', 'SnippetStore', 'new_snippet_id']

FORMAT = 1  # the file format; a file of another format is skipped
MAX_FILE_BYTES = 1024 * 1024  # a larger file is skipped unread
_ID = re.compile(SNIPPET_ID_PATTERN)
_SUFFIX = '.json'
_MAX_SCRIPT = 256 * 1024  # characters
_ONE_LINE = r'^[^\x00-\x1f\x7f]*$'  # a key name line goes into config.txt as one line

Channel = Annotated[int, Field(ge=0, le=255)]
NameLine = Annotated[str, Field(max_length=64, pattern=_ONE_LINE)]
SnippetName = Annotated[str, Field(min_length=1, max_length=SNIPPET_NAME_MAX, pattern=_ONE_LINE)]
Script = Annotated[str, Field(max_length=_MAX_SCRIPT)]


class _Strict(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True, strict=True)


class SnippetKey(_Strict):
    """The key of a snippet file: ``KeyClip``'s fields, the colour as ``[r, g, b]`` or null (the profile's)."""

    name: NameLine | None
    name_line2: NameLine | None
    color: tuple[Channel, Channel, Channel] | None
    allow_abort: bool
    dont_repeat: bool
    press_script: Script
    release_script: Script


class SnippetFile(_Strict):
    """One snippet file: ``format`` (``FORMAT``), the snippet's ``name`` and its ``key``."""

    format: Literal[1]
    name: SnippetName
    key: SnippetKey


def new_snippet_id() -> str:
    """A new snippet's id: 32 random lower-case hex digits."""
    return uuid.uuid4().hex


def _to_file(snippet: Snippet) -> SnippetFile:
    clip = snippet.clip
    key = SnippetKey(
        name=clip.name,
        name_line2=clip.name_line2,
        color=clip.color,
        allow_abort=clip.allow_abort,
        dont_repeat=clip.dont_repeat,
        press_script=clip.press_script,
        release_script=clip.release_script,
    )
    return SnippetFile(format=FORMAT, name=snippet.name, key=key)


def _from_file(snippet_id: str, data: SnippetFile) -> Snippet:
    key = data.key
    clip = KeyClip(
        name=key.name,
        name_line2=key.name_line2,
        color=key.color,
        allow_abort=key.allow_abort,
        dont_repeat=key.dont_repeat,
        press_script=key.press_script,
        release_script=key.release_script,
    )
    return Snippet(id=snippet_id, name=data.name, clip=clip)


def _read(path: Path) -> Snippet | None:
    """The snippet in ``path``; None, with a WARNING, when it is not a snippet file this app wrote."""
    snippet_id = path.name.removesuffix(_SUFFIX)
    if not path.name.endswith(_SUFFIX) or _ID.match(snippet_id) is None:
        console.warning('snippets: skipped %s: not a snippet file name', path)
        return None
    try:
        if path.stat().st_size > MAX_FILE_BYTES:
            console.warning('snippets: skipped %s: larger than %d bytes', path, MAX_FILE_BYTES)
            return None
        return _from_file(snippet_id, SnippetFile.model_validate_json(path.read_bytes()))
    except (OSError, ValidationError) as e:
        console.warning('snippets: skipped %s: %s', path, type(e).__name__)
        return None


@dataclass(frozen=True)
class SnippetStore:
    """The snippet files in ``folder`` (``<app data>/snippets``)."""

    folder: Path

    def load(self) -> tuple[Snippet, ...]:
        """Every snippet file in the folder, in no order; never raises (see the module text)."""
        try:
            paths = sorted(self.folder.iterdir()) if self.folder.is_dir() else []
        except OSError as e:
            console.warning('snippets: %s cannot be listed: %s', self.folder, e)
            return ()
        read = (_read(path) for path in paths if not path.is_dir())
        return tuple(snippet for snippet in read if snippet is not None)

    def write(self, snippet: Snippet) -> None:
        """Write ``snippet`` to ``<id>.json`` at once (temp file, then replace); ``SnippetError`` on an OS error."""
        text = _to_file(snippet).model_dump_json(indent=2) + '\n'
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            handle, temp = tempfile.mkstemp(dir=self.folder, prefix='.', suffix='.tmp')
        except OSError as e:
            raise SnippetError(f'could not save the snippet: {e}') from e
        try:
            with os.fdopen(handle, 'wb') as stream:
                stream.write(text.encode('utf-8'))
                stream.flush()
                os.fsync(stream.fileno())
            Path(temp).replace(self._path(snippet.id))
        except OSError as e:
            Path(temp).unlink(missing_ok=True)
            raise SnippetError(f'could not save the snippet: {e}') from e

    def delete(self, snippet_id: str) -> None:
        """Delete ``<id>.json`` (gone already is fine); ``SnippetError`` on an OS error."""
        try:
            self._path(snippet_id).unlink(missing_ok=True)
        except OSError as e:
            raise SnippetError(f'could not remove the snippet: {e}') from e

    def _path(self, snippet_id: str) -> Path:
        if _ID.match(snippet_id) is None:
            raise SnippetError(f'{snippet_id!r} is not a snippet id')
        return self.folder / f'{snippet_id}{_SUFFIX}'
