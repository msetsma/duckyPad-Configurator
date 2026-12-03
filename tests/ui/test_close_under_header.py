"""B143, B137: closing the app while "Edit Headers" is open ends it without a traceback."""

import subprocess
import sys
from pathlib import Path

import pytest


pytestmark = pytest.mark.gui

HERE = Path(__file__).resolve().parent
RUN_TIMEOUT_S = 120

# mainloop, the real button command, then ``meanwhile`` while the header window is open.
SCRIPT = """
import tkinter

from handler_runner import build_gui
from handler_support import app_of

g = build_gui()
app = app_of(g)
root, button = app.root, app.dashboard.edit_header_button
button.configure(state='normal')


def header_window():
    return next(child for child in root.winfo_children() if isinstance(child, tkinter.Toplevel))


def meanwhile():
    header_window()
    {meanwhile}


root.after(1, button.invoke)
root.after(300, meanwhile)
root.mainloop()
"""


def _run(meanwhile: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, '-c', SCRIPT.format(meanwhile=meanwhile)],
        cwd=HERE,
        capture_output=True,
        text=True,
        timeout=RUN_TIMEOUT_S,
        check=False,
    )


def test_closing_the_app_prints_no_traceback() -> None:
    result = _run("root.tk.eval(root.protocol('WM_DELETE_WINDOW'))")
    assert (result.returncode, result.stderr) == (0, '')


def test_another_tcl_error_after_the_window_still_shows() -> None:
    """Only the window being gone is skipped: here just the button is."""
    result = _run('button.destroy(); header_window().destroy(); root.after(300, root.destroy)')
    assert result.returncode == 0
    assert 'invalid command name' in result.stderr
