"""The pure helpers of the UI texts, the app config, the firmware window and the update labels."""

from collections.abc import Mapping

import pytest

from dpconfig.domain import fw_window
from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD
from dpconfig.domain.duck_objs import dp_key
from dpconfig.service_layer import app_config, ui_text, update_label


def test_env_defaults() -> None:
    config = app_config.AppConfig.from_env({})
    assert config == app_config.AppConfig(ui_scale=1.0, msc_mountpoint=None, msc_timeout_s=20)
    assert type(config.ui_scale) is float


def test_env_values() -> None:
    env = {'DUCKYPAD_UI_SCALE': '1.5', 'DUCKYPAD_MS_MOUNTPOINT': 'E:\\', 'DUCKYPAD_MS_TIMEOUT': '45'}
    assert app_config.AppConfig.from_env(env) == app_config.AppConfig(1.5, 'E:\\', 45)


def test_empty_mountpoint_stays_empty() -> None:
    """An empty value is kept as '' (falsy), so the GUI still searches for the drive."""
    assert app_config.AppConfig.from_env({'DUCKYPAD_MS_MOUNTPOINT': ''}).msc_mountpoint == ''


@pytest.mark.parametrize(
    ('env', 'message'),
    [
        ({'DUCKYPAD_UI_SCALE': 'big'}, "could not convert string to float: 'big'"),
        ({'DUCKYPAD_MS_TIMEOUT': '2.5'}, "invalid literal for int() with base 10: '2.5'"),
    ],
)
def test_bad_values_raise_the_old_value_error(env: Mapping[str, str], message: str) -> None:
    with pytest.raises(ValueError, match=r'.') as raised:
        app_config.AppConfig.from_env(env)
    assert str(raised.value) == message


def test_window_is_exactly_3_0_0_to_3_10_0() -> None:
    expected = fw_window.FwWindow('3.0.0', '3.10.0')
    assert fw_window.window_for(DP_MODEL_DUCKYPAD_PRO) == expected
    assert fw_window.window_for(DP_MODEL_OG_DUCKYPAD) == expected
    assert fw_window.window_for(99) is None


def test_status_values_are_the_old_ints() -> None:
    assert [int(s) for s in fw_window.FwStatus] == [0, 1, 2, 3]
    assert [s.name for s in fw_window.FwStatus] == ['OK', 'TOO_LOW', 'TOO_HIGH', 'UNKNOWN']


def test_check_compares_numerically() -> None:
    assert fw_window.check(DP_MODEL_DUCKYPAD_PRO, '3.9.0') is fw_window.FwStatus.OK
    assert fw_window.check(DP_MODEL_DUCKYPAD_PRO, '3.0.0') is fw_window.FwStatus.OK
    assert fw_window.check(DP_MODEL_DUCKYPAD_PRO, '3.10.0') is fw_window.FwStatus.OK
    assert fw_window.check(DP_MODEL_DUCKYPAD_PRO, '3.10.1') is fw_window.FwStatus.TOO_HIGH
    assert fw_window.check(DP_MODEL_OG_DUCKYPAD, '2.9.9') is fw_window.FwStatus.TOO_LOW


def test_unknown_model_never_parses_the_version() -> None:
    assert fw_window.check(99, 'garbage') is fw_window.FwStatus.UNKNOWN


def test_known_model_with_bad_version_raises() -> None:
    with pytest.raises(ValueError, match='invalid literal'):
        fw_window.check(DP_MODEL_DUCKYPAD_PRO, 'garbage')


def test_names_and_update_pages() -> None:
    assert fw_window.model_name(DP_MODEL_OG_DUCKYPAD) == 'duckyPad(2020)'
    assert fw_window.model_name(DP_MODEL_DUCKYPAD_PRO) == 'duckyPad Pro'
    assert fw_window.model_name(7) == 'Unknown'
    assert fw_window.fw_update_url(DP_MODEL_OG_DUCKYPAD) == (
        'https://dekunukem.github.io/duckyPad/firmware_updates_and_version_history.html'
    )
    assert (
        fw_window.fw_update_url(DP_MODEL_DUCKYPAD_PRO) == 'https://dekunukem.github.io/duckyPad-Pro/doc/fw_update.html'
    )
    assert fw_window.fw_update_url(7) is None


def test_clean_key_name_2lines_edge_cases() -> None:
    assert ui_text.clean_key_name_2lines('') == ('', '')
    assert ui_text.clean_key_name_2lines('one line') == ('one lin', '')
    assert ui_text.clean_key_name_2lines('abcdefghij\nklmnopqrst\n') == ('abcdefg', 'klmnopq')
    assert ui_text.clean_key_name_2lines('\r\nsecond\r\n') == ('', 'second')
    assert ui_text.clean_key_name_2lines('a\nb\nc') == ('a', 'b')


