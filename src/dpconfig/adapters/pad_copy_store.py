"""The pad copy library on disk (F8): one profile tree per pad under ``<library root>/pads/``.

A copy's folder is ``<model>-<serial>`` (``pro-1A2B3C4D``) once it is linked to a pad, or
``new-<n>`` for a "New pad copy" that is not linked yet. Its ``pad.json`` is the pad record
(``PadRecord``); ``<library root>/last_open.json`` (``LastOpen``) names the copy to reopen at
launch. Both files are read only through their Pydantic models, the boundary: a file a model
refuses is never trusted.

Both files are written atomically: the JSON goes to a temp file in the same folder, which then
replaces the old file (``os.replace``), so a crash leaves the old file or the new one. A
``pad.json`` that does not parse is never rewritten or deleted: the copy lists with
``record`` None, and every change to it raises ``PadCopyError``.

Linking renames the folder first and writes the serial after, so a crash between the two
leaves a folder that ``find`` finds by its name, with a record that is not linked yet;
``link`` on it then only writes the record.

The store keeps no state, and nothing here touches a pad.
"""

import json
import os
import re
import shutil
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from dpconfig.adapters.console_log import console
from dpconfig.domain.domain_errors import PadCopyError
from dpconfig.domain.model_digest import ModelDigest


__all__ = [
    'DEFAULT_NAMES',
    'LAST_OPEN_FILE',
    'MAX_FILE_BYTES',
    'PADS_FOLDER',
    'PAD_FILE',
    'SCHEMA',
    'DeployedProfile',
    'LastDeploy',
    'LastOpen',
    'PadCopy',
    'PadCopyStore',
    'PadModel',
    'PadRecord',
    'deployed',
    'interrupted',
    'read_record',
]

SCHEMA = 1  # the format of pad.json and last_open.json; a file of another format is unreadable
PADS_FOLDER = 'pads'
PAD_FILE = 'pad.json'
LAST_OPEN_FILE = 'last_open.json'
MAX_FILE_BYTES = 1024 * 1024  # a larger record is unreadable, never read whole
MAX_NAME_LEN = 64
_NEW_PREFIX = 'new-'
_FOLDER = re.compile(r'^(?:(?:pro|2020)-[0-9A-F]{8}|new-[1-9][0-9]*)$')

type PadModel = Literal['pro', '2020']
DEFAULT_NAMES: Mapping[str, str] = {'pro': 'duckyPad Pro', '2020': 'duckyPad 2020'}

Serial = Annotated[str, Field(pattern=r'^[0-9A-F]{8}$')]
Digest = Annotated[str, Field(pattern=r'^[0-9a-f]{64}$')]
PadName = Annotated[str, Field(min_length=1, max_length=MAX_NAME_LEN, pattern=r'^\S(?:[^\r\n]*\S)?$')]
FolderName = Annotated[str, Field(pattern=_FOLDER.pattern)]


class _Strict(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True, strict=True)


class DeployedProfile(_Strict):
    """One profile as the last Deploy left it on the pad: its name and digest."""

    name: str
    digest: Digest


class LastDeploy(_Strict):
    """The pad as the last Deploy left it (L of the F8 plan).

    ``deployed``: every digest is set. ``interrupted``: a Deploy stopped after its sync
    started, so the pad's state is unknown and no digest is kept.
    """

    state: Literal['deployed', 'interrupted']
    at: Annotated[datetime, Field(strict=False)]
    backup: str | None
    whole: Digest | None
    profiles: tuple[DeployedProfile, ...]
    user_header: Digest | None

    @model_validator(mode='after')
    def _digests_match_state(self) -> Self:
        if self.state == 'deployed' and (self.whole is None or self.user_header is None):
            raise ValueError('a deployed record has every digest')
        if self.state == 'interrupted' and (self.whole is not None or self.user_header is not None or self.profiles):
            raise ValueError('an interrupted record has no digest')
        return self


class PadRecord(_Strict):
    """``pad.json``: the model, the pad's serial (None until linked), the user's name and L."""

    schema_: Literal[1] = Field(alias='schema')
    model: PadModel
    serial: Serial | None
    name: PadName
    last_deploy: LastDeploy | None

    model_config = ConfigDict(extra='forbid', frozen=True, strict=True, populate_by_name=True)


class LastOpen(_Strict):
    """``last_open.json``: the folder name, under ``pads/``, of the copy edited last."""

    schema_: Literal[1] = Field(alias='schema')
    folder: FolderName

    model_config = ConfigDict(extra='forbid', frozen=True, strict=True, populate_by_name=True)


