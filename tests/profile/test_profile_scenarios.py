"""Edge-case saves, imports and exports, through the real services and the GUI's own glue.

Hand-built models reach the error and bug paths (B2, B3, B5, B6, B12, B38,
B48, B50) that the fixture trees do not. Each case is saved by the real
``compile_service`` + ``profile_store`` (via ``profile_services``) and pinned
in ``goldens/scenarios/<name>.json``: the dialog text, the files written and the
model after the save. The GUI's glue (``src/duckypad_config.py``, lifted out by
``gui_glue_extract``) must produce the same golden, so a change in its dialogs,
status text or order is caught too. Import archives and exports work the same
way (``goldens/import/``, ``goldens/export_selection/``).

Every text file is saved as UTF-8 with LF on every OS (B54), so the files are
compared byte for byte; error texts go through ``portable_message``. The
goldens are the same on every OS.

``b6_unknown_device`` still pins how Save maps an unknown device type. B6 is
fixed in Connect, which now restores the previous target instead of leaving
the type unknown (``test_connect_restore.py``), so the golden is unchanged.
"""

import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from types import ModuleType

import pytest
from gui_glue_extract import GuiStub, app_state_of, install_stubs, load_glue_module, make_app_state
from profile_services import ExportJob, service_export, service_import, service_load, service_save
from profile_support import (
    TREE_SOURCES,
    TREES,
    check_golden,
    file_entry,
    key_at,
    make_dp_type,
    make_setting,
    model_snapshot,
    portable_message,
    tree_snapshot,
)

import duck_objs
import profile_transfer
from domain_errors import DuckypadError
from hid_common import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD


UNKNOWN_DEVICE = 255
BACKUP_STAMP = '%Y-%m-%dT%H-%M-%S'
MEMSET_SCRIPT = 'USE_STDLIB\nMEMSET(0, 0, 4)\n'
EXPORT_SELECTION = (2, 0, 99)
EXPORT_TREES = ('dp20_typical', 'pro_typical')


def _profile(name: str, scripts: dict[int, tuple[str | None, str]]) -> duck_objs.dp_profile:
    profile = duck_objs.dp_profile()
    profile.name = name
    for slot, (press, release) in scripts.items():
        profile.add_key_if_doesnt_exist(slot)
        key = key_at(profile, slot)
        key.name = f'K{slot + 1}'
        vars(key)['script'] = press  # None is a legal legacy state (see None-script scenario)
        key.script_on_release = release
    return profile


def _sized_script(pad: int) -> str:
    # pad=16 compiles to MAX_BIN_SIZE - 1 bytes, pad=17 to exactly MAX_BIN_SIZE.
    lines = [f'STRING {i:04d}' + 'x' * 90 for i in range(615)]
    return '\n'.join([*lines, 'STRING ' + 'y' * pad])


def _decorated() -> list[duck_objs.dp_profile]:
    profile = _profile('Deco', {0: ('STRING a\n', ''), 3: ('STRING col4\n', ''), 20: ('MK_VOLUP\n', '')})
    profile.kd_color = (1, 2, 3)
    profile.dim_unused = False
    profile.is_landscape = True
    profile.is_upper_re_halfstep = True
    profile.is_lower_re_halfstep = True
    first = key_at(profile, 0)
    first.name_line2 = 'two'
    first.allow_abort = True
    first.dont_repeat = True
    first.color = (9, 8, 7)
    key_at(profile, 20).color = (4, 5, 6)
    return [profile]


def _script_none() -> list[duck_objs.dp_profile]:
    # validate_data_objs (which turns None into '') runs after compile_all_scripts.
    return [_profile('P', {0: (None, '')})]


@dataclass(frozen=True)
class Scenario:
    """A hand-built model saved once (or twice, for B5)."""

    build: Callable[[], list[duck_objs.dp_profile]]
    device_type: int = DP_MODEL_DUCKYPAD_PRO
    header: tuple[str, ...] = ()
    clear_release_then_resave: bool = False
    stale_header_in_out: bool = False


