"""The GUI's Export step that writes the selected model to ``temp_dir_path`` before zipping.

The real ``save_profile_to_temp_dir`` is lifted out of ``src/duckypad_config.py``
(``gui_glue_extract``); ``save_everything`` is stubbed so the tests pin only the
glue: the temp folder is cleared first, and a failed save shows
'Profile Export Failed' and returns False so nothing is zipped.
"""

from pathlib import Path
from types import ModuleType

import pytest
from gui_glue_extract import GuiStub, install_stubs, load_glue_module


STALE = 'profile_Old/key99.txt'
WRITTEN = 'profile_A/key1.txt'


@pytest.fixture
def glue(tmp_path_factory: pytest.TempPathFactory) -> ModuleType:
    """The GUI's service glue with Tk stubbed out."""
    return load_glue_module(tmp_path_factory.mktemp('glue'))


def _install(glue: ModuleType, gui: GuiStub, temp: Path, *, ok: bool) -> None:
    def save_everything(path: str, dp_obj: object) -> bool:
        del dp_obj
        target = Path(path) / WRITTEN
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b'STRING hi\n')
        return ok

    install_stubs(glue, gui, temp_dir_path=str(temp), save_everything=save_everything)


def _files(root: Path) -> set[str]:
    return {p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}


def test_export_clears_the_temp_folder_first(glue: ModuleType, tmp_path: Path) -> None:
    """Files left by an earlier export or import are removed, so they never reach the zip."""
    temp = tmp_path / 'temp_dir'
    (temp / STALE).parent.mkdir(parents=True)
    (temp / STALE).write_bytes(b'old')
    gui = GuiStub()
    _install(glue, gui, temp, ok=True)
    assert glue.save_profile_to_temp_dir(object()) is True
    assert _files(temp) == {WRITTEN}
    assert (gui.errors, gui.events) == ([], ['Done!'])


def test_failed_export_save_shows_error_and_returns_false(glue: ModuleType, tmp_path: Path) -> None:
    """A failed save shows 'Profile Export Failed', sets no status and returns False (the caller zips nothing)."""
    gui = GuiStub()
    _install(glue, gui, tmp_path / 'temp_dir', ok=False)
    assert glue.save_profile_to_temp_dir(object()) is False
    assert (gui.errors, gui.events) == (['Profile Export Failed'], [])
