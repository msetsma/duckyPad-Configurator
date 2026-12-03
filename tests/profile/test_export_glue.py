"""The GUI's Export step that writes the selected model to ``temp_dir_path`` before zipping.

The real ``save_flow.save_profile_to_temp_dir`` runs over the port fakes in
``save_fakes`` (step 7.7); ``save_everything`` is replaced through
``SaveSteps`` so the tests pin only the glue: the temp folder is cleared first,
and a failed save shows 'Profile Export Failed' and returns False so nothing
is zipped.
"""

from pathlib import Path

from app_state_support import make_session
from save_fakes import GuiStub, SaveRun, make_save_run

from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.domain.duck_objs import dp_profile
from dpconfig.service_layer import save_flow
from dpconfig.service_layer.save_flow import SaveSteps
from dpconfig.service_layer.session import Session
from dpconfig.service_layer.ui_ports import SavePorts


STALE = 'profile_Old/key99.txt'
WRITTEN = 'profile_A/key1.txt'


def _install(gui: GuiStub, temp: Path, *, ok: bool) -> SaveRun:
    def save_everything(state: Session, ports: SavePorts, path: str, dp_obj: object) -> bool:
        del state, ports, dp_obj
        target = Path(path) / WRITTEN
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b'STRING hi\n')
        return ok

    steps = SaveSteps(save_everything=save_everything, backup_dir_name=save_flow.make_backup_dir_name)
    return make_save_run(temp.parent, gui, make_session(), steps=steps, temp_dir_path=str(temp))


def _export(run: SaveRun) -> bool:
    return save_flow.save_profile_to_temp_dir(run.state, run.ports, DuckyPadDevice(), run.steps)


def _files(root: Path) -> set[str]:
    return {p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}


def test_export_clears_the_temp_folder_first(tmp_path: Path) -> None:
    """Files left by an earlier export or import are removed, so they never reach the zip."""
    temp = tmp_path / 'temp_dir'
    (temp / STALE).parent.mkdir(parents=True)
    (temp / STALE).write_bytes(b'old')
    gui = GuiStub()
    assert _export(_install(gui, temp, ok=True)) is True
    assert _files(temp) == {WRITTEN}
    assert (gui.errors, gui.events) == ([], ['Done!'])


def test_export_refuses_a_name_with_a_dot_at_the_end(tmp_path: Path) -> None:
    """B120: Windows may not write its folder; the temp folder of an earlier export is not touched."""
    temp = tmp_path / 'temp_dir'
    gui = GuiStub()
    run = _install(gui, temp, ok=True)
    profile = dp_profile()
    profile.name = 'Etc...'
    run.state.profiles.append(profile)
    assert _export(run) is False
    assert gui.errors == [save_flow.untrimmed_names_text(['Etc...'], 'Export')]
    assert gui.errors[0].endswith('Rename it, then Export again.')
    assert gui.events == ['Export cancelled']
    assert not temp.exists()


def test_failed_export_save_shows_error_and_returns_false(tmp_path: Path) -> None:
    """A failed save shows 'Profile Export Failed', sets no status and returns False (the caller zips nothing)."""
    gui = GuiStub()
    assert _export(_install(gui, tmp_path / 'temp_dir', ok=False)) is False
    assert (gui.errors, gui.events) == (['Profile Export Failed'], [])