SCENARIOS = {
    'b2_memset_press_and_release': Scenario(lambda: [_profile('P', {0: (MEMSET_SCRIPT, MEMSET_SCRIPT)})]),
    'unknown_command': Scenario(lambda: [_profile('P', {2: ('NOT_A_COMMAND\n', '')})]),
    'b38_one_below_limit': Scenario(lambda: [_profile('P', {0: (_sized_script(16), '')})]),
    'b38_exactly_limit': Scenario(lambda: [_profile('P', {0: (_sized_script(17), '')})]),
    'b12_duplicate_names': Scenario(lambda: [_profile('Same', {0: ('STRING a\n', '')}), _profile('Same', {})]),
    'b6_unknown_device': Scenario(_decorated, device_type=UNKNOWN_DEVICE),
    'decorated_pro': Scenario(_decorated),
    'decorated_dp20_b50': Scenario(_decorated, device_type=DP_MODEL_OG_DUCKYPAD),
    'b48_newline_release': Scenario(lambda: [_profile('P', {0: ('STRING a\n', '\n')})]),
    'whitespace_release': Scenario(lambda: [_profile('P', {0: ('', '   ')})]),
    'b5_stale_release_dsb': Scenario(
        lambda: [_profile('P', {0: ('STRING a\n', 'STRING b\n')})], clear_release_then_resave=True
    ),
    'b3_sixty_four_profiles': Scenario(lambda: [_profile(f'p{n}', {0: ('STRING x\n', '')}) for n in range(1, 65)]),
    'script_none_fails_compile': Scenario(_script_none),
    'empty_header_deletes_stale_file': Scenario(lambda: [_profile('P', {})], stale_header_in_out=True),
    'header_written': Scenario(
        lambda: [_profile('P', {0: ('USE_UH\nSTRING $HDR\n', '')})], header=('VAR $HDR = 5', 'DEFINE X 1')
    ),
}

SaveFn = Callable[[list[duck_objs.dp_profile], duck_objs.dp_global_settings, Path, int], list[str]]


def _service_save(
    profiles: list[duck_objs.dp_profile], setting: duck_objs.dp_global_settings, out: Path, device: int
) -> list[str]:
    try:
        service_save(profiles, str(out), device, setting)
    except DuckypadError as e:
        return [str(e)]
    return []


def _run(scenario: Scenario, save: SaveFn, work: Path) -> dict[str, object]:
    profiles = scenario.build()
    setting = make_setting(scenario.header)
    out = work / 'out'
    if scenario.stale_header_in_out:
        out.mkdir(parents=True)
        (out / 'user_header.txt').write_bytes(b'stale\n')
    if scenario.clear_release_then_resave:
        save(profiles, setting, work / 'first', scenario.device_type)
        for key in profiles[0].keylist:
            if key is not None:
                key.script_on_release = ''
    errors = [portable_message(e, out) for e in save(profiles, setting, out, scenario.device_type)]
    files = tree_snapshot(out) if out.exists() else None
    return {'errors': errors, 'files': files, 'model': model_snapshot(profiles, setting, out)}


@pytest.mark.parametrize('name', sorted(SCENARIOS))
def test_scenario_matches_golden(name: str, tmp_path: Path) -> None:
    check_golden(f'scenarios/{name}.json', _run(SCENARIOS[name], _service_save, tmp_path))


# ---------------------------------------------------------------- import / export


def _zip_snapshot(zip_path: Path) -> dict[str, object]:
    with zipfile.ZipFile(zip_path) as zf:
        return {info.filename: file_entry(zf.read(info), info.filename) for info in zf.infolist()}


def _export_outcome(profiles: list[duck_objs.dp_profile], setting: duck_objs.dp_global_settings, work: Path) -> object:
    zips = {p.name: _zip_snapshot(p) for p in sorted((work / 'zips').iterdir())}
    temp = work / 'temp_dir'
    return {'zips': zips, 'temp': tree_snapshot(temp), 'model': model_snapshot(profiles, setting, temp)}


