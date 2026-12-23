"""Known save/compile bugs, pinned as they behave today (docs/archive/tech-debt-fixed.md IDs).

When a bug is fixed, update the matching test deliberately.
"""

from pathlib import Path

import pytest
from app_state_support import make_session
from connect_fakes import ConnectRun, FakeGui, make_connect_run, session_of
from profile_services import service_load, service_save
from profile_support import TREES, add_blank_key, key_at, load_tree, make_dp_type, make_setting, tree_snapshot
from save_fakes import GuiStub, make_save_run

from dpconfig.adapters.profile_store import read_user_header, validate_data_objs
from dpconfig.adapters.sync_scan import get_file_sync_ops
from dpconfig.domain import duck_objs
from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD, DuckyPadDevice
from dpconfig.domain.domain_errors import CompileError, SaveError, ScriptTooLargeError
from dpconfig.service_layer import connect_flow, save_flow
from dpconfig.service_layer.compile_service import MAX_DSB_SIZE_DP20, compile_all_scripts
from dsvm_common import MAX_BIN_SIZE


UNKNOWN_DEVICE = 255


def _profile(name: str, scripts: dict[int, tuple[str, str]]) -> duck_objs.dp_profile:
    """A profile with keys at the given 0-based slots: slot -> (press, release)."""
    profile = duck_objs.dp_profile()
    profile.name = name
    for slot, (press, release) in scripts.items():
        add_blank_key(profile, slot)
        key = key_at(profile, slot)
        key.name = f'K{slot + 1}'
        key.script = press
        key.script_on_release = release
    return profile


def _save(profiles: list[duck_objs.dp_profile], out: Path, device_type: int = DP_MODEL_DUCKYPAD_PRO) -> None:
    service_save(profiles, str(out), device_type, make_setting())


def _files(out: Path) -> dict[str, object]:
    snapshot = tree_snapshot(out)
    files = snapshot['files']
    assert isinstance(files, dict)
    return files


def _compiled(profile: duck_objs.dp_profile) -> tuple[bytes | None, bytes | None]:
    compile_all_scripts([profile], make_setting())
    key = key_at(profile, 0)
    return key.binary_array, key.binary_array_on_release


def test_b2_release_compile_equals_compiling_it_alone() -> None:
    """B2 (fixed): the release bytecode equals compiling that script as a press script on its own."""
    press_script = 'USE_STDLIB\nMEMSET(0, 0, 4)\n'
    release_script = 'USE_STDLIB\nMEMSET(8, 1, 2)\n'
    press, release = _compiled(_profile('P', {0: (press_script, release_script)}))
    alone, _ = _compiled(_profile('A', {0: (release_script, '')}))
    assert press is not None
    assert release is not None
    assert release == alone
    assert release != press


def test_compile_error_writes_nothing(tmp_path: Path) -> None:
    profile = _profile('P', {0: ('NOT_A_COMMAND\n', '')})
    with pytest.raises(CompileError):
        _save([profile], tmp_path / 'out')
    assert not (tmp_path / 'out').exists()


def test_compile_failed_result_message() -> None:
    """A compile that returns is_success=False (here a broken USE_UH header, B53) names the key, the import line and the message.

    B21 (fixed): the dialog said only 'Compile failed'.
    """
    profile = _profile('P', {0: ('USE_UH\nSTRING x\n', '')})
    with pytest.raises(CompileError) as info:
        compile_all_scripts([profile], make_setting(['IF 1']))
    assert str(info.value) == 'ERROR on Profile [P] Key [K1]:\n-------\nUSE_UH line 1\nMissing END_IF'


def _press_len(profile: duck_objs.dp_profile) -> int:
    data = key_at(profile, 0).binary_array
    assert data is not None
    return len(data)


def _sized_script(pad: int) -> str:
    lines = [f'STRING {i:04d}' + 'x' * 90 for i in range(615)]
    return '\n'.join([*lines, 'STRING ' + 'y' * pad])


def test_b38_size_limit_boundary() -> None:
    """B38 (fixed): Save rejects len >= MAX_BIN_SIZE like the Pro firmware; the compiler accepts one byte more."""
    fits = _profile('P', {0: (_sized_script(16), '')})
    compile_all_scripts([fits], make_setting())
    assert _press_len(fits) == MAX_BIN_SIZE - 1
    exact = _profile('P', {0: (_sized_script(17), '')})
    with pytest.raises(ScriptTooLargeError) as info:
        compile_all_scripts([exact], make_setting())
    assert _press_len(exact) == MAX_BIN_SIZE
    assert str(info.value) == 'Script size too large!\n\nProfile: P\nKey: K1'


