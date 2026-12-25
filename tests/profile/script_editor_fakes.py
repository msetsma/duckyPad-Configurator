"""Port fakes for ``script_editor_flow`` (step 7.9c): the Scripts frame and the profile selection, as records.

``FakeScriptView`` keeps the script box text (``text()`` adds a
trailing line break, as a multi-line text box returns) and the chosen tab.
``make_script_editor_run`` wires it and a fixed profile selection into ``ui_ports.ScriptEditorPorts``; every call
goes to one ordered log, so a test sees the order of reads, dialogs and draws.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field

from dpconfig.service_layer.ui_ports import ScriptEditorPorts


__all__ = ['FakeProfiles', 'FakeScriptView', 'ScriptEditorRun', 'make_script_editor_run']


@dataclass(frozen=True)
class FakeScriptView:
    """The tab and the box (``box[0]`` is the text without the trailing break); ``calls`` is the run's log."""

    release_tab: bool = False
    box: list[str] = field(default_factory=lambda: [''])
    calls: list[str] = field(default_factory=list)

    def on_release(self) -> bool:
        self.calls.append('on_release')
        return self.release_tab

    def text(self) -> str:
        self.calls.append('text')
        return self.box[0] + '\n'

    def clear_error(self) -> None:
        self.calls.append('clear_error')

    def highlight_error(self, line: int) -> None:
        self.calls.append(f'highlight_error({line})')

    def show_status(self, text: str, *, ok: bool) -> None:
        self.calls.append(f'show_status({text!r}, ok={ok})')


@dataclass(frozen=True)
class FakeProfiles:
    """The profile list's selected rows; each read is logged."""

    selected: tuple[int, ...]
    calls: list[str]

    def selection(self) -> tuple[int, ...]:
        self.calls.append('selection')
        return self.selected


@dataclass(frozen=True)
class ScriptEditorRun:
    """The ports, the view behind them and the shared call log."""

    ports: ScriptEditorPorts
    view: FakeScriptView
    log: list[str]


def make_script_editor_run(
    *, text: str = '', release_tab: bool = False, selected: Sequence[int] = (0,)
) -> ScriptEditorRun:
    """Ports over a box holding ``text``, the tab and the profile rows ``selected``."""
    view = FakeScriptView(release_tab=release_tab, box=[text])
    log = view.calls

    ports = ScriptEditorPorts(view=view, profiles=FakeProfiles(tuple(selected), log))
    return ScriptEditorRun(ports=ports, view=view, log=log)
