"""Port fakes for ``profile_list_flow`` (step 7.9b): the Profiles frame's view and dialogs, as records.

``FakeProfileView`` keeps the listbox selection (``reselect`` past
the end selects nothing) and the four option boxes. ``FakeProfileDialogs``
answers from per-method queues and records every call. ``make_profile_list_ports``
wires both into ``ui_ports.ProfileListPorts`` and returns one ordered log of the
view calls, ``refresh`` and ``clear_keys``.
"""

from dataclasses import dataclass, field

from dpconfig.domain.profile_codec import Rgb
from dpconfig.service_layer.app_state import AppState
from dpconfig.service_layer.ui_ports import ProfileListPorts


__all__ = ['DialogCall', 'FakeProfileDialogs', 'FakeProfileView', 'make_profile_list_ports']

DialogCall = tuple[str, tuple[object, ...], dict[str, object]]


@dataclass(frozen=True)
class FakeProfileView:
    """The listbox selection and the option boxes; ``calls`` is shared with the ports' log."""

    state: AppState
    selected: list[int] = field(default_factory=list)
    dim: bool = False
    upper: bool = False
    lower: bool = False
    kd: bool = False
    calls: list[str] = field(default_factory=list)

    def selection(self) -> tuple[int, ...]:
        self.calls.append('selection')
        return tuple(self.selected)

    def reselect(self, index: int, row_count: int) -> None:
        self.calls.append(f'reselect({index}, {row_count})')
        self.selected.clear()
        if index < len(self.state.session.profiles):
            self.selected.append(index)

    def dim_unused(self) -> bool:
        return self.dim

    def halfstep(self) -> tuple[bool, bool]:
        return self.upper, self.lower

    def kd_checked(self) -> bool:
        return self.kd


@dataclass(frozen=True)
class FakeProfileDialogs:
    """Answers per method, first in first out; every call is recorded."""

    strings: list[str | None] = field(default_factory=list)
    colors: list[Rgb | None] = field(default_factory=list)
    yes_no: list[bool] = field(default_factory=list)
    calls: list[DialogCall] = field(default_factory=list)

    def askstring(self, title: str, prompt: str, initial: str | None = None) -> str | None:
        self.calls.append(('askstring', (title, prompt), {'initial': initial}))
        return self.strings.pop(0)

    def pick_color(self, initial: Rgb | None, title: str) -> Rgb | None:
        self.calls.append(('pick_color', (initial, title), {}))
        return self.colors.pop(0)

    def askyesno_warning(self, title: str, message: str, *, buttons: object = None) -> bool:
        self.calls.append(('askyesno_warning', (title, message), {}))
        return self.yes_no.pop(0)

    def showinfo(self, title: str, message: str) -> object:
        self.calls.append(('showinfo', (title, message), {}))
        return 'ok'


def make_profile_list_ports(view: FakeProfileView, dialogs: FakeProfileDialogs) -> tuple[ProfileListPorts, list[str]]:
    """The ports over ``view`` (which holds the state) and ``dialogs``.

    The list logs the view calls, the dialogs, ``refresh`` and ``clear_keys``, in order.
    """
    log = view.calls

    def refresh() -> None:
        log.append('refresh')

    def clear_keys() -> None:
        log.append('clear_keys')

    shared = _SharedLog(log, dialogs)
    return ProfileListPorts(view=view, dialogs=shared, refresh=refresh, clear_keys=clear_keys), log


@dataclass(frozen=True)
class _SharedLog:
    """``dialogs`` with each call also written to the ports' log, so the order of dialogs and view reads shows."""

    log: list[str]
    dialogs: FakeProfileDialogs

    def askstring(self, title: str, prompt: str, initial: str | None = None) -> str | None:
        self.log.append('askstring')
        return self.dialogs.askstring(title, prompt, initial)

    def pick_color(self, initial: Rgb | None, title: str) -> Rgb | None:
        self.log.append('pick_color')
        return self.dialogs.pick_color(initial, title)

    def askyesno_warning(self, title: str, message: str, *, buttons: object = None) -> bool:
        self.log.append('askyesno_warning')
        return self.dialogs.askyesno_warning(title, message)

    def showinfo(self, title: str, message: str) -> object:
        self.log.append('showinfo')
        return self.dialogs.showinfo(title, message)
