"""Build the real GUI in this process and write its widget tree to a text file.

Run as a script by ``test_ui_snapshot.py``, one subprocess per scenario,
because a process holds one main window (``duckypad_config.WINDOW``):

    python snapshot_runner.py <scenario> <output file>

The caller sets the sandboxed home/app-data variables. This script stubs the
network (stdlib fetch, app update check) and dark-mode detection, imports
``duckypad_config`` (since step 7.10 that builds nothing) and builds the window
with its ``start_gui``, the call ``main()`` makes, without the timer and
``mainloop``; it runs the scenario's steps through the GUI's own handlers, and
records every widget: geometry manager and place info, every option whose
value differs from the Tk default, bindings, and the contents of list and
text widgets. Command callbacks are recorded by function name.

Set ``DUCKYPAD_TEST_WINDOW_POS`` to a Tk position such as ``+-1400+-300`` to
open the window there, e.g. on a second monitor, instead of where the window
manager puts it. The position is not recorded, so the snapshot is the same.
"""

import importlib
import json
import os
import re
import sys
import tkinter
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any


__all__ = ['SCENARIOS', 'Scenario', 'main']

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / 'src'
GUI_SOURCE = SRC / 'duckypad_config.py'
TREES = REPO / 'tests' / 'fixtures' / 'profile' / 'trees'

WINDOW_POSITION_ENV = 'DUCKYPAD_TEST_WINDOW_POS'

Namespace = dict[str, Any]
Step = Callable[[Namespace], None]


def _load(tree: str, *, pro: bool) -> Step:
    """Load a fixture tree the way Connect's MSC (Pro) or HID (2020) path does."""

    def step(g: Namespace) -> None:
        device = g['APP_STATE'].device
        device.device_type = device.dp24 if pro else device.dp20
        g['show_relf' if pro else 'hide_relf']()
        assert g['connect_flow'].select_root_folder(
            g['APP_STATE'], g['connect_ports'](), str(TREES / tree), is_dir_for_dp24=pro
        )

    return step


def _select_key(slot: int) -> Step:
    def step(g: Namespace) -> None:
        g['key_button_click'](_app(g).key_grid.slots[slot])

    return step


def _rotate(g: Namespace) -> None:
    """Toggle Rotate (``pro_typical`` starts in landscape, so this goes to portrait)."""
    variable = _app(g).key_grid.onboard.rotate.var  # step 7.9e: Rotate is in the key grid's onboard part
    variable.set(1 - variable.get())
    g['rotate_keys_click']()


def _tick(g: Namespace) -> None:
    """One pass of ``repeat_func`` without re-arming its timer."""
    g['check_syntax']()
    g['update_header_button_color'](_app(g).dashboard.edit_header_button, g['APP_STATE'].settings)


@dataclass(frozen=True)
class Scenario:
    """How to start the GUI and what to do in it before the snapshot."""

    scale: str = '1'
    dark: bool = False
    update_status: int = 0
    steps: tuple[Step, ...] = ()


SCENARIOS: Mapping[str, Scenario] = {
    'startup': Scenario(steps=(_tick,)),
    'startup_scale_1_5': Scenario(scale='1.5', steps=(_tick,)),
    'startup_dark': Scenario(dark=True, steps=(_tick,)),
    'update_available': Scenario(update_status=1),
    'update_unknown': Scenario(update_status=2),
    'pro_loaded': Scenario(steps=(_load('pro_typical', pro=True), _select_key(0), _tick)),
    'pro_rotated': Scenario(steps=(_load('pro_typical', pro=True), _select_key(0), _rotate, _tick)),
    'pro_loaded_scale_1_5': Scenario(scale='1.5', steps=(_load('pro_typical', pro=True), _select_key(0), _tick)),
    'dp20_loaded': Scenario(steps=(_load('dp20_typical', pro=False), _select_key(0), _tick)),
}

_TCL_COMMAND = re.compile(r'^\d+')
_HEX_ID = re.compile(r'0x[0-9a-fA-F]+')