def test_key_names_keep_filename_unsafe_characters() -> None:
    """Key names are not file names: ``: / ? < > | * \\ "`` stay on the button and in config.txt."""
    assert ui_text.clean_key_name_2lines('a:b\nc/d') == ('a:b', 'c/d')
    assert ui_text.clean_key_name_2lines('<|>*\n\\"?') == ('<|>*', '\\"?')
    assert ui_text.key_button_text('a?', '') == 'a?'
    assert ui_text.key_button_text('C:', 'w/o') == 'C:\nw/o'


def test_key_button_text_without_a_name_or_a_second_line() -> None:
    assert ui_text.key_button_text(None, None) == ''
    assert ui_text.key_button_text(' x ', None) == 'x'


def test_key_button_text_cleans_both_lines() -> None:
    assert ui_text.key_button_text(' x ', 'abcdefghij') == 'x\nabcdefg'


def test_b68_key_name_text_is_blank_for_a_key_without_a_name() -> None:
    """B68: a key with no ``z<N>`` line has name None; its title and encoder label show ``''``."""
    assert ui_text.key_name_text(None) == ''


@pytest.mark.parametrize('name', ['', 'a', ' x ', 'abcdefghijklmnop', 'C:', 'ü'])
def test_key_name_text_keeps_a_name_unchanged(name: str) -> None:
    """A named key keeps its raw name (not cleaned, not cut), as the encoder label had it."""
    assert ui_text.key_name_text(name) == name


def test_adapt_color_threshold() -> None:
    assert ui_text.DARK_TEXT_LUMA_THRESHOLD == 145
    assert ui_text.adapt_color((255, 255, 255)) == 'black'
    assert ui_text.adapt_color((0, 0, 0)) == 'white'
    assert ui_text.adapt_color([146, 146, 146]) == 'black'
    assert ui_text.adapt_color((144, 144, 144)) == 'white'
    assert ui_text.adapt_color((200, 100, 250)) == 'black'
    assert ui_text.adapt_color((255, 0, 0)) == 'white'
    assert ui_text.adapt_color((0, 255, 0)) == 'black'
    assert ui_text.adapt_color((145, 145, 145)) == 'white'


INFO = {'dp_model': DP_MODEL_DUCKYPAD_PRO, 'serial': 'ABCD1234', 'fw_version': '3.2.0'}


def test_dp_info_str_columns() -> None:
    assert ui_text.dp_info_str(INFO) == ' duckyPad Pro      ABCD1234    3.2.0'


@pytest.mark.parametrize('model', [{'dp_model': 5}, {'dp_model': None}, {}], ids=['unknown', 'none', 'missing'])
def test_dp_info_str_names_no_model_it_does_not_know(model: dict[str, object]) -> None:
    row = ui_text.dp_info_str({**model, 'serial': 'S', 'fw_version': '1.0.0'})
    assert row == ' Unknown           S           1.0.0'


@pytest.mark.parametrize('missing', ['serial', 'fw_version'])
def test_dp_info_str_still_needs_serial_and_version(missing: str) -> None:
    info = {k: v for k, v in INFO.items() if k != missing}
    with pytest.raises(KeyError):
        ui_text.dp_info_str(info)


def _key(script: str, on_release: str) -> dp_key:
    key = dp_key()
    key.script = script
    key.script_on_release = on_release
    return key


@pytest.mark.parametrize(
    ('script', 'expected'),
    [
        ('', ''),
        ('STRING a\n', 'STRING a'),
        (' \tSTRING a\r\n\r\n', 'STRING a'),
        ('a\n\nb\n', 'a\n\nb'),
        ('\nx', '\nx'),
        ('X\n', 'X'),
    ],
)
def test_script_text_for(script: str, expected: str) -> None:
    assert ui_text.script_text_for(_key(script, 'other'), on_release=False) == expected
    assert ui_text.script_text_for(_key('other', script), on_release=True) == expected


@pytest.mark.parametrize(
    ('status', 'text', 'clickable'),
    [
        (0, 'This app (4.0.3): Up to date', False),
        (1, 'This app (4.0.3): Update available! Click me!', True),
        (2, 'This app (4.0.3): Unknown', False),
        (7, 'This app (4.0.3): Unknown', False),
    ],
)
def test_app_update_label(status: int, text: str, clickable: bool) -> None:
    assert update_label.app_update_label(status, '4.0.3') == update_label.UpdateLabel(text, clickable)


def test_app_checking_label() -> None:
    assert update_label.app_checking_label('4.0.3') == update_label.UpdateLabel(
        'This app (4.0.3): Checking...', clickable=False
    )


@pytest.mark.parametrize(
    ('status', 'text', 'clickable'),
    [
        (0, 'Firmware (3.2.0): Up to date', False),
        (1, 'Firmware (3.2.0): Update available! Click me!', True),
        (2, 'Firmware: Unknown', False),
    ],
)
def test_fw_update_label(status: int, text: str, clickable: bool) -> None:
    assert update_label.fw_update_label(status, '3.2.0') == update_label.UpdateLabel(text, clickable)