def test_b38_release_size_limit_boundary() -> None:
    """B38 (fixed) on the release script: MAX_BIN_SIZE - 1 bytes passes, exactly MAX_BIN_SIZE is rejected."""
    fits = _profile('P', {0: ('STRING a\n', _sized_script(16))})
    compile_all_scripts([fits], make_setting())
    assert len(key_at(fits, 0).binary_array_on_release or b'') == MAX_BIN_SIZE - 1
    exact = _profile('P', {0: ('STRING a\n', _sized_script(17))})
    with pytest.raises(ScriptTooLargeError) as info:
        compile_all_scripts([exact], make_setting())
    assert len(key_at(exact, 0).binary_array_on_release or b'') == MAX_BIN_SIZE
    assert str(info.value) == 'Script size too large!\n\nProfile: P\nKey: K1'


B121_TEXT = (
    'Script size too large!\n\nProfile: P\nKey: K1\n\nA duckyPad 2020 runs compiled scripts of at most 57343 bytes.'
)


def _dp20_sized_script(extra: int) -> str:
    """A script that compiles to ``MAX_DSB_SIZE_DP20 + extra`` bytes."""
    lines = [f'STRING {i:04d}' + 'x' * 90 for i in range(577)]
    probe = _profile('P', {0: ('\n'.join([*lines, 'STRING y']), '')})
    compile_all_scripts([probe], make_setting())
    pad = MAX_DSB_SIZE_DP20 + extra - _press_len(probe) + 1
    return '\n'.join([*lines, 'STRING ' + 'y' * pad])


@pytest.mark.parametrize('on_release', [False, True], ids=['press', 'release'])
def test_b121_a_2020_gets_at_most_57343_bytes(*, on_release: bool) -> None:
    """B121 (fixed): the 2020 firmware reads no byte past 57343; a Pro and an unknown model keep their limit."""

    def profile(extra: int) -> duck_objs.dp_profile:
        script = _dp20_sized_script(extra)
        return _profile('P', {0: ('STRING a\n', script) if on_release else (script, '')})

    fits = profile(0)
    compile_all_scripts([fits], make_setting(), device_type=DP_MODEL_OG_DUCKYPAD)
    sizes = {len(key_at(fits, 0).binary_array or b''), len(key_at(fits, 0).binary_array_on_release or b'')}
    assert max(sizes) == MAX_DSB_SIZE_DP20 == 57343
    too_large = profile(1)
    for other in (DP_MODEL_DUCKYPAD_PRO, 255, None):
        compile_all_scripts([too_large], make_setting(), device_type=other)
    with pytest.raises(ScriptTooLargeError) as info:
        compile_all_scripts([too_large], make_setting(), device_type=DP_MODEL_OG_DUCKYPAD)
    assert str(info.value) == B121_TEXT


def test_b121_a_key_a_2020_does_not_get_keeps_the_old_limit() -> None:
    compile_all_scripts(
        [_profile('P', {3: (_dp20_sized_script(1), '')})], make_setting(), device_type=DP_MODEL_OG_DUCKYPAD
    )


def test_b121_save_passes_the_target_model(tmp_path: Path) -> None:
    gui = GuiStub()
    run = make_save_run(tmp_path, gui, make_session(profiles=[_profile('P', {0: (_dp20_sized_script(1), '')})]))
    device = DuckyPadDevice()
    device.device_type = device.dp24
    assert save_flow.save_everything(run.state, run.ports, str(tmp_path / 'pro'), device) is True
    device.device_type = device.dp20
    assert save_flow.save_everything(run.state, run.ports, str(tmp_path / 'dp20'), device) is False
    assert gui.errors == [B121_TEXT]
    assert not (tmp_path / 'dp20').exists()


def test_b5_clearing_release_script_removes_release_dsb(tmp_path: Path) -> None:
    """B5 (fixed): clearing the release script drops its bytecode, so no .dsb is written."""
    profile = _profile('P', {0: ('STRING a\n', 'STRING b\n')})
    _save([profile], tmp_path / 'first')
    assert 'profile_P/key1-release.dsb' in _files(tmp_path / 'first')
    key_at(profile, 0).script_on_release = ''
    _save([profile], tmp_path / 'second')
    assert key_at(profile, 0).binary_array_on_release is None
    names = sorted(_files(tmp_path / 'second'))
    assert names == ['profile_P/config.txt', 'profile_P/key1.dsb', 'profile_P/key1.txt', 'profile_info.txt']


