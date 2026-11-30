"""The real services and the GUI's glue must match the oracle on the edge cases the bug tests pin.

``test_profile_oracle_fidelity`` compares the two on the fixture trees. This
module does the same for hand-built models that reach the error and bug paths
(B2, B3, B5, B6, B12, B38, B48), and for the import / export functions. Every
case runs the real src services (via ``profile_services``, which repeats the
GUI's glue) and the oracle, and requires the same dialog text, files and model.
"""

import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from types import ModuleType

import pytest
from gui_glue_extract import GuiStub, install_stubs, load_glue_module
from legacy_oracle import (
    ExportJob,
    OracleError,
    TextPlatform,
    dp20_to_dp24_lookup_0idx,
    dp24_to_dp20_lookup_1idx,
    export_profiles,
    get_appropriate_key_index,
    import_profile_zip,
    make_dp_type,
    save_everything,
)
from profile_services import service_export, service_import, service_load, service_save
from profile_support import TREE_SOURCES, TREES, file_entry, key_at, make_setting, model_snapshot, tree_snapshot

import duck_objs
import key_layout
import profile_transfer
from domain_errors import DuckypadError
from hid_common import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD


NATIVE = TextPlatform()
UNKNOWN_DEVICE = 255
BACKUP_STAMP = '%Y-%m-%dT%H-%M-%S'
MEMSET_SCRIPT = 'USE_STDLIB\nMEMSET(0, 0, 4)\n'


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
    """A hand-built model saved once (or twice, for B5) by both implementations."""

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
        service_save(profiles, str(out), device, setting, NATIVE)
    except DuckypadError as e:
        return [str(e)]
    return []


def _oracle_save(
    profiles: list[duck_objs.dp_profile], setting: duck_objs.dp_global_settings, out: Path, device: int
) -> list[str]:
    try:
        save_everything(profiles, str(out), make_dp_type(device), setting, NATIVE)
    except OracleError as e:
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
    # OSError messages hold repr(path), which doubles backslashes on Windows.
    errors = [
        e.replace(str(out), '<ROOT>').replace(repr(str(out))[1:-1], '<ROOT>')
        for e in save(profiles, setting, out, scenario.device_type)
    ]
    files = tree_snapshot(out) if out.exists() else None
    return {'errors': errors, 'files': files, 'model': model_snapshot(profiles, setting, out)}


@pytest.mark.parametrize('name', sorted(SCENARIOS))
def test_scenario_matches_oracle(name: str, tmp_path: Path) -> None:
    scenario = SCENARIOS[name]
    service_result = _run(scenario, _service_save, tmp_path / 'service')
    oracle_result = _run(scenario, _oracle_save, tmp_path / 'oracle')
    assert oracle_result == service_result


def test_lookup_tables_and_index_mapping_match_oracle() -> None:
    assert dict(key_layout.DP24_TO_DP20_LOOKUP_1IDX) == dp24_to_dp20_lookup_1idx
    assert dict(key_layout.DP20_TO_DP24_LOOKUP_0IDX) == dp20_to_dp24_lookup_0idx
    for device in (DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD, UNKNOWN_DEVICE):
        dp_obj = make_dp_type(device)
        for index in range(-2, 72):
            assert get_appropriate_key_index(index, dp_obj) == key_layout.get_appropriate_key_index(index, device)


# ---------------------------------------------------------------- import / export


def _zip_snapshot(zip_path: Path) -> dict[str, object]:
    with zipfile.ZipFile(zip_path) as zf:
        return {info.filename: file_entry(zf.read(info), info.filename) for info in zf.infolist()}


def _export_outcome(profiles: list[duck_objs.dp_profile], setting: duck_objs.dp_global_settings, work: Path) -> object:
    zips = {p.name: _zip_snapshot(p) for p in sorted((work / 'zips').iterdir())}
    temp = work / 'temp_dir'
    return {'zips': zips, 'temp': tree_snapshot(temp), 'model': model_snapshot(profiles, setting, temp)}


@pytest.mark.parametrize('tree', ['pro_typical', 'dp20_typical'])
def test_export_matches_oracle(tree: str, tmp_path: Path) -> None:
    selection = [2, 0, 99]
    results = []
    for side, export in (('service', service_export), ('oracle', export_profiles)):
        work = tmp_path / side
        (work / 'zips').mkdir(parents=True)
        setting = make_setting()
        profiles = service_load(str(TREES / tree), TREE_SOURCES[tree], setting, NATIVE)
        export(profiles, setting, ExportJob(selection, str(work / 'temp_dir'), str(work / 'zips')), NATIVE)
        results.append(_export_outcome(profiles, setting, work))
    assert results[1] == results[0]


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


def _oracle_import(archive: Path, temp: Path) -> dict[str, object]:
    try:
        profile = import_profile_zip(str(archive), str(temp))
    except OracleError as e:
        return {'errors': [str(e)], 'model': model_snapshot([], make_setting(), temp)}
    return {'errors': [], 'model': model_snapshot([profile], make_setting(), temp)}


