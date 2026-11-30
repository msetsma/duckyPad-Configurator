"""Load the GUI's own profile functions from ``src/duckypad_config.py`` without Tk.

``duckypad_config.py`` builds the UI at import time, so it cannot be imported.
The functions the oracle copies are lifted out with ``ast`` instead, written to
a throwaway module with the GUI's own imports, and their Tk globals (status
label, ``root.update``, dialogs) are replaced by recording stubs. Tests run the
real GUI code through this module and compare it with ``legacy_oracle``.
"""

import ast
import importlib.util
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType, SimpleNamespace


__all__ = [
    'COPIED_FUNCTIONS',
    'COPIED_NAMES',
    'GUI_SOURCE',
    'DialogStub',
    'extract_source',
    'install_stubs',
    'load_gui_module',
]

GUI_SOURCE = Path(__file__).resolve().parents[2] / 'src' / 'duckypad_config.py'
COPIED_FUNCTIONS = frozenset(
    {
        'get_import_name_to_strlist_dict',
        'convert_key_order_dp20_to_dp24',
        'load_user_header',
        'clean_input',
        'get_appropriate_key_index',
        'validate_data_objs',
        'compile_all_scripts',
        'save_everything',
        'import_profile_click',
        'save_profile_to_temp_dir',
        'zip_profiles',
    }
)
COPIED_NAMES = frozenset({'invalid_filename_characters', 'dp24_to_dp20_lookup_1idx', 'dp20_to_dp24_lookup_0idx'})
# The GUI's own top-level imports are copied verbatim, so the copied functions
# resolve every name exactly as the GUI does. Tk and darkdetect are left out:
# the dialogs are stubbed and nothing copied touches widgets or the theme.
HEADLESS_SKIP = frozenset({'tkinter', 'darkdetect'})


@dataclass(frozen=True)
class DialogStub:
    """Stands in for ``messagebox`` and ``filedialog``; records what was shown.

    ``open_path`` is what ``askopenfilename`` returns ('' means Cancel).
    """

    open_path: str = ''
    errors: list[str] = field(default_factory=list)
    infos: list[str] = field(default_factory=list)

    def showerror(self, title: str, message: str) -> None:
        """Record an error dialog."""
        del title
        self.errors.append(message)

    def showinfo(self, title: str, message: str) -> None:
        """Record an info dialog."""
        del title
        self.infos.append(message)

    def askopenfilename(self, title: str) -> str:
        """Return the preset file choice."""
        del title
        return self.open_path


def _is_copied(node: ast.stmt) -> bool:
    if isinstance(node, ast.FunctionDef):
        return node.name in COPIED_FUNCTIONS
    if isinstance(node, ast.Assign):
        return any(isinstance(t, ast.Name) and t.id in COPIED_NAMES for t in node.targets)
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
    """Source of a module holding the GUI's imports plus the copied functions and tables."""
    text = GUI_SOURCE.read_text(encoding='utf-8')
    body = ast.parse(text).body
    imports = [ast.get_source_segment(text, node) for node in body if _is_headless_import(node)]
    segments = [ast.get_source_segment(text, node) for node in body if _is_copied(node)]
    found = [s for s in segments if s is not None]
    assert len(found) == len(COPIED_FUNCTIONS) + len(COPIED_NAMES), 'a copied GUI function was renamed or removed'
    prelude = '\n'.join(s for s in imports if s is not None)
    return prelude + '\n\n' + '\n\n'.join(found) + '\n'


def install_stubs(gui: ModuleType, dialogs: DialogStub, **globals_: object) -> None:
    """Point the GUI module's Tk globals at stubs and set its other globals."""
    vars(gui).update(messagebox=dialogs, filedialog=dialogs, **globals_)


def load_gui_module(work_dir: Path) -> ModuleType:
    """Write the extracted source into ``work_dir`` and import it."""
    path = work_dir / 'duckypad_config_extract.py'
    path.write_text(extract_source(), encoding='utf-8')
    spec = importlib.util.spec_from_file_location('duckypad_config_extract', path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    vars(module).update(
        root=SimpleNamespace(update=lambda: None),
        dp_root_folder_display=SimpleNamespace(set=lambda text: None),
        time=SimpleNamespace(sleep=lambda seconds: None),
        update_profile_display=lambda: None,
    )
    return module