@pytest.mark.parametrize('release', ['\n', '\n\n', '\r\n', '   ', ' \t\n  \n'])
def test_b48_blank_release_script_writes_no_release_files(tmp_path: Path, release: str) -> None:
    """B48 (fixed): a release script of only whitespace/newlines counts as empty."""
    profile = _profile('P', {0: ('STRING a\n', release)})
    _save([profile], tmp_path / 'out')
    names = sorted(_files(tmp_path / 'out'))
    assert names == ['profile_P/config.txt', 'profile_P/key1.dsb', 'profile_P/key1.txt', 'profile_info.txt']
    assert key_at(profile, 0).binary_array_on_release is None


def test_b5_b48_phantom_release_after_real_release_removes_files(tmp_path: Path) -> None:
    """B5 + B48: a real release script replaced by the GUI's old phantom newline leaves no release files."""
    profile = _profile('P', {0: ('STRING a\n', 'STRING b\n')})
    _save([profile], tmp_path / 'first')
    key_at(profile, 0).script_on_release = '\n'
    _save([profile], tmp_path / 'second')
    files = _files(tmp_path / 'second')
    assert 'profile_P/key1-release.txt' not in files
    assert 'profile_P/key1-release.dsb' not in files


def test_non_blank_release_script_still_saved(tmp_path: Path) -> None:
    profile = _profile('P', {0: ('STRING a\n', '\nSTRING b\n')})
    _save([profile], tmp_path / 'out')
    files = _files(tmp_path / 'out')
    assert 'profile_P/key1-release.txt' in files
    assert 'profile_P/key1-release.dsb' in files


@pytest.mark.parametrize('second', ['Same', 'same', 'SAME'])
def test_b12_clashing_names_fail_before_any_write(tmp_path: Path, second: str) -> None:
    """B12 (fixed): names equal ignoring case fail with a clear text before anything is written."""
    profiles = [_profile('Same', {0: ('STRING a\n', '')}), _profile(second, {0: ('STRING b\n', '')})]
    with pytest.raises(SaveError) as info:
        _save(profiles, tmp_path / 'out')
    assert info.value.__cause__ is None
    assert str(info.value) == (
        'Save Failed:\n\nTwo or more profiles have the same name. Upper and lower case count as the same.\n\n'
        f'Same, {second}\n\nRename them and save again.'
    )
    assert not (tmp_path / 'out').exists()
    assert [profile.path for profile in profiles] == [None, None]


def test_b6_unknown_device_type_saves_2020_layout(tmp_path: Path) -> None:
    """B6/B13: any device_type but dp24 maps through the 2020 table; column 4 and up vanish.

    B6 is fixed in Connect (a cancelled Connect restores the previous target,
    ``test_connect_restore.py``), so Save no longer reaches this with an unknown
    device; the key-layout rule itself is unchanged (B13).
    """
    profile = _profile('P', {0: ('STRING a\n', ''), 3: ('STRING col4\n', ''), 20: ('MK_VOLUP\n', '')})
    _save([profile], tmp_path / 'out', UNKNOWN_DEVICE)
    files = _files(tmp_path / 'out')
    config = files['profile_P/config.txt']
    assert isinstance(config, dict)
    assert config['text'] == 'z1 K1\nBG_COLOR 84 22 180\n'
    assert sorted(files) == ['profile_P/config.txt', 'profile_P/key1.dsb', 'profile_P/key1.txt', 'profile_info.txt']


def test_b26_validate_makes_index_one_based() -> None:
    profile = _profile('P', {0: ('', ''), 36: ('', '')})
    validate_data_objs([profile], 'root')
    assert (key_at(profile, 0).index, key_at(profile, 36).index) == (1, 37)
    assert profile.path is not None
    assert Path(profile.path) == Path('root') / 'profile_P'


def test_b16_missing_user_header_clears_previous_lines(tmp_path: Path) -> None:
    """B16 (fixed): a folder with no ``user_header.txt`` loads an empty header."""
    assert read_user_header(str(tmp_path / 'user_header.txt')) == []
    setting = make_setting(['OLD HEADER'])
    service_load(str(tmp_path), True, setting)
    assert setting.user_header_line_list == []


