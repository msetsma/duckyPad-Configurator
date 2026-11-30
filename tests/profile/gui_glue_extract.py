"""Load the GUI's own glue around the profile services from ``src/duckypad_config.py`` without Tk.

``duckypad_config.py`` builds the UI at import time, so it cannot be imported.
The glue functions that turn service results into dialogs and status text are
lifted out with ``ast``, written to a throwaway module with the GUI's own
imports, and their Tk globals (status label, ``root.update``, dialogs, the
device object) are replaced by recording stubs. Tests run this real GUI code
and check it against the goldens the service tests write.
"""

import ast
import importlib.util
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType, SimpleNamespace


__all__ = [
    'CONNECT_FUNCTIONS',
    'GLUE_FUNCTIONS',
    'GLUE_NAMES',
    'GUI_SOURCE',
    'SAVE_CLICK_FUNCTIONS',
    'GuiStub',
    'extract_source',
    'install_stubs',
    'load_connect_module',
    'load_glue_module',
    'load_save_click_module',
]

GUI_SOURCE = Path(__file__).resolve().parents[2] / 'src' / 'duckypad_config.py'
GLUE_FUNCTIONS = frozenset(
    {'_show_save_status', 'save_everything', 'make_backup_dir_name', 'import_profile_click', 'save_profile_to_temp_dir'}
)
GLUE_NAMES = frozenset({'SAVE_HOOKS'})
# Connect and the folder load it ends in (B6: restore the previous target).
CONNECT_FUNCTIONS = frozenset(
    {
        'select_root_folder',
        'connect_button_click',
        '_connect_and_load',
        '_restore_connection',
        '_scan_failed_fallback',
        '_not_found_fallback',
        '_pick_duckypad',
        '_load_pro',
        '_load_dp20',
    }
)
# Save's device half (B4: protected paths, the once-per-load notice, the HID mirror;
# guardrail: confirm before deleting profiles).
SAVE_CLICK_FUNCTIONS = frozenset({'save_click', 'show_skipped_notice_once', 'confirm_profile_deletes'})
# The GUI's own top-level imports are copied verbatim, so the glue resolves
# every name exactly as the GUI does. Tk and darkdetect are left out: the
# dialogs and widgets are stubbed.
HEADLESS_SKIP = frozenset({'tkinter', 'darkdetect'})


@dataclass(frozen=True)
class GuiStub:
    """Stands in for ``messagebox``, ``filedialog``, the status label and ``root``.

    ``open_path`` is what ``askopenfilename`` returns ('' means Cancel).
    ``events`` records status texts and ``root.update()`` calls in order.
    """

    open_path: str = ''
    errors: list[str] = field(default_factory=list)
    infos: list[str] = field(default_factory=list)
    events: list[str] = field(default_factory=list)

    def showerror(self, title: str, message: str) -> None:
        """Record an error dialog."""
        assert title == 'Error'
        self.errors.append(message)

    def showinfo(self, title: str, message: str) -> None:
        """Record an info dialog."""
        del title
        self.infos.append(message)

    def askopenfilename(self, title: str) -> str:
        """Return the preset file choice."""
        del title
        return self.open_path

    def set(self, text: str) -> None:
        """``dp_root_folder_display.set``."""
        self.events.append(text)

    def update(self) -> None:
        """``root.update``."""
        self.events.append('<update>')


def _is_glue(node: ast.stmt, functions: frozenset[str], names: frozenset[str]) -> bool:
    if isinstance(node, ast.FunctionDef):
        return node.name in functions
    if isinstance(node, ast.Assign):
        return any(isinstance(t, ast.Name) and t.id in names for t in node.targets)
    return False


def _is_headless_import(node: ast.stmt) -> bool:
    if isinstance(node, ast.Import):
        modules = [alias.name for alias in node.names]
    elif isinstance(node, ast.ImportFrom):
        modules = [node.module or '']
    else:
        return False
    return all(m.split('.')[0] not in HEADLESS_SKIP for m in modules)


def extract_source(functions: frozenset[str] = GLUE_FUNCTIONS, names: frozenset[str] = GLUE_NAMES) -> str:
    """Source of a module holding the GUI's imports plus the named glue, in file order."""
    text = GUI_SOURCE.read_text(encoding='utf-8')
    body = ast.parse(text).body
    imports = [ast.get_source_segment(text, node) for node in body if _is_headless_import(node)]
    segments = [ast.get_source_segment(text, node) for node in body if _is_glue(node, functions, names)]
    found = [s for s in segments if s is not None]
    assert len(found) == len(functions) + len(names), 'a GUI glue function was renamed or removed'
    prelude = '\n'.join(s for s in imports if s is not None)
    return prelude + '\n\n' + '\n\n'.join(found) + '\n'


def install_stubs(glue: ModuleType, gui: GuiStub, **globals_: object) -> None:
    """Point the glue module's Tk globals at ``gui`` and set its other globals."""
    vars(glue).update(messagebox=gui, filedialog=gui, root=gui, dp_root_folder_display=gui, **globals_)


def _import_source(work_dir: Path, name: str, source: str) -> ModuleType:
    path = work_dir / f'{name}.py'
    path.write_text(source, encoding='utf-8')
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_glue_module(work_dir: Path) -> ModuleType:
    """Write the extracted source into ``work_dir`` and import it."""
    module = _import_source(work_dir, 'duckypad_config_glue', extract_source())
    # SAVE_HOOKS' pause looks ``time`` up when called; skip the 50 ms sleeps.
    vars(module).update(time=SimpleNamespace(sleep=lambda seconds: None), update_profile_display=lambda: None)
    return module


def load_connect_module(work_dir: Path) -> ModuleType:
    """Import Connect (``connect_button_click`` and its helpers) and ``select_root_folder``; the caller stubs the rest."""
    return _import_source(work_dir, 'duckypad_config_connect', extract_source(CONNECT_FUNCTIONS, frozenset()))


def load_save_click_module(work_dir: Path) -> ModuleType:
    """Import ``save_click``, ``show_skipped_notice_once`` and ``confirm_profile_deletes``; the caller stubs the rest."""
    return _import_source(work_dir, 'duckypad_config_save_click', extract_source(SAVE_CLICK_FUNCTIONS, frozenset()))