@pytest.mark.parametrize('name', sorted(IMPORT_ARCHIVES))
def test_import_matches_oracle(name: str, tmp_path: Path) -> None:
    service_result = _service_import(_make_archive(name, tmp_path / 'service_zip'), tmp_path / 'service_temp')
    oracle_result = _oracle_import(_make_archive(name, tmp_path / 'oracle_zip'), tmp_path / 'oracle_temp')
    assert oracle_result == service_result


# ---------------------------------------------------------------- the GUI's own glue
# ``profile_services`` repeats the GUI's glue; the tests below run the real glue
# functions of ``src/duckypad_config.py`` (lifted out with ``ast``) against the
# oracle, so a change in the GUI's dialogs, status text or order is caught too.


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
        install_stubs(glue, gui, profile_list=profiles, this_global_setting=setting)
        ok = glue.save_everything(str(out), make_dp_type(device))
        assert ok is (not gui.errors)
        _check_status_events(gui.events, gui.errors)
        return gui.errors

    return _save


@pytest.mark.parametrize('name', sorted(SCENARIOS))
def test_gui_save_scenario_matches_oracle(glue: ModuleType, name: str, tmp_path: Path) -> None:
    scenario = SCENARIOS[name]
    gui_result = _run(scenario, _gui_saver(glue), tmp_path / 'gui')
    oracle_result = _run(scenario, _oracle_save, tmp_path / 'oracle')
    assert oracle_result == gui_result


def _gui_import(glue: ModuleType, archive: Path | None, temp: Path) -> dict[str, object]:
    gui = GuiStub(open_path='' if archive is None else str(archive))
    profiles: list[duck_objs.dp_profile] = []
    install_stubs(glue, gui, profile_list=profiles, temp_dir_path=str(temp))
    glue.import_profile_click()
    assert gui.infos == ['Select a duckyPad_Profile.zip file']
    return {'errors': gui.errors, 'model': model_snapshot(profiles, make_setting(), temp)}


@pytest.mark.parametrize('name', sorted(IMPORT_ARCHIVES))
def test_gui_import_matches_oracle(glue: ModuleType, name: str, tmp_path: Path) -> None:
    gui_result = _gui_import(glue, _make_archive(name, tmp_path / 'gui_zip'), tmp_path / 'gui_temp')
    oracle_result = _oracle_import(_make_archive(name, tmp_path / 'oracle_zip'), tmp_path / 'oracle_temp')
    assert oracle_result == gui_result


def test_gui_import_cancel_does_nothing(glue: ModuleType, tmp_path: Path) -> None:
    """An empty file choice returns before anything is unzipped or appended."""
    result = _gui_import(glue, None, tmp_path / 'temp')
    assert (result['errors'], (tmp_path / 'temp').exists()) == ([], False)
    assert result == {'errors': [], 'model': model_snapshot([], make_setting(), tmp_path / 'temp')}


@pytest.mark.parametrize('tree', ['pro_typical', 'dp20_typical'])
def test_gui_export_temp_save_matches_oracle(glue: ModuleType, tree: str, tmp_path: Path) -> None:
    selection = [2, 0, 99]
    gui_work = tmp_path / 'gui'
    (gui_work / 'zips').mkdir(parents=True)
    setting = make_setting()
    profiles = service_load(str(TREES / tree), TREE_SOURCES[tree], setting, NATIVE)
    gui = GuiStub()
    install_stubs(
        glue, gui, profile_list=profiles, this_global_setting=setting, temp_dir_path=str(gui_work / 'temp_dir')
    )
    assert glue.save_profile_to_temp_dir(make_dp_type(DP_MODEL_DUCKYPAD_PRO)) is True
    assert gui.events[-1] == 'Done!'
    profile_transfer.zip_profiles(profiles, selection, str(gui_work / 'zips'))
    oracle_work = tmp_path / 'oracle'
    (oracle_work / 'zips').mkdir(parents=True)
    oracle_setting = make_setting()
    oracle_profiles = service_load(str(TREES / tree), TREE_SOURCES[tree], oracle_setting, NATIVE)
    job = ExportJob(selection, str(oracle_work / 'temp_dir'), str(oracle_work / 'zips'))
    export_profiles(oracle_profiles, oracle_setting, job, NATIVE)
    gui_outcome = _export_outcome(profiles, setting, gui_work)
    assert _export_outcome(oracle_profiles, oracle_setting, oracle_work) == gui_outcome


@pytest.mark.parametrize(
    ('device', 'prefix'),
    [
        (DP_MODEL_DUCKYPAD_PRO, 'duckyPad_Pro_backup_'),
        (DP_MODEL_OG_DUCKYPAD, 'duckyPad_backup_'),
        (0, 'duckyPad_backup_'),
    ],
)
def test_gui_backup_dir_name(glue: ModuleType, device: int, prefix: str) -> None:
    install_stubs(glue, GuiStub(), THIS_DUCKYPAD=make_dp_type(device))
    before = datetime.now().astimezone().strftime(BACKUP_STAMP)
    name = glue.make_backup_dir_name()
    after = datetime.now().astimezone().strftime(BACKUP_STAMP)
    # ISO-like stamps sort as text, so the name lies between the two readings.
    assert prefix + before <= name <= prefix + after
    assert len(name) == len(prefix + before)