def _gui_select_root_folder(glue: ConnectRun, root: Path, *, pro: bool) -> None:
    """Run the GUI's own ``select_root_folder`` on ``root`` for a Pro or a 2020 (no dialogs: the model is known)."""
    device = glue.state.device
    device.device_type = device.dp24 if pro else device.dp20
    assert connect_flow.select_root_folder(glue.state, glue.ports, str(root)) is True


def test_b16_header_does_not_leak_into_next_folder(tmp_path: Path) -> None:
    """B16 (fixed): the GUI's ``select_root_folder`` drops the previous folder's header when the next has none."""
    glue = make_connect_run(
        tmp_path, FakeGui(), make_session(device=make_dp_type(DP_MODEL_DUCKYPAD_PRO), settings=make_setting())
    )
    pro_header = read_user_header(str(TREES / 'pro_typical' / 'user_header.txt'))
    assert pro_header is not None
    assert pro_header[0] == 'DEFINE HDR_DELAY 25'
    _gui_select_root_folder(glue, TREES / 'pro_typical', pro=True)
    assert session_of(glue).settings.user_header_line_list == pro_header
    assert not (TREES / 'dp20_typical' / 'user_header.txt').exists()
    _gui_select_root_folder(glue, TREES / 'dp20_typical', pro=False)
    assert session_of(glue).settings.user_header_line_list == []


def test_b16_header_of_previous_folder_is_not_saved_into_next(tmp_path: Path) -> None:
    """B16 (fixed): Save after loading a header-less folder writes no ``user_header.txt``."""
    setting = make_setting(['OLD HEADER'])
    profiles = service_load(str(TREES / 'dp20_typical'), False, setting)
    out = tmp_path / 'out'
    service_save(profiles, str(out), DP_MODEL_DUCKYPAD_PRO, setting)
    assert not (out / 'user_header.txt').exists()


def test_save_into_existing_profile_folder_fails(tmp_path: Path) -> None:
    """Save expects a fresh folder: an existing profile_<name> makes mkdir fail."""
    out = tmp_path / 'out'
    (out / 'profile_P').mkdir(parents=True)
    with pytest.raises(SaveError) as info:
        _save([_profile('P', {})], out)
    assert isinstance(info.value.__cause__, FileExistsError)


def _sixty_four_profiles() -> list[duck_objs.dp_profile]:
    return [_profile(f'p{n}', {0: ('STRING x\n', '')}) for n in range(1, 65)]


def test_b3_saving_64_profiles_keeps_all_on_reload(tmp_path: Path) -> None:
    """B3 fixed: save writes '64 p64' to profile_info.txt and the loader keeps p64."""
    out = tmp_path / 'out'
    _save(_sixty_four_profiles(), out)
    files = _files(out)
    profile_info = files['profile_info.txt']
    assert isinstance(profile_info, dict)
    assert str(profile_info['text']).endswith('63 p63\n64 p64\n')
    assert 'profile_p64/key1.dsb' in files
    reloaded, _ = load_tree(out, is_dir_for_dp24=True)
    assert [p.name for p in reloaded] == [f'p{n}' for n in range(1, 65)]


def test_b3_load_then_save_64_profiles_plans_no_rmdir(tmp_path: Path) -> None:
    """B3 fixed: a device with 64 profiles, loaded then saved, syncs with no rmdir (p64 survives)."""
    device = tmp_path / 'device'
    _save(_sixty_four_profiles(), device)
    loaded, _ = load_tree(device, is_dir_for_dp24=True)
    assert len(loaded) == 64
    backup = tmp_path / 'backup'
    _save(loaded, backup)
    saved_dirs = sorted(p.name for p in backup.iterdir() if p.is_dir())
    assert saved_dirs == sorted(f'profile_p{n}' for n in range(1, 65))
    ops = get_file_sync_ops(str(device), str(backup))
    assert [op.action for op in ops if op.action == op.rmdir] == []
    assert ops == []


def test_profile_name_with_spaces_and_underscores_round_trips(tmp_path: Path) -> None:
    """profile_info.txt splits on the first space and the folder on the first '_': both keep the rest."""
    out = tmp_path / 'out'
    _save([_profile('My_Pro File', {0: ('STRING a\n', '')})], out)
    assert (out / 'profile_My_Pro File' / 'key1.txt').is_file()
    reloaded, _ = load_tree(out, is_dir_for_dp24=True)
    assert [p.name for p in reloaded] == ['My_Pro File']
