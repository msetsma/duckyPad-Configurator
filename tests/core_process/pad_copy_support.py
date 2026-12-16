"""F8: the pad copy ports of a direct run, over its Connect and Save ports."""

from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

from dpconfig.adapters.pad_copy_store import PadCopyStore
from dpconfig.service_layer.pad_copy_flow import DiffAnswer, PadCopyPorts, ScratchGrid
from dpconfig.service_layer.session import Session
from dpconfig.service_layer.ui_ports import ConnectPorts, SavePorts


CLOCK = datetime(2026, 1, 2, tzinfo=UTC)


def copy_ports(
    library: Path, pick: Callable[[Sequence[str]], int], connect: ConnectPorts, save: SavePorts
) -> PadCopyPorts:
    """Connect with pad copies in ``library``: case D answers Cancel, ``pick`` chooses an unlinked copy."""

    def scratch(session: Session, grid: ScratchGrid) -> ConnectPorts:
        del session
        return replace(connect, grid=grid, deps=replace(connect.deps, has_unsaved_changes=lambda: False))

    return PadCopyPorts(
        connect=connect,
        scratch=scratch,
        save=lambda session: replace(save, grid=ScratchGrid()),
        ask_diff=lambda diff, name: DiffAnswer.CANCEL,
        pick_copy=lambda names: pick([*names]),
        store=PadCopyStore(library),
        now=lambda: CLOCK,
    )
