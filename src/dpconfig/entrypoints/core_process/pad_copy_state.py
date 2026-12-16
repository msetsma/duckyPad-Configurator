"""F8's ``State`` fields: the open pad copy, its pad, the Deploy line and the unsaved marks (plan §7)."""

from typing import TypedDict

from dpconfig.adapters.pad_copy_store import PadCopy, PadRecord
from dpconfig.entrypoints.core_process.protocol import (
    DeployLineView,
    LibraryCopyView,
    PadCopyView,
    ProfileMarksView,
    UnsavedMarksView,
)
from dpconfig.service_layer.model_snapshot import take_snapshot
from dpconfig.service_layer.pad_compare import deploy_line
from dpconfig.service_layer.session import Session
from dpconfig.service_layer.unsaved_marks import unsaved_marks


__all__ = ['PadCopyFields', 'library_row', 'state_fields']


class PadCopyFields(TypedDict):
    """The ``State`` fields of F8, as ``take_state`` passes them on."""

    pad_copy: PadCopyView | None
    pad_connected: bool
    deploy_line: DeployLineView | None
    marks: UnsavedMarksView


def _deployed_at(record: PadRecord) -> str | None:
    """When the last Deploy finished (ISO 8601); None for never and after an interrupted one."""
    last = record.last_deploy
    return last.at.isoformat() if last is not None and last.state == 'deployed' else None


def _copy_view(session: Session) -> PadCopyView | None:
    copy = session.pad_copy
    if copy is None or copy.record is None:
        return None
    record = copy.record
    return PadCopyView(
        folder=copy.folder.name,
        pad_name=record.name,
        model=record.model,
        serial=record.serial,
        last_deploy=_deployed_at(record),
    )


def library_row(copy: PadCopy) -> LibraryCopyView:
    """One row of the pad list (``State.pad_copies``); an unreadable ``pad.json`` gives only the folder."""
    record = copy.record
    if record is None:
        return LibraryCopyView(folder=copy.folder.name, pad_name=None, model=None, serial=None, last_deploy=None)
    return LibraryCopyView(
        folder=copy.folder.name,
        pad_name=record.name,
        model=record.model,
        serial=record.serial,
        last_deploy=_deployed_at(record),
    )


def _line_view(session: Session) -> DeployLineView | None:
    line = deploy_line(session)
    return None if line is None else DeployLineView(state=line.state.value, profiles=line.profiles)


def _marks_view(session: Session) -> UnsavedMarksView:
    marks = unsaved_marks(take_snapshot(session.profiles, session.settings), session.saved)
    return UnsavedMarksView(
        profiles=tuple(ProfileMarksView(changed=row.changed, slots=row.slots) for row in marks.profiles),
        removed=marks.removed,
        header=marks.header,
        count=marks.count,
    )


def state_fields(session: Session) -> PadCopyFields:
    """The F8 fields of the ``State`` of ``session``."""
    return PadCopyFields(
        pad_copy=_copy_view(session),
        pad_connected=session.pad_copy is not None and session.pad is not None,
        deploy_line=_line_view(session),
        marks=_marks_view(session),
    )