def _load_export_tree(tree: str, work: Path) -> tuple[list[duck_objs.dp_profile], duck_objs.dp_global_settings]:
    (work / 'zips').mkdir(parents=True)
    setting = make_setting()
    profiles = service_load(str(TREES / tree), TREE_SOURCES[tree], setting)
    return profiles, setting


@pytest.mark.parametrize('tree', EXPORT_TREES)
def test_export_selection_matches_golden(tree: str, tmp_path: Path) -> None:
    """Out-of-order selection with an out-of-range index."""
    profiles, setting = _load_export_tree(tree, tmp_path)
    service_export(profiles, setting, ExportJob(EXPORT_SELECTION, str(tmp_path / 'temp_dir'), str(tmp_path / 'zips')))
    check_golden(f'export_selection/{tree}.json', _export_outcome(profiles, setting, tmp_path))


def _write_zip(path: Path, members: dict[str, str]) -> Path:
    with zipfile.ZipFile(path, 'w') as zf:
        for name, text in members.items():
            zf.writestr(name, text)
    return path


IMPORT_ARCHIVES: dict[str, dict[str, str] | None] = {
    'valid': {'profile_X/config.txt': 'z4 Four\nBG_COLOR 1 2 3\n', 'profile_X/key4.txt': 'STRING 4\n'},
    'bare_profile_dir': {'profile/config.txt': 'z1 A\n', 'profile/key1.txt': 'STRING a\n'},
    'no_profile_dir': {'other/config.txt': 'z1 A\n'},
    'too_many_members': {f'profile_A/f{i}.txt': '' for i in range(257)},
    'not_a_zip': None,
}


def _make_archive(name: str, folder: Path) -> Path:
    folder.mkdir(parents=True)
    members = IMPORT_ARCHIVES[name]
    if members is None:
        path = folder / 'broken.zip'
        path.write_bytes(b'not a zip file')
        return path
    return _write_zip(folder / 'x.zip', members)


def _service_import(archive: Path, temp: Path) -> dict[str, object]:
    try:
        profile = service_import(str(archive), str(temp))
    except DuckypadError as e:
        return {'errors': [str(e)], 'model': model_snapshot([], make_setting(), temp)}
    return {'errors': [], 'model': model_snapshot([profile], make_setting(), temp)}


@pytest.mark.parametrize('name', sorted(IMPORT_ARCHIVES))
def test_import_matches_golden(name: str, tmp_path: Path) -> None:
    result = _service_import(_make_archive(name, tmp_path / 'zip'), tmp_path / 'temp')
    check_golden(f'import/{name}.json', result)


# ---------------------------------------------------------------- the GUI's own glue
# ``profile_services`` repeats the GUI's glue; the tests below run the real glue
# functions of ``src/duckypad_config.py`` (lifted out with ``ast``) against the
# goldens written by the service tests above.


@pytest.fixture(scope='module')
def glue(tmp_path_factory: pytest.TempPathFactory) -> ModuleType:
    """The GUI's service glue as an importable module with Tk stubbed out."""
    return load_glue_module(tmp_path_factory.mktemp('glue'))


def _check_status_events(events: list[str], errors: list[str]) -> None:
    """Status text of one GUI save: none on a compile error, else Saving..., Writing ..., [Save FAILED!]."""
    if errors and not events:
        return  # compile error: dialog only, the status line is untouched
    assert events[:2] == ['Saving...', '<update>']
    writes = events[2:]
    if errors:
        assert writes[-1] == 'Save FAILED!'
        writes = writes[:-1]
    statuses = writes[0::2]
    assert all(s.startswith('Writing ') and s.endswith('...') for s in statuses)
    assert writes[1::2] == ['<update>'] * len(statuses)


