"""The oracle must match the GUI code on the edge cases the bug tests pin.

``test_profile_oracle_fidelity`` compares the two on the fixture trees. This
module does the same for hand-built models that reach the error and bug paths
(B2, B3, B5, B6, B12, B38, B48), and for the import / export functions. Every
case runs the real GUI functions (via ``profile_gui_extract``) and the oracle,
and requires the same dialog text, files and model.
"""

import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

import pytest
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
from profile_gui_extract import DialogStub, install_stubs, load_gui_module
from profile_support import TREE_SOURCES, TREES, file_entry, key_at, make_setting, model_snapshot, tree_snapshot

import duck_objs
from hid_common import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD


NATIVE = TextPlatform()
UNKNOWN_DEVICE = 255
MEMSET_SCRIPT = 'USE_STDLIB\nMEMSET(0, 0, 4)\n'


@pytest.fixture(scope='module')
def gui(tmp_path_factory: pytest.TempPathFactory) -> ModuleType:
    """The GUI's profile functions as an importable module with Tk stubbed out."""
    return load_gui_module(tmp_path_factory.mktemp('gui'))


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


def _gui_saver(gui: ModuleType) -> SaveFn:
    def _save(
        profiles: list[duck_objs.dp_profile], setting: duck_objs.dp_global_settings, out: Path, device: int
    ) -> list[str]:
        dialogs = DialogStub()
        install_stubs(gui, dialogs, profile_list=profiles, this_global_setting=setting)
        gui.save_everything(str(out), make_dp_type(device))
        return dialogs.errors

    return _save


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
def test_scenario_matches_gui(gui: ModuleType, name: str, tmp_path: Path) -> None:
    scenario = SCENARIOS[name]
    gui_result = _run(scenario, _gui_saver(gui), tmp_path / 'gui')
    oracle_result = _run(scenario, _oracle_save, tmp_path / 'oracle')
    assert oracle_result == gui_result


def test_lookup_tables_and_index_mapping_match_gui(gui: ModuleType) -> None:
    assert gui.dp24_to_dp20_lookup_1idx == dp24_to_dp20_lookup_1idx
    assert gui.dp20_to_dp24_lookup_0idx == dp20_to_dp24_lookup_0idx
    for device in (DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD, UNKNOWN_DEVICE):
        dp_obj = make_dp_type(device)
        for index in range(-2, 72):
            assert get_appropriate_key_index(index, dp_obj) == gui.get_appropriate_key_index(index, dp_obj)


# ---------------------------------------------------------------- import / export


def _zip_snapshot(zip_path: Path) -> dict[str, object]:
    with zipfile.ZipFile(zip_path) as zf:
        return {info.filename: file_entry(zf.read(info), info.filename) for info in zf.infolist()}


def _export_outcome(profiles: list[duck_objs.dp_profile], setting: duck_objs.dp_global_settings, work: Path) -> object:
    zips = {p.name: _zip_snapshot(p) for p in sorted((work / 'zips').iterdir())}
    temp = work / 'temp_dir'
    return {'zips': zips, 'temp': tree_snapshot(temp), 'model': model_snapshot(profiles, setting, temp)}


@pytest.mark.parametrize('tree', ['pro_typical', 'dp20_typical'])
def test_export_matches_gui(gui: ModuleType, tree: str, tmp_path: Path) -> None:
    selection = [2, 0, 99]
    results = []
    for side in ('gui', 'oracle'):
        work = tmp_path / side
        (work / 'zips').mkdir(parents=True)
        setting = make_setting()
        profiles = duck_objs.build_profile(str(TREES / tree))
        gui.load_user_header(str(TREES / tree / 'user_header.txt'), setting)
        if TREE_SOURCES[tree] is False:
            gui.convert_key_order_dp20_to_dp24(profiles)
        if side == 'gui':
            install_stubs(
                gui,
                DialogStub(),
                profile_list=profiles,
                this_global_setting=setting,
                temp_dir_path=str(work / 'temp_dir'),
            )
            assert gui.save_profile_to_temp_dir(make_dp_type(DP_MODEL_DUCKYPAD_PRO)) is True
            gui.zip_profiles(selection, str(work / 'zips'))
        else:
            export_profiles(profiles, setting, ExportJob(selection, str(work / 'temp_dir'), str(work / 'zips')), NATIVE)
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


def _gui_import(gui: ModuleType, archive: Path, temp: Path) -> dict[str, object]:
    dialogs = DialogStub(open_path=str(archive))
    profiles: list[duck_objs.dp_profile] = []
    install_stubs(gui, dialogs, profile_list=profiles, temp_dir_path=str(temp))
    gui.import_profile_click()
    return {'errors': dialogs.errors, 'model': model_snapshot(gui.profile_list, make_setting(), temp)}


def _oracle_import(archive: Path, temp: Path) -> dict[str, object]:
    try:
        profile = import_profile_zip(str(archive), str(temp))
    except OracleError as e:
        return {'errors': [str(e)], 'model': model_snapshot([], make_setting(), temp)}
    return {'errors': [], 'model': model_snapshot([profile], make_setting(), temp)}


@pytest.mark.parametrize('name', sorted(IMPORT_ARCHIVES))
def test_import_matches_gui(gui: ModuleType, name: str, tmp_path: Path) -> None:
    gui_result = _gui_import(gui, _make_archive(name, tmp_path / 'gui_zip'), tmp_path / 'gui_temp')
    oracle_result = _oracle_import(_make_archive(name, tmp_path / 'oracle_zip'), tmp_path / 'oracle_temp')
    assert oracle_result == gui_result


def test_import_cancel_does_nothing(gui: ModuleType, tmp_path: Path) -> None:
    """An empty file choice returns before anything is unzipped or appended."""
    dialogs = DialogStub(open_path='')
    profiles: list[duck_objs.dp_profile] = []
    install_stubs(gui, dialogs, profile_list=profiles, temp_dir_path=str(tmp_path / 'temp'))
    gui.import_profile_click()
    assert (profiles, dialogs.errors, (tmp_path / 'temp').exists()) == ([], [], False)