@dataclass(frozen=True)
class PadCopy:
    """One copy: its folder and its record, None when ``pad.json`` is missing or unreadable."""

    folder: Path
    record: PadRecord | None


def deployed(digest: ModelDigest, at: datetime, backup: str | None) -> LastDeploy:
    """L after a Deploy that reached "Done!": the copy's digests, the time and the device backup."""
    return LastDeploy(
        state='deployed',
        at=at,
        backup=backup,
        whole=digest.whole,
        profiles=tuple(DeployedProfile(name=p.name, digest=p.digest) for p in digest.profiles),
        user_header=digest.user_header,
    )


def interrupted(at: datetime) -> LastDeploy:
    """L after a Deploy that stopped once its sync started: the pad's state is unknown."""
    return LastDeploy(state='interrupted', at=at, backup=None, whole=None, profiles=(), user_header=None)


def _encoded(record: BaseModel) -> bytes:
    return (record.model_dump_json(indent=2, by_alias=True) + '\n').encode('utf-8')


def _write_atomic(path: Path, data: bytes) -> None:
    """Write ``data`` to ``path`` at once (temp file, then replace); ``PadCopyError`` on an OS error."""
    try:
        handle, temp = tempfile.mkstemp(dir=path.parent, prefix='.', suffix='.tmp')
    except OSError as e:
        raise PadCopyError(f'could not write {path}: {e}') from e
    try:
        with os.fdopen(handle, 'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        Path(temp).replace(path)
    except OSError as e:
        Path(temp).unlink(missing_ok=True)
        raise PadCopyError(f'could not write {path}: {e}') from e


def _read_json[T: BaseModel](path: Path, model: type[T]) -> T | None:
    """``path`` through ``model``; None, with a WARNING, when it is missing, too large or refused."""
    try:
        if path.stat().st_size > MAX_FILE_BYTES:
            console.warning('pad copies: %s is larger than %d bytes', path, MAX_FILE_BYTES)
            return None
        return model.model_validate_json(path.read_bytes())
    except FileNotFoundError:
        return None
    except (OSError, ValidationError) as e:
        console.warning('pad copies: %s is unreadable: %s', path, type(e).__name__)
        return None


def read_record(folder: Path) -> PadRecord | None:
    """The ``pad.json`` in ``folder``; None, with a WARNING when it is there, when it is missing or refused."""
    return _read_json(folder / PAD_FILE, PadRecord)


def _new_record(model: PadModel, name: str | None, serial: str | None) -> PadRecord:
    try:
        return PadRecord(
            schema_=SCHEMA, model=model, serial=serial, name=name or DEFAULT_NAMES[model], last_deploy=None
        )
    except ValidationError as e:
        raise PadCopyError(f'not a pad record: {e.errors()[0]["msg"]}') from e


@dataclass(frozen=True)
class PadCopyStore:
    """The copies under ``root`` (Settings "Profile library folder", ``AppConfig.library_root``)."""

    root: Path

    @property
    def pads(self) -> Path:
        """The folder that holds one folder per copy."""
        return self.root / PADS_FOLDER

    def list(self) -> tuple[PadCopy, ...]:
        """Every copy, by folder name; a folder that cannot be listed gives none (WARNING)."""
        try:
            folders = sorted(p for p in self.pads.iterdir() if p.is_dir() and _FOLDER.match(p.name))
        except FileNotFoundError:
            return ()
        except OSError as e:
            console.warning('pad copies: %s cannot be listed: %s', self.pads, e)
            return ()
        return tuple(self._copy(folder) for folder in folders)

    def find(self, model: PadModel, serial: str) -> PadCopy | None:
        """The copy of the pad of ``model`` and ``serial`` (8 hex digits), or None."""
        folder = self.pads / f'{model}-{serial.upper()}'
        return self._copy(folder) if folder.is_dir() else None

    def unlinked(self, model: PadModel) -> tuple[PadCopy, ...]:
        """The readable copies of ``model`` that no pad is linked to yet."""
        return tuple(
            c for c in self.list() if c.record is not None and c.record.model == model and c.record.serial is None
        )

    def create(self, model: PadModel, name: str | None = None, serial: str | None = None) -> PadCopy:
        """Make an empty copy: ``<model>-<serial>`` for a known pad, else the first free ``new-<n>``."""
        record = _new_record(model, name, serial)
        try:
            self.pads.mkdir(parents=True, exist_ok=True)
            folder = self._make_folder(model, record.serial)
        except OSError as e:
            raise PadCopyError(f'could not make a pad copy in {self.pads}: {e}') from e
        _write_atomic(folder / PAD_FILE, _encoded(record))
        return PadCopy(folder, record)

    def link(self, copy: PadCopy, serial: str) -> PadCopy:
        """Link an unlinked copy to the pad of ``serial``: rename its folder, then record the serial."""
        record = self._readable(copy)
        serial = serial.upper()
        if record.serial is not None and record.serial != serial:
            raise PadCopyError(f'{copy.folder.name} is linked to another duckyPad already')
        target = self.pads / f'{record.model}-{serial}'
        if copy.folder != target:
            if target.exists():
                raise PadCopyError(f'a copy of this duckyPad is there already: {target.name}')
            try:
                copy.folder.rename(target)
            except OSError as e:
                raise PadCopyError(f'could not link {copy.folder.name}: {e}') from e
        return self.write_record(PadCopy(target, record), _changed(record, serial=serial))

    def rename(self, copy: PadCopy, name: str) -> PadCopy:
        """Change the copy's name in ``pad.json``; the folder keeps its name."""
        return self.write_record(copy, _changed(self._readable(copy), name=name))

    def write_record(self, copy: PadCopy, record: PadRecord) -> PadCopy:
        """Write ``record`` as the copy's ``pad.json``; an unreadable ``pad.json`` is never replaced."""
        path = copy.folder / PAD_FILE
        if path.exists() and _read_json(path, PadRecord) is None:
            raise PadCopyError(f'{path} is unreadable; it is left as it is')
        _write_atomic(path, _encoded(record))
        return PadCopy(copy.folder, record)

    def discard(self, copy: PadCopy) -> None:
        """Delete ``copy``'s folder: only for a copy Connect made and then could not fill (case A)."""
        if copy.folder.parent != self.pads or not _FOLDER.match(copy.folder.name):
            raise PadCopyError(f'{copy.folder} is not a pad copy in {self.pads}')
        try:
            shutil.rmtree(copy.folder)
        except OSError as e:
            raise PadCopyError(f'could not remove {copy.folder}: {e}') from e

    def read_last_open(self) -> PadCopy | None:
        """The copy named in ``last_open.json``; None when it is missing, unreadable or gone."""
        last = _read_json(self.root / LAST_OPEN_FILE, LastOpen)
        if last is None:
            return None
        folder = self.pads / last.folder
        return self._copy(folder) if folder.is_dir() else None

    def write_last_open(self, copy: PadCopy) -> None:
        """Record ``copy`` as the one to reopen at launch."""
        if copy.folder.parent != self.pads or not _FOLDER.match(copy.folder.name):
            raise PadCopyError(f'{copy.folder} is not a pad copy in {self.pads}')
        try:
            self.root.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            raise PadCopyError(f'could not write {self.root / LAST_OPEN_FILE}: {e}') from e
        _write_atomic(self.root / LAST_OPEN_FILE, _encoded(LastOpen(schema_=SCHEMA, folder=copy.folder.name)))

    def _copy(self, folder: Path) -> PadCopy:
        return PadCopy(folder, read_record(folder))

    def _readable(self, copy: PadCopy) -> PadRecord:
        record = _read_json(copy.folder / PAD_FILE, PadRecord)
        if record is None:
            raise PadCopyError(f'{copy.folder / PAD_FILE} is missing or unreadable')
        return record

    def _make_folder(self, model: PadModel, serial: str | None) -> Path:
        """Make the copy's folder; ``exist_ok=False`` so two calls never share one."""
        if serial is not None:
            folder = self.pads / f'{model}-{serial}'
            if folder.exists():
                raise PadCopyError(f'a copy of this duckyPad is there already: {folder.name}')
            folder.mkdir()
            return folder
        n = 1
        while True:
            folder = self.pads / f'{_NEW_PREFIX}{n}'
            try:
                folder.mkdir()
            except FileExistsError:
                n += 1
            else:
                return folder


def _changed(record: PadRecord, **fields: str) -> PadRecord:
    """``record`` with ``fields`` replaced, checked again; ``PadCopyError`` when the result is refused."""
    try:
        data = {**json.loads(record.model_dump_json(by_alias=True)), **fields}
        return PadRecord.model_validate_json(json.dumps(data))
    except ValidationError as e:
        raise PadCopyError(f'not a pad record: {e.errors()[0]["msg"]}') from e