def _gui_saver(glue: ModuleType) -> SaveFn:
    def _save(
        profiles: list[duck_objs.dp_profile], setting: duck_objs.dp_global_settings, out: Path, device: int
    ) -> list[str]:
        gui = GuiStub()
        install_stubs(glue, gui, APP_STATE=make_app_state(profiles=profiles, settings=setting))
        ok = glue.save_everything(str(out), make_dp_type(device))
        # Save compiles the model in place: APP_STATE keeps the caller's objects.
        state = app_state_of(glue)
        assert state.profiles is profiles
        assert state.settings is setting
        assert ok is (not gui.errors)
        _check_status_events(gui.events, gui.errors)
        return gui.errors

    return _save


@pytest.mark.parametrize('name', sorted(SCENARIOS))
def test_gui_save_scenario_matches_golden(glue: ModuleType, name: str, tmp_path: Path) -> None:
    gui_result = _run(SCENARIOS[name], _gui_saver(glue), tmp_path)
    check_golden(f'scenarios/{name}.json', gui_result, writable=False)


def _gui_import(glue: ModuleType, archive: Path | None, temp: Path) -> dict[str, object]:
    gui = GuiStub(open_path='' if archive is None else str(archive))
    install_stubs(glue, gui, APP_STATE=make_app_state(profiles=[]), temp_dir_path=str(temp))
    glue.import_profile_click()
    assert gui.infos == ['Select a duckyPad_Profile.zip file']
    return {'errors': gui.errors, 'model': model_snapshot(app_state_of(glue).profiles, make_setting(), temp)}


@pytest.mark.parametrize('name', sorted(IMPORT_ARCHIVES))
def test_gui_import_matches_golden(glue: ModuleType, name: str, tmp_path: Path) -> None:
    gui_result = _gui_import(glue, _make_archive(name, tmp_path / 'zip'), tmp_path / 'temp')
    check_golden(f'import/{name}.json', gui_result, writable=False)


def test_gui_import_cancel_does_nothing(glue: ModuleType, tmp_path: Path) -> None:
    """An empty file choice returns before anything is unzipped or appended."""
    result = _gui_import(glue, None, tmp_path / 'temp')
    assert (result['errors'], (tmp_path / 'temp').exists()) == ([], False)
    assert result == {'errors': [], 'model': model_snapshot([], make_setting(), tmp_path / 'temp')}


@pytest.mark.parametrize('tree', EXPORT_TREES)
def test_gui_export_temp_save_matches_golden(glue: ModuleType, tree: str, tmp_path: Path) -> None:
    profiles, setting = _load_export_tree(tree, tmp_path)
    gui = GuiStub()
    install_stubs(
        glue,
        gui,
        APP_STATE=make_app_state(profiles=profiles, settings=setting),
        temp_dir_path=str(tmp_path / 'temp_dir'),
    )
    assert glue.save_profile_to_temp_dir(make_dp_type(DP_MODEL_DUCKYPAD_PRO)) is True
    # The export zips the model the temp save compiled in place.
    state = app_state_of(glue)
    assert state.profiles is profiles
    assert state.settings is setting
    assert gui.events[-1] == 'Done!'
    profile_transfer.zip_profiles(profiles, EXPORT_SELECTION, str(tmp_path / 'zips'))
    check_golden(f'export_selection/{tree}.json', _export_outcome(profiles, setting, tmp_path), writable=False)


@pytest.mark.parametrize(
    ('device', 'prefix'),
    [
        (DP_MODEL_DUCKYPAD_PRO, 'duckyPad_Pro_backup_'),
        (DP_MODEL_OG_DUCKYPAD, 'duckyPad_backup_'),
        (0, 'duckyPad_backup_'),
    ],
)
def test_gui_backup_dir_name(glue: ModuleType, device: int, prefix: str) -> None:
    install_stubs(glue, GuiStub(), APP_STATE=make_app_state(device=make_dp_type(device)))
    before = datetime.now().astimezone().strftime(BACKUP_STAMP)
    name = glue.make_backup_dir_name()
    after = datetime.now().astimezone().strftime(BACKUP_STAMP)
    # ISO-like stamps sort as text, so the name lies between the two readings.
    assert prefix + before <= name <= prefix + after
    assert len(name) == len(prefix + before)
