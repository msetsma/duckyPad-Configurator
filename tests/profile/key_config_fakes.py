"""Port fakes for ``key_config_flow`` (step 7.9d): the Key Config frame, the profile selection and the colour picker.

``FakeKeyConfigView`` holds the name box (``name_text()`` adds the trailing
line break Tk's ``get('1.0', 'end')`` returns) and the three option boxes, as
Tk's ``IntVar`` values. ``make_key_config_run`` wires it, a fixed profile
selection, a colour picker that answers from a queue and the three refresh
callbacks into ``ui_ports.KeyConfigPorts``; every call goes to one ordered log,
so a test sees the order of reads, dialogs and redraws.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field

from dpconfig.domain.profile_codec import Rgb
from dpconfig.service_layer.ui_ports import KeyConfigPorts


__all__ = ['FakeColorPicker', 'FakeKeyConfigView', 'FakeSelection', 'KeyConfigRun', 'make_key_config_run']


@dataclass(frozen=True)
class FakeKeyConfigView:
    """The name box (without Tk's trailing break) and the boxes' variables; ``calls`` is the run's log."""

    name: str = ''
    custom_color: int = 0
    allow_abort: int = 0
    dont_repeat: int = 0
    calls: list[str] = field(default_factory=list)

    def name_text(self) -> str:
        self.calls.append('name_text')
        return self.name + '\n'

    def custom_color_checked(self) -> bool:
        self.calls.append('custom_color_checked')
        return bool(self.custom_color)

    def allow_abort_value(self) -> int:
        self.calls.append('allow_abort_value')
        return self.allow_abort

    def dont_repeat_value(self) -> int:
        self.calls.append('dont_repeat_value')
        return self.dont_repeat


@dataclass(frozen=True)
class FakeSelection:
    """The profile list's selected rows; each read is logged."""

    selected: tuple[int, ...]
    calls: list[str]

    def selection(self) -> tuple[int, ...]:
        self.calls.append('selection')
        return self.selected


@dataclass(frozen=True)
class FakeColorPicker:
    """Answers first in first out; every call is kept as ``(initial, title)``."""

    answers: list[Rgb | None]
    log: list[str]
    calls: list[tuple[Rgb | None, str]] = field(default_factory=list)

    def pick_color(self, initial: Rgb | None, title: str) -> Rgb | None:
        self.log.append('pick_color')
        self.calls.append((initial, title))
        return self.answers.pop(0)


@dataclass(frozen=True)
class KeyConfigRun:
    """The ports, the view and the picker behind them, and the shared call log."""

    ports: KeyConfigPorts
    view: FakeKeyConfigView
    picker: FakeColorPicker
    log: list[str]


def make_key_config_run(
    view: FakeKeyConfigView | None = None, *, selected: Sequence[int] = (0,), colors: Sequence[Rgb | None] = ()
) -> KeyConfigRun:
    """Ports over ``view``, the profile rows ``selected`` and a picker answering ``colors`` in order."""
    fake_view = view if view is not None else FakeKeyConfigView()
    log = fake_view.calls
    picker = FakeColorPicker(list(colors), log)

    def redraw_keys(profile_index: int) -> None:
        log.append(f'redraw_keys({profile_index})')

    def renumber_keys() -> None:
        log.append('renumber_keys')

    def reselect_key() -> None:
        log.append('reselect_key')

    ports = KeyConfigPorts(
        view=fake_view,
        profiles=FakeSelection(tuple(selected), log),
        dialogs=picker,
        redraw_keys=redraw_keys,
        renumber_keys=renumber_keys,
        reselect_key=reselect_key,
    )
    return KeyConfigRun(ports=ports, view=fake_view, picker=picker, log=log)
