"""Port fakes for ``key_grid_flow`` (step 7.9e): the key slots, the Profiles, Key Config and Scripts panels, the session.

Every fake writes each call to one shared log as text, ``'<panel>.<method>(<args>)'``
(``grid``, ``profiles``, ``keys``, ``scripts``, ``session``), so a test sees the
order of reads and draws across the frames. The few reads return what the run
was made with: the profile selection, Rotate, the On Release tab and the slot
areas (``grid.slot_boxes`` measures lazily and logs ``grid.measure(<slot>)``).
``make_key_grid_run`` wires them into ``ui_ports.KeyGridPorts`` with
``check_syntax`` and ``pump`` logging too and ``'DEFAULT'`` as the default colour.
"""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field

from dpconfig.service_layer.ui_ports import KeyGridPorts, KeyNameLimit, ProfileLook, SlotBox


__all__ = [
    'DEFAULT',
    'FakeGridView',
    'FakeKeyPanel',
    'FakeProfilePanel',
    'FakeScriptPanel',
    'FakeSession',
    'KeyGridRun',
    'make_key_grid_run',
]

DEFAULT = 'DEFAULT'


def _call(name: str, *args: object, **kwargs: object) -> str:
    parts = [repr(arg) for arg in args] + [f'{key}={value!r}' for key, value in kwargs.items()]
    return f'{name}({", ".join(parts)})'


@dataclass(frozen=True)
class FakeGridView:
    """The slots, Rotate and the module name; ``boxes`` are the slot areas a search measures in order."""

    log: list[str]
    boxes: Sequence[SlotBox] = ()
    landscape: bool = False

    def reset_relief(self) -> None:
        self.log.append('grid.reset_relief()')

    def press(self, slot: int, border: int) -> None:
        self.log.append(_call('grid.press', slot, border))

    def place_keys(self, *, landscape: bool) -> None:
        self.log.append(_call('grid.place_keys', landscape=landscape))

    def hide_keys(self, slots: Sequence[int]) -> None:
        self.log.append(_call('grid.hide_keys', tuple(slots)))

    def draw(self, slot: int, *, text: str, background: str, foreground: str | None = None) -> None:
        self.log.append(_call('grid.draw', slot, text, background, foreground))

    def mark_target(self, slot: int, text: str) -> None:
        self.log.append(_call('grid.mark_target', slot, text))

    def slot_boxes(self) -> Iterator[SlotBox]:
        for slot, box in enumerate(self.boxes):
            self.log.append(_call('grid.measure', slot))
            yield box

    def landscape_checked(self) -> bool:
        self.log.append('grid.landscape_checked()')
        return self.landscape

    def show_landscape(self, *, checked: bool) -> None:
        self.log.append(_call('grid.show_landscape', checked=checked))

    def show_module(self, text: str) -> None:
        self.log.append(_call('grid.show_module', text))

    def park(self, slot: int) -> None:
        self.log.append(_call('grid.park', slot))

    def place_channels(self, first_slot: int) -> None:
        self.log.append(_call('grid.place_channels', first_slot))


@dataclass(frozen=True)
class FakeProfilePanel:
    """The Profiles frame; ``selected`` is the list's selection, each read logged."""

    log: list[str]
    selected: tuple[int, ...] = (0,)

    def selection(self) -> tuple[int, ...]:
        self.log.append('profiles.selection()')
        return self.selected

    def show_names(self, names: Sequence[str]) -> None:
        self.log.append(_call('profiles.show_names', list(names)))

    def show_profile(self, look: ProfileLook) -> None:
        self.log.append(_call('profiles.show_profile', look))

    def show_halfsteps(self, *, upper: bool, lower: bool) -> None:
        self.log.append(_call('profiles.show_halfsteps', upper=upper, lower=lower))

    def paint_swatches(self, color: str) -> None:
        self.log.append(_call('profiles.paint_swatches', color))

    def hide_list(self) -> None:
        self.log.append('profiles.hide_list()')


@dataclass(frozen=True)
class FakeKeyPanel:
    """The Key Config frame."""

    log: list[str]

    def enable_name(self) -> None:
        self.log.append('keys.enable_name()')

    def disable_name(self) -> None:
        self.log.append('keys.disable_name()')

    def clear_name(self) -> None:
        self.log.append('keys.clear_name()')

    def show_name(self, text: str) -> None:
        self.log.append(_call('keys.show_name', text))

    def show_name_limit(self, limit: KeyNameLimit) -> None:
        self.log.append(f'keys.show_name_limit({limit.name})')

    def show_key_color(self, color: str) -> None:
        self.log.append(_call('keys.show_key_color', color))

    def clear_options(self) -> None:
        self.log.append('keys.clear_options()')

    def enable_options(self) -> None:
        self.log.append('keys.enable_options()')

    def show_options(self, *, custom_color: bool, color: str, allow_abort: bool, dont_repeat: bool) -> None:
        self.log.append(
            _call(
                'keys.show_options',
                custom_color=custom_color,
                color=color,
                allow_abort=allow_abort,
                dont_repeat=dont_repeat,
            )
        )


@dataclass(frozen=True)
class FakeScriptPanel:
    """The Scripts frame and the hint; ``release_tab`` is what ``on_release`` answers."""

    log: list[str]
    release_tab: bool = False

    def on_release(self) -> bool:
        self.log.append('scripts.on_release()')
        return self.release_tab

    def choose_press_tab(self) -> None:
        self.log.append('scripts.choose_press_tab()')

    def show_scripts(self) -> None:
        self.log.append('scripts.show_scripts()')

    def hide_scripts(self) -> None:
        self.log.append('scripts.hide_scripts()')

    def show_text(self, text: str) -> None:
        self.log.append(_call('scripts.show_text', text))

    def clear_text(self) -> None:
        self.log.append('scripts.clear_text()')

    def mark_release_tab(self, *, has_script: bool) -> None:
        self.log.append(_call('scripts.mark_release_tab', has_script=has_script))

    def clear_status(self) -> None:
        self.log.append('scripts.clear_status()')


@dataclass(frozen=True)
class FakeSession:
    """The edit controls."""

    log: list[str]

    def disable_controls(self) -> None:
        self.log.append('session.disable_controls()')

    def disable_transfer(self) -> None:
        self.log.append('session.disable_transfer()')

    def enable_controls(self) -> None:
        self.log.append('session.enable_controls()')


@dataclass(frozen=True)
class KeyGridRun:
    """The ports and the shared call log."""

    ports: KeyGridPorts
    log: list[str] = field(default_factory=list)


def make_key_grid_run(
    *,
    selected: Sequence[int] = (0,),
    boxes: Sequence[SlotBox] = (),
    landscape: bool = False,
    release_tab: bool = False,
    scale: float = 1.0,
) -> KeyGridRun:
    """Ports over the profile rows ``selected``, the slot areas ``boxes``, Rotate and the On Release tab."""
    log: list[str] = []

    def check_syntax() -> None:
        log.append('check_syntax()')

    def pump() -> None:
        log.append('pump()')

    ports = KeyGridPorts(
        grid=FakeGridView(log, tuple(boxes), landscape),
        profiles=FakeProfilePanel(log, tuple(selected)),
        keys=FakeKeyPanel(log),
        scripts=FakeScriptPanel(log, release_tab),
        session=FakeSession(log),
        check_syntax=check_syntax,
        pump=pump,
        scale=scale,
        default_color=DEFAULT,
    )
    return KeyGridRun(ports=ports, log=log)
