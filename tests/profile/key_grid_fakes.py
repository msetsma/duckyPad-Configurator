"""Port fakes for ``key_grid_flow`` (step 7.9e): the editor's view state, as one call log.

``make_key_grid_run`` wires ``FakeKeyGridView`` into ``ui_ports.KeyGridPorts`` with
``check_syntax`` logging too, so a test sees the order of the effects. Reads of the
profile selection are not logged.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from dpconfig.service_layer.ui_ports import KeyGridPorts


__all__ = ['FakeKeyGridView', 'KeyGridRun', 'make_key_grid_run']


@dataclass(frozen=True)
class FakeKeyGridView:
    """``selected`` is the profile list's selection; every change is logged."""

    log: list[str]
    selected: tuple[int, ...] = (0,)

    def selection(self) -> tuple[int, ...]:
        return self.selected

    def choose_press_tab(self) -> None:
        self.log.append('choose_press_tab')

    def clear_status(self) -> None:
        self.log.append('clear_status')

    def disable_controls(self) -> None:
        self.log.append('disable_controls')


@dataclass(frozen=True)
class KeyGridRun:
    """The ports and the call log."""

    ports: KeyGridPorts
    log: list[str]


def make_key_grid_run(*, selected: Sequence[int] = (0,)) -> KeyGridRun:
    """Ports over the profile rows ``selected``."""
    log: list[str] = []
    view = FakeKeyGridView(log, tuple(selected))
    return KeyGridRun(ports=KeyGridPorts(view=view, check_syntax=lambda: log.append('check_syntax')), log=log)
