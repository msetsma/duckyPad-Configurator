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
    'GLUE_FUNCTIONS',
    'GLUE_NAMES',
    'GUI_SOURCE',
    'GuiStub',
    'extract_source',
    'install_stubs',
    'load_glue_module',
]

GUI_SOURCE = Path(__file__).resolve().parents[2] / 'src' / 'duckypad_config.py'
GLUE_FUNCTIONS = frozenset(
    {'_show_save_status', 'save_everything', 'make_backup_dir_name', 'import_profile_click', 'save_profile_to_temp_dir'}
)
GLUE_NAMES = frozenset({'SAVE_HOOKS'})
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


def _is_glue(node: ast.stmt) -> bool:
    if isinstance(node, ast.FunctionDef):
        return node.name in GLUE_FUNCTIONS
    if isinstance(node, ast.Assign):
        return any(isinstance(t, ast.Name) and t.id in GLUE_NAMES for t in node.targets)
    return False


def _is_headless_import(node: ast.stmt) -> bool:
    if isinstance(node, ast.Import):
        modules = [alias.name for alias in node.names]
    elif isinstance(node, ast.ImportFrom):
        modules = [node.module or '']
    else:
        return False
    return all(m.split('.')[0] not in HEADLESS_SKIP for m in modules)


def extract_source() -> str:
    """Source of a module holding the GUI's imports plus its service glue, in file order."""
    text = GUI_SOURCE.read_text(encoding='utf-8')
    body = ast.parse(text).body
    imports = [ast.get_source_segment(text, node) for node in body if _is_headless_import(node)]
    segments = [ast.get_source_segment(text, node) for node in body if _is_glue(node)]
    found = [s for s in segments if s is not None]
    assert len(found) == len(GLUE_FUNCTIONS) + len(GLUE_NAMES), 'a GUI glue function was renamed or removed'
    prelude = '\n'.join(s for s in imports if s is not None)
    return prelude + '\n\n' + '\n\n'.join(found) + '\n'


def install_stubs(glue: ModuleType, gui: GuiStub, **globals_: object) -> None:
    """Point the glue module's Tk globals at ``gui`` and set its other globals."""
    vars(glue).update(messagebox=gui, filedialog=gui, root=gui, dp_root_folder_display=gui, **globals_)


def load_glue_module(work_dir: Path) -> ModuleType:
    """Write the extracted source into ``work_dir`` and import it."""
    path = work_dir / 'duckypad_config_glue.py'
    path.write_text(extract_source(), encoding='utf-8')
    spec = importlib.util.spec_from_file_location('duckypad_config_glue', path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    # SAVE_HOOKS' pause looks ``time`` up when called; skip the 50 ms sleeps.
    vars(module).update(time=SimpleNamespace(sleep=lambda seconds: None), update_profile_display=lambda: None)
    return module
