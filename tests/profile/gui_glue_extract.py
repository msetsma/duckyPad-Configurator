"""Load the GUI's own glue around the profile services from ``src/duckypad_config.py`` without Tk.

``duckypad_config.py`` builds the UI at import time, so it cannot be imported.
The glue functions that turn service results into dialogs and status text are
lifted out with ``ast``, written to a throwaway module with the GUI's own
imports, and their Tk globals (status label, ``root.update``, dialogs, the
device object) are replaced by recording stubs. Tests run this real GUI code
and check it against the goldens the service tests write.

Stubs go in through ``set_globals``, which refuses a name the glue's function
bodies never read or rebind as a module global, so a stub cannot silently go
dead when the GUI code moves.
Read-backs go through ``glue_global`` (the glue still reads the name) or
``rebound_global`` (the glue still rebinds it with ``global``), so a test
cannot pass by reading back the value it injected itself.

Since step 7.5a the GUI's model lives in one ``APP_STATE`` (``app_state.AppState``):
a test injects one built by ``make_app_state`` and reads the result back with
``app_state_of``.
"""

import ast
import importlib.util
import symtable
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import duck_objs
import load_notice
from app_state import AppState
from hid_common import dp_type


__all__ = [
    'CONNECT_FUNCTIONS',
    'FIRMWARE_FUNCTIONS',
    'GLUE_FUNCTIONS',
    'GLUE_NAMES',
    'GUI_SOURCE',
    'SAVE_CLICK_FUNCTIONS',
    'GuiStub',
    'app_state_of',
    'extract_source',
    'glue_global',
    'install_stubs',
    'load_connect_module',
    'load_firmware_module',
    'load_glue_module',
    'load_save_click_module',
    'make_app_state',
    'rebound_global',
    'set_globals',
    'skipped_global',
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
# guardrails: confirm before deleting profiles, ask before deleting old key files of a
# reassigned key, back up the device before the sync).
SAVE_CLICK_FUNCTIONS = frozenset(
    {'save_click', 'show_skipped_notice_once', 'confirm_profile_deletes', 'ask_stale_key_files', 'back_up_device'}
)
# Connect's firmware gate and the firmware update label (step 7.3: the verdict comes from
# fw_window, the dialogs and the label stay in the GUI).
FIRMWARE_FUNCTIONS = frozenset(
    {'fw_update_click', 'show_update_label', 'print_fw_update_label', 'is_dp_fw_valid', 'dpp_is_fw_compatible'}
)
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


@dataclass(frozen=True)
class _Glue:
    """Extracted glue source plus the module globals its code reads and rebinds."""

    text: str
    reads: frozenset[str]
    rebinds: frozenset[str]


# Keys under which an imported glue module keeps its ``_Glue`` name sets.
_READS = '_glue_reads'
_REBINDS = '_glue_rebinds'


def _walk_tables(table: symtable.SymbolTable) -> list[symtable.SymbolTable]:
    tables = [table]
    for child in table.get_children():
        tables.extend(_walk_tables(child))
    return tables


def _global_names(glue_text: str) -> tuple[frozenset[str], frozenset[str]]:
    """Module globals the glue reads at call time and the ones it rebinds via ``global``.

    Uses ``symtable`` so a function's own locals and parameters never count
    as reads: only names that resolve to the module do. Only function and
    lambda bodies count (nested ones included), because they run after the
    stubs go in. Module-level code (``SAVE_HOOKS = SaveHooks(...)``),
    decorators, defaults and annotations run at import or def time, before
    any stub, so a stub for a name only they read would be dead.
    """
    reads: set[str] = set()
    rebinds: set[str] = set()
    for table in _walk_tables(symtable.symtable(glue_text, '<glue>', 'exec')):
        if str(table.get_type()) != 'function':  # an enum on 3.13+, a str on 3.12
            continue
        for sym in table.get_symbols():
            if not sym.is_global():
                continue
            if sym.is_referenced():
                reads.add(sym.get_name())
            if sym.is_declared_global() and (sym.is_assigned() or sym.is_imported()):
                rebinds.add(sym.get_name())
    return frozenset(reads), frozenset(rebinds)


def _extract(functions: frozenset[str], names: frozenset[str], source: Path) -> _Glue:
    text = source.read_text(encoding='utf-8')
    body = ast.parse(text).body
    imports = [ast.get_source_segment(text, node) for node in body if _is_headless_import(node)]
    segments = [ast.get_source_segment(text, node) for node in body if _is_glue(node, functions, names)]
    found = [s for s in segments if s is not None]
    assert len(found) == len(functions) + len(names), 'a GUI glue function was renamed or removed'
    glue_text = '\n\n'.join(found) + '\n'
    reads, rebinds = _global_names(glue_text)
    prelude = '\n'.join(s for s in imports if s is not None)
    return _Glue(text=prelude + '\n\n' + glue_text, reads=reads, rebinds=rebinds)


def extract_source(
    functions: frozenset[str] = GLUE_FUNCTIONS, names: frozenset[str] = GLUE_NAMES, source: Path = GUI_SOURCE
) -> str:
    """Source of a module holding the GUI's imports plus the named glue, in file order."""
    return _extract(functions, names, source).text


def set_globals(glue: ModuleType, **values: object) -> None:
    """Set module globals of ``glue``; every name must be a global the glue reads or rebinds.

    A rebound-only name (``global x`` plus an assignment, never a read) is
    accepted as a seed: Connect's restore tests seed the previous target and
    check that a cancelled Connect leaves it in place.
    """
    unused = sorted(set(values) - vars(glue)[_READS] - vars(glue)[_REBINDS])
    assert not unused, f'stub(s) the glue never reads or rebinds: {unused}'
    vars(glue).update(values)


def glue_global(glue: ModuleType, name: str) -> Any:
    """Read back a global the glue still reads (an object it mutates in place)."""
    assert name in vars(glue)[_READS], f'test reads back a name the glue no longer uses: {name}'
    return vars(glue)[name]


def rebound_global(glue: ModuleType, name: str) -> Any:
    """Read back a global the glue still rebinds with a ``global`` statement."""
    assert name in vars(glue)[_REBINDS], f'test reads back a name the glue no longer rebinds: {name}'
    return vars(glue)[name]


def make_app_state(
    *,
    device: dp_type | None = None,
    settings: duck_objs.dp_global_settings | None = None,
    profiles: list[duck_objs.dp_profile] | None = None,
    root_path: str = '',
    skipped_on_load: load_notice.SkippedOnLoad | None = None,
) -> AppState:
    """An ``AppState`` as the GUI creates it at startup, with the given fields replaced."""
    return AppState(
        device=device if device is not None else dp_type(),
        settings=settings if settings is not None else duck_objs.dp_global_settings([], []),
        profiles=profiles if profiles is not None else [],
        root_path=root_path,
        skipped_on_load=skipped_on_load if skipped_on_load is not None else load_notice.SkippedOnLoad(),
    )


def app_state_of(glue: ModuleType) -> AppState:
    """The glue's ``APP_STATE``, which Connect, Save and the save glue read and change in place."""
    value = glue_global(glue, 'APP_STATE')
    assert isinstance(value, AppState)
    return value


def skipped_global(glue: ModuleType) -> load_notice.SkippedOnLoad:
    """``APP_STATE.skipped_on_load`` of the glue (changed in place by Connect and Save)."""
    return app_state_of(glue).skipped_on_load


def install_stubs(glue: ModuleType, gui: GuiStub, **globals_: object) -> None:
    """Point the glue module's Tk globals at ``gui`` and set its other globals."""
    set_globals(glue, messagebox=gui, filedialog=gui, root=gui, dp_root_folder_display=gui, **globals_)


def _import_source(work_dir: Path, name: str, glue: _Glue) -> ModuleType:
    path = work_dir / f'{name}.py'
    path.write_text(glue.text, encoding='utf-8')
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    vars(module)[_READS] = glue.reads
    vars(module)[_REBINDS] = glue.rebinds
    return module


def load_glue_module(work_dir: Path, source: Path = GUI_SOURCE) -> ModuleType:
    """Write the extracted source into ``work_dir`` and import it."""
    module = _import_source(work_dir, 'duckypad_config_glue', _extract(GLUE_FUNCTIONS, GLUE_NAMES, source))
    # SAVE_HOOKS' pause looks ``time`` up when called; skip the 50 ms sleeps.
    set_globals(module, time=SimpleNamespace(sleep=lambda seconds: None), update_profile_display=lambda: None)
    return module


def load_connect_module(work_dir: Path, source: Path = GUI_SOURCE) -> ModuleType:
    """Import Connect (``connect_button_click`` and its helpers) and ``select_root_folder``; the caller stubs the rest."""
    return _import_source(work_dir, 'duckypad_config_connect', _extract(CONNECT_FUNCTIONS, frozenset(), source))


def load_save_click_module(work_dir: Path, source: Path = GUI_SOURCE) -> ModuleType:
    """Import ``save_click`` and its helpers (notice, delete confirm, old key files, device backup); the caller stubs the rest."""
    return _import_source(work_dir, 'duckypad_config_save_click', _extract(SAVE_CLICK_FUNCTIONS, frozenset(), source))


def load_firmware_module(work_dir: Path, source: Path = GUI_SOURCE) -> ModuleType:
    """Import the firmware gate and update label (``FIRMWARE_FUNCTIONS``); the caller stubs dialogs and the label."""
    return _import_source(work_dir, 'duckypad_config_firmware', _extract(FIRMWARE_FUNCTIONS, frozenset(), source))
