"""F2 preparation slice 3: the export's order, without Tk (the GUI step is ``step_export`` of the handler runner)."""

from collections.abc import Callable, Sequence
from pathlib import Path

import pytest
from app_state_support import make_app_state
from save_fakes import RecordingGui, SaveRun, make_save_run

from dpconfig.domain.duck_objs import dp_profile
from dpconfig.service_layer import export_flow
from dpconfig.service_layer.app_state import AppState
from dpconfig.service_layer.startup_checks import STDLIB_FETCH


def _profile(name: str) -> dp_profile:
    profile = dp_profile()
    profile.name = name
    return profile


def _export(run: SaveRun, state: AppState, calls: list[str], *, see_files: bool) -> None:
    def zip_profiles(
        profiles: Sequence[dp_profile], selection: Sequence[int], out: str, zip_folder: Callable[[str, str], object]
    ) -> None:
        calls.append(f'zip_profiles:{[profiles[index].name for index in selection]}:{out}')
        zip_folder('source', 'a.zip')

    def ask_yesno(title: str, text: str) -> bool:
        calls.append(f'ask:{title}:{text}')
        return see_files

    deps = export_flow.ExportDeps(
        zip_profiles=zip_profiles,
        zip_directory=lambda source, zip_path: calls.append(f'zip:{source}:{zip_path}'),
        ask_yesno=ask_yesno,
        open_folder=lambda path: calls.append(f'open:{path}'),
    )
    export_flow.save_and_zip(state, run.ports, deps, [1], 'out')


@pytest.mark.parametrize(('see_files', 'opened'), [(True, ['open:out']), (False, [])])
def test_export_saves_zips_on_the_file_job_then_asks(tmp_path: Path, see_files: bool, opened: list[str]) -> None:
    state, calls, jobs = make_app_state(profiles=[_profile('One'), _profile('Two')]), [], []

    def file_job[T](call: Callable[[], T]) -> T:
        jobs.append(len(calls))
        return call()

    _export(
        make_save_run(tmp_path, RecordingGui(), state.session, file_job=file_job), state, calls, see_files=see_files
    )
    assert calls == [
        "zip_profiles:['Two']:out",
        'zip:source:a.zip',
        'ask:Info:Export Complete!\n\nFeel Free to Share Them!\n\nSee the Files?',
        *opened,
    ]
    assert jobs[-1] == 1
    assert sorted(path.name for path in (tmp_path / 'temp_dir').iterdir() if path.is_dir()) == [
        'profile_One',
        'profile_Two',
    ]


def test_a_refused_temp_save_zips_and_asks_nothing(tmp_path: Path) -> None:
    """B120: a name that ends in a space stops the export in ``save_profile_to_temp_dir``."""
    state, calls, gui = make_app_state(profiles=[_profile('One '), _profile('Two')]), [], RecordingGui()
    _export(make_save_run(tmp_path, gui, state.session), state, calls, see_files=True)
    assert calls == []
    assert [kind for kind, _ in gui.titles] != []


def test_export_uses_the_running_stdlib_fetch_before_the_save(tmp_path: Path) -> None:
    state, gui, calls = make_app_state(profiles=[_profile('One'), _profile('Two')]), RecordingGui(), []
    state.background.start(STDLIB_FETCH, lambda: None, lambda result: gui.calls.append('stdlib'))
    _export(make_save_run(tmp_path, gui, state.session), state, calls, see_files=False)
    assert gui.calls.index('stdlib') < next(i for i, call in enumerate(gui.calls) if call == 'status:Done!')
