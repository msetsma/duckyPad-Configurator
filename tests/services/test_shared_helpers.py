"""Characterize the helpers that left shared.py in step L1b and the ones it keeps.

Script prefix (compile_service), key-slot ranges and constants (dp_constants),
rgb_to_hex (ui_text), ensure_dir, last_two_levels and the app-data paths (shared).
"""

import sys
from pathlib import Path
from types import SimpleNamespace

import platformdirs
import pytest

from dpconfig.adapters import shared
from dpconfig.domain import dp_constants
from dpconfig.domain.duck_objs import dp_key
from dpconfig.domain.profile_codec import Rgb
from dpconfig.entrypoints.tk import ui_text
from dpconfig.service_layer import compile_service
from services.golden import assert_golden_json


SLOT_PROBE_RANGE = range(-2, 72)


def _key(*, allow_abort: bool, dont_repeat: bool) -> dp_key:
    key = dp_key()
    key.allow_abort = allow_abort
    key.dont_repeat = dont_repeat
    return key


@pytest.mark.parametrize(
    ('allow_abort', 'dont_repeat', 'prefix'),
    [
        (False, False, []),
        (True, False, ['$_ALLOW_ABORT = 1']),
        (False, True, ['$_DONT_REPEAT = 1']),
        (True, True, ['$_ALLOW_ABORT = 1', '$_DONT_REPEAT = 1']),
    ],
)
def test_make_final_script(*, allow_abort: bool, dont_repeat: bool, prefix: list[str]) -> None:
    body = ['STRING hi', 'ENTER']
    result = compile_service.make_final_script(_key(allow_abort=allow_abort, dont_repeat=dont_repeat), body)
    assert result == [*prefix, 'STRING hi', 'ENTER']
    assert body == ['STRING hi', 'ENTER']
    assert result is not body


def test_make_final_script_uses_truthiness() -> None:
    key = SimpleNamespace(allow_abort=1, dont_repeat='')
    assert compile_service.make_final_script(key, []) == ['$_ALLOW_ABORT = 1']


def test_key_slot_table_golden() -> None:
    table = {
        str(i): [dp_constants.is_rotary_encoder_button(i), dp_constants.is_expansion_button(i)]
        for i in SLOT_PROBE_RANGE
    }
    assert_golden_json('key_slots.json', table)


def test_key_slot_constants_golden() -> None:
    names = [
        'MAX_EXPANSION_MODULE_COUNT',
        'CHANNELS_PER_EXPANSION_MODULE',
        'MAX_EXPANSION_CHANNEL',
        'BUTTON_RE1_CW',
        'BUTTON_RE1_CCW',
        'BUTTON_RE1_PUSH',
        'BUTTON_RE2_CW',
        'BUTTON_RE2_CCW',
        'BUTTON_RE2_PUSH',
        'EXP_BUTTON_START',
        'MECH_OBSW_COUNT',
        'ROTARY_ENCODER_SW_COUNT',
        'ONBOARD_SPARE_GPIO_COUNT',
        'MAX_PROFILE_COUNT',
        'MAX_KEY_COUNT',
        'MAX_PROFILE_NAME_LEN',
        'KEY_NAME_MAX_CHAR_PER_LINE',
    ]
    assert_golden_json('shared_constants.json', {n: getattr(dp_constants, n) for n in names})


def test_rotary_range() -> None:
    hits = [i for i in SLOT_PROBE_RANGE if dp_constants.is_rotary_encoder_button(i)]
    assert hits == [20, 21, 22, 23, 24, 25]


def test_expansion_range_ends_at_the_last_slot() -> None:
    """B37 (fixed): slot 68, one past the last, counted as an expansion slot."""
    hits = [i for i in SLOT_PROBE_RANGE if dp_constants.is_expansion_button(i)]
    assert hits == list(range(36, 68))
    assert dp_constants.MAX_KEY_COUNT == 68
    assert dp_constants.is_expansion_button(dp_constants.MAX_KEY_COUNT) is False


def test_ensure_dir_creates_nested_and_is_idempotent(tmp_path: Path) -> None:
    target = tmp_path / 'a' / 'b' / 'c'
    shared.ensure_dir(str(target))
    assert target.is_dir()
    (target / 'f.txt').write_bytes(b'keep')
    shared.ensure_dir(str(target))
    assert (target / 'f.txt').read_bytes() == b'keep'


def test_ensure_dir_on_existing_file_raises(tmp_path: Path) -> None:
    blocker = tmp_path / 'file'
    blocker.write_bytes(b'')
    with pytest.raises(FileExistsError):
        shared.ensure_dir(str(blocker))


@pytest.mark.parametrize(
    ('rgb', 'expected'), [((0, 0, 0), '#000000'), ((255, 128, 1), '#ff8001'), ((16, 32, 48), '#102030')]
)
def test_rgb_to_hex(rgb: tuple[int, int, int], expected: str) -> None:
    assert ui_text.rgb_to_hex(rgb) == expected


@pytest.mark.parametrize('rgb', [(1, 2), (1, 2, 3, 4), (1.0, 2, 3), ('a', 2, 3)])
def test_rgb_to_hex_malformed_raises_value_error_b70(rgb: Rgb) -> None:
    """B70: a wrong-length tuple or a non-int channel raises ValueError (was TypeError)."""
    with pytest.raises(ValueError, match=r'unpack|Unknown format code'):
        ui_text.rgb_to_hex(rgb)


def test_last_two_levels_uses_os_sep() -> None:
    full = str(Path('root', 'dir', 'profile_x', 'key1.txt'))
    assert shared.last_two_levels(full) == str(Path('profile_x', 'key1.txt'))


def test_app_data_paths_are_under_sandbox(sandbox_home: Path) -> None:
    rel = {
        name: Path(getattr(shared, name)).relative_to(shared.app_save_path).as_posix()
        for name in ['backup_path', 'hid_dump_path', 'temp_dir_path', 'ext_lib_path']
    }
    assert rel == {
        'backup_path': 'profile_backups',
        'hid_dump_path': 'hid_dump',
        'temp_dir_path': 'temp_dir',
        'ext_lib_path': 'dpds_libs',
    }
    assert str(shared.app_save_path).startswith(str(sandbox_home))


def test_app_save_path_is_the_roaming_dekunukem_folder() -> None:
    """The app-data folder that holds backups and the stdlib cache must not move between releases."""
    assert shared.app_save_path == platformdirs.user_data_dir('duckypad_config', 'dekuNukem', roaming=True)
    parts = Path(shared.app_save_path).parts
    if sys.platform == 'win32':
        assert parts[-3:] == ('Roaming', 'dekuNukem', 'duckypad_config')
    elif sys.platform == 'darwin':
        assert parts[-2:] == ('Application Support', 'duckypad_config')
    else:
        assert parts[-1] == 'duckypad_config'