def _install_stubs(scenario: Scenario) -> None:
    import darkdetect

    import check_update
    import ds_stdlib

    # The GUI looks these up on the module when it calls them, so replacing the
    # module attribute is enough. ``vars()`` keeps the stub's looser signature.
    vars(ds_stdlib)['fetch_update'] = lambda *args, **kwargs: ds_stdlib.stdlib_fetch_result.TOO_SOON
    vars(check_update)['get_pc_app_update_status'] = lambda *args, **kwargs: check_update.UpdateStatus(
        scenario.update_status
    )
    vars(darkdetect)['isDark'] = lambda: scenario.dark
    position = os.environ.get(WINDOW_POSITION_ENV)
    if position:
        _open_root_at(position)


def _open_root_at(position: str) -> None:
    """Make the GUI's ``Tk()`` open at ``position``; its later size-only ``geometry`` call keeps it."""

    class PositionedTk(tkinter.Tk):
        def __init__(self) -> None:
            super().__init__()
            self.geometry(position)

    vars(tkinter)['Tk'] = PositionedTk


def _app(g: Namespace) -> Any:
    """The built window (``duckypad_config.WINDOW.app``, a ``ui_app.App``)."""
    return g['WINDOW'].app


def _build(scenario: Scenario) -> Namespace:
    os.environ['DUCKYPAD_UI_SCALE'] = scenario.scale
    sys.path.insert(0, str(SRC))
    _install_stubs(scenario)
    # Step 7.10: importing builds nothing; start_gui builds the window the way main() does.
    module = importlib.import_module('duckypad_config')
    assert module.__file__ is not None
    assert Path(module.__file__) == GUI_SOURCE
    module.start_gui()
    return vars(module)


def _option_text(widget: tkinter.Misc, name: str, value: object) -> str:
    text = str(value)
    if name == 'command' and text:
        # Tkinter registers a callback as "<id(func)><func.__name__>".
        return 'callback:' + _TCL_COMMAND.sub('', text)
    del widget
    return _HEX_ID.sub('0x?', text)


def _changed_options(widget: tkinter.Misc) -> dict[str, str]:
    changed: dict[str, str] = {}
    for name in sorted(widget.keys()):
        spec = widget.configure(name)
        if not isinstance(spec, tuple) or len(spec) != 5:
            continue
        default, current = spec[3], spec[4]
        if str(current) != str(default):
            changed[name] = _option_text(widget, name, current)
    return changed


def _contents(widget: tkinter.Misc) -> object:
    if isinstance(widget, tkinter.Listbox):
        return list(widget.get(0, 'end'))
    if isinstance(widget, tkinter.Text):
        return widget.get('1.0', 'end-1c')
    return None


def _record(widget: tkinter.Misc) -> dict[str, object]:
    manager = widget.winfo_manager()
    record: dict[str, object] = {'class': widget.winfo_class(), 'manager': manager}
    if manager == 'place' and isinstance(widget, tkinter.Widget):
        record['place'] = {key: str(value) for key, value in sorted(widget.place_info().items())}
    record['options'] = _changed_options(widget)
    bindings = sorted(widget.bind())
    if bindings:
        record['bind'] = bindings
    contents = _contents(widget)
    if contents is not None:
        record['contents'] = contents
    return record


def _walk(widget: tkinter.Misc) -> list[tuple[str, dict[str, object]]]:
    rows = [(str(widget), _record(widget))]
    for child in widget.winfo_children():
        rows.extend(_walk(child))
    return rows


def snapshot_text(g: Namespace) -> str:
    """One line per widget, then the slot order of ``key_button_list``."""
    root = _app(g).root
    root.update()
    lines = [f'{path} {json.dumps(record, sort_keys=True, ensure_ascii=False)}' for path, record in _walk(root)]
    lines.append('key_button_list ' + json.dumps([str(w) for w in _app(g).key_grid.slots]))
    return _machine_neutral('\n'.join(lines) + '\n')


def _machine_neutral(text: str) -> str:
    """Replace this checkout's and this sandbox's absolute paths with tokens."""
    for path, token in ((TREES, '<trees>'), (Path(os.environ.get('HOME', '~')), '<home>')):
        text = text.replace(json.dumps(str(path))[1:-1], token).replace(str(path), token)
    return text


def main(argv: list[str]) -> int:
    """Build the scenario's GUI, write its snapshot to ``argv[2]``."""
    scenario = SCENARIOS[argv[1]]
    g = _build(scenario)
    for step in scenario.steps:
        step(g)
    Path(argv[2]).write_text(snapshot_text(g), encoding='utf-8', newline='\n')
    _app(g).root.destroy()
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
