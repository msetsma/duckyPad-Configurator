"""Step 7.3: the Tk-free helpers lifted out of ``duckypad_config.py`` keep today's output.

Each ``_legacy_*`` function copies the GUI code at ``3ed70df`` line for line,
with type hints added and the bare excepts narrowed to the only errors they
could catch on these inputs (``IndexError`` for a missing second key-name
line, ``KeyError`` for a missing or unknown ``dp_model``). The tests compare
each new helper with its copy over a table of inputs, and pin the literals
and quirks directly.
"""

import itertools
from collections.abc import Mapping, Sequence
from contextlib import suppress

import pytest

from dpconfig.adapters.profile_store import clean_input
from dpconfig.domain import fw_window
from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD
from dpconfig.domain.dp_constants import KEY_NAME_MAX_CHAR_PER_LINE
from dpconfig.domain.duck_objs import dp_key
from dpconfig.domain.version_order import versiontuple
from dpconfig.entrypoints.tk import app_config, ui_text, ui_theme
from dpconfig.service_layer import update_label


def _legacy_clean_key_name_2lines(user_text: str) -> tuple[str, str]:
    split_line = user_text.replace('\r', '').split('\n')[:2]
    line1_clean = ''
    line2_clean = ''
    with suppress(IndexError):
        line1_clean = clean_input(split_line[0], KEY_NAME_MAX_CHAR_PER_LINE, is_filename=False)
    with suppress(IndexError):
        line2_clean = clean_input(split_line[1], KEY_NAME_MAX_CHAR_PER_LINE, is_filename=False)
    return line1_clean, line2_clean


def _legacy_key_button_text(line1: str | None, line2: str | None) -> str:
    if line1 is None:
        return ''
    if line2 is None or len(line2) == 0:
        return clean_input(line1, KEY_NAME_MAX_CHAR_PER_LINE, is_filename=False)
    return (
        clean_input(line1, KEY_NAME_MAX_CHAR_PER_LINE, is_filename=False)
        + '\n'
        + clean_input(line2, KEY_NAME_MAX_CHAR_PER_LINE, is_filename=False)
    )


def _legacy_adapt_color(rgb_tuple: Sequence[int]) -> str:
    if (rgb_tuple[0] * 0.299 + rgb_tuple[1] * 0.587 + rgb_tuple[2] * 0.114) > 145:
        return 'black'
    return 'white'


def _legacy_dp_info_str(dp_info_dict: Mapping[str, object]) -> str:
    dp_model_lookup: dict[object, str] = {DP_MODEL_OG_DUCKYPAD: 'duckyPad(2020)', DP_MODEL_DUCKYPAD_PRO: 'duckyPad Pro'}
    dp_model_str = 'Unknown'
    with suppress(KeyError):
        dp_model_str = dp_model_lookup[dp_info_dict['dp_model']]
    return f' {dp_model_str:<18}{dp_info_dict["serial"]:<12}{dp_info_dict["fw_version"]}'


def _legacy_fw_status(dp_info_dict: Mapping[str, object]) -> int:
    """``is_dp_fw_valid`` without its dialogs (both models had the same window)."""
    current_fw_str = str(dp_info_dict['fw_version'])
    if dp_info_dict['dp_model'] == DP_MODEL_DUCKYPAD_PRO or dp_info_dict['dp_model'] == DP_MODEL_OG_DUCKYPAD:
        min_fw, max_fw = '3.0.0', '3.10.0'
    else:
        return 3
    if versiontuple(current_fw_str) < versiontuple(min_fw):
        return 1
    if versiontuple(current_fw_str) > versiontuple(max_fw):
        return 2
    return 0


def _legacy_monospace_font(platform: str) -> tuple[str, int]:
    if platform == 'win32':
        family = 'Consolas'
    elif platform == 'darwin':
        family = 'Menlo'
    elif platform.startswith('linux'):
        family = 'Monospace'
    else:
        family = 'Courier'
    return (family, 10)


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


def test_scale_px_truncates_toward_zero() -> None:
    assert app_config.scale_px(25, 1.15) == 28
    assert app_config.scale_px(7, 1.5) == 10
    assert app_config.scale_px(-7, 1.5) == -10


@pytest.mark.parametrize(
    ('size', 'scale', 'expected'),
    [(13, 1, 13), (13, 0.75, 9), (13, 1.25, 16), (13, 1.5, 19), (13, 2, 26), (-12, 1.5, -18), (9, 0.1, 1), (-9, 0, -1)],
)
def test_font_sizes_follow_the_scale_and_are_never_0(size: int, scale: float, expected: int) -> None:
    """B52: negative sizes are pixels; Tk reads 0 as "default size", so the smallest is 1."""
    assert app_config.scale_font_size(size, scale) == expected


@pytest.mark.parametrize(('scale', 'size'), [(0.75, 7), (1, 10), (1.5, 15), (2, 20)])
def test_the_monospace_font_follows_the_scale(scale: float, size: int) -> None:
    """B52 (fixed): both script editors stayed at size 10."""
    theme = ui_theme.Theme.detect(is_dark=False, platform='win32', scale=scale)
    assert theme.monospace_font == ('Consolas', size)


@pytest.mark.parametrize('platform', ['win32', 'darwin', 'linux', 'linux2', 'freebsd14', 'cygwin'])
@pytest.mark.parametrize('is_dark', [False, True])
def test_theme_matches_the_legacy_literals(platform: str, is_dark: bool) -> None:
    theme = ui_theme.Theme.detect(is_dark=is_dark, platform=platform)
    assert theme.link == ('skyblue1' if is_dark else 'blue')
    assert theme.ok == ('palegreen' if is_dark else 'green')
    assert theme.text == ('white' if is_dark else 'black')
    assert theme.default_button_color == ('grey' if 'linux' in platform else 'SystemButtonFace')
    assert theme.monospace_font == _legacy_monospace_font(platform)


@pytest.mark.parametrize(
    ('platform', 'is_dark', 'expected'),
    [
        ('win32', False, ('black', 'SystemButtonFace')),
        ('darwin', False, ('black', 'SystemButtonFace')),
        ('linux', False, ('black', 'grey')),
        ('win32', True, ('white', 'SystemButtonFace')),
        ('darwin', True, ('systemTextColor', 'systemWindowBackgroundColor')),
        ('linux', True, ('black', 'grey')),
    ],
)
def test_update_label_colours_are_readable_in_a_dark_window(
    platform: str, is_dark: bool, expected: tuple[str, str]
) -> None:
    """B41: light windows keep the old black; a dark one gets a pair that contrasts."""
    theme = ui_theme.Theme.detect(is_dark=is_dark, platform=platform)
    assert (theme.label_colors.fg, theme.label_colors.bg) == expected


@pytest.mark.parametrize(
    ('rgb', 'expected'),
    [
        ((0xF0F0, 0xF0F0, 0xF0F0), False),
        ((0xD9D9, 0xD9D9, 0xD9D9), False),
        ((0x3232, 0x3232, 0x3232), True),
        ((0, 0, 0), True),
    ],
)
def test_is_dark_color(rgb: tuple[int, int, int], expected: bool) -> None:
    assert ui_theme.is_dark_color(rgb) is expected


def test_monospace_families() -> None:
    assert ui_theme.monospace_font('win32') == ('Consolas', 10)
    assert ui_theme.monospace_font('darwin') == ('Menlo', 10)
    assert ui_theme.monospace_font('linux') == ('Monospace', 10)
    assert ui_theme.monospace_font('sunos5') == ('Courier', 10)


def test_window_is_exactly_3_0_0_to_3_10_0() -> None:
    expected = fw_window.FwWindow('3.0.0', '3.10.0')
    assert fw_window.window_for(DP_MODEL_DUCKYPAD_PRO) == expected
    assert fw_window.window_for(DP_MODEL_OG_DUCKYPAD) == expected
    assert fw_window.window_for(99) is None


def test_status_values_are_the_old_ints() -> None:
    assert [int(s) for s in fw_window.FwStatus] == [0, 1, 2, 3]
    assert [s.name for s in fw_window.FwStatus] == ['OK', 'TOO_LOW', 'TOO_HIGH', 'UNKNOWN']


VERSIONS = ['2.9.9', '3.0.0', '3.10.0', '3.10.1', 'v3.2.0', '10.0.0']


@pytest.mark.parametrize('version', VERSIONS)
@pytest.mark.parametrize('model', [DP_MODEL_DUCKYPAD_PRO, 99])
def test_check_matches_legacy(model: int, version: str) -> None:
    info = {'dp_model': model, 'fw_version': version}
    assert fw_window.check(model, version) == _legacy_fw_status(info)


def test_check_compares_numerically() -> None:
    assert fw_window.check(DP_MODEL_DUCKYPAD_PRO, '3.9.0') is fw_window.FwStatus.OK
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


KEY_NAMES = [
    '',
    '\n',
    'a',
    'a\n',
    'a\nb\n',
    'a\nb\nc\n',
    'abcdefghij\nklmnopqrst\n',
    '  two  spaces  \n\n',
    '\r\nsecond\r\n',
    'tab\there\nü é\n',
    '\n\nthird only',
    '   \n   \n',
]


@pytest.mark.parametrize('text', KEY_NAMES)
def test_clean_key_name_2lines_matches_legacy(text: str) -> None:
    assert ui_text.clean_key_name_2lines(text) == _legacy_clean_key_name_2lines(text)


def test_clean_key_name_2lines_edge_cases() -> None:
    """One line (no second line to clean) and the empty string: the old bare excepts hid nothing else."""
    assert ui_text.clean_key_name_2lines('') == ('', '')
    assert ui_text.clean_key_name_2lines('one line') == ('one lin', '')
    assert ui_text.clean_key_name_2lines('abcdefghij\nklmnopqrst\n') == ('abcdefg', 'klmnopq')


def test_key_names_keep_filename_unsafe_characters() -> None:
    """Key names are not file names: ``: / ? < > | * \\ "`` stay on the button and in config.txt."""
    assert ui_text.clean_key_name_2lines('a:b\nc/d') == ('a:b', 'c/d')
    assert ui_text.clean_key_name_2lines('<|>*\n\\"?') == ('<|>*', '\\"?')
    assert ui_text.key_button_text('a?', '') == 'a?'
    assert ui_text.key_button_text('C:', 'w/o') == 'C:\nw/o'


LINES = [None, '', 'a', ' x ', 'abcdefghij', 'ü', 'a  b']


@pytest.mark.parametrize(('line1', 'line2'), list(itertools.product(LINES, LINES)))
def test_key_button_text_matches_legacy(line1: str | None, line2: str | None) -> None:
    assert ui_text.key_button_text(line1, line2) == _legacy_key_button_text(line1, line2)


def test_b68_key_name_text_is_blank_for_a_key_without_a_name() -> None:
    """B68: a key with no ``z<N>`` line has name None; its title and encoder label show ``''``."""
    assert ui_text.key_name_text(None) == ''


@pytest.mark.parametrize('name', ['', 'a', ' x ', 'abcdefghijklmnop', 'C:', 'ü'])
def test_key_name_text_keeps_a_name_unchanged(name: str) -> None:
    """A named key keeps its raw name (not cleaned, not cut), as the encoder label had it."""
    assert ui_text.key_name_text(name) == name


COLOURS = [(r, g, b) for r in (0, 100, 144, 145, 146, 200, 255) for g in (0, 145, 255) for b in (0, 145, 255)]


@pytest.mark.parametrize('rgb', COLOURS)
def test_adapt_color_matches_legacy(rgb: tuple[int, int, int]) -> None:
    assert ui_text.adapt_color(rgb) == _legacy_adapt_color(rgb)


def test_adapt_color_threshold() -> None:
    assert ui_text.DARK_TEXT_LUMA_THRESHOLD == 145
    assert ui_text.adapt_color((255, 255, 255)) == 'black'
    assert ui_text.adapt_color((0, 0, 0)) == 'white'
    assert ui_text.adapt_color([146, 146, 146]) == 'black'
    assert ui_text.adapt_color((144, 144, 144)) == 'white'


INFOS = [
    {'dp_model': DP_MODEL_DUCKYPAD_PRO, 'serial': 'ABCD1234', 'fw_version': '3.2.0'},
    {'dp_model': DP_MODEL_OG_DUCKYPAD, 'serial': '0', 'fw_version': '3.0.0'},
    {'dp_model': 5, 'serial': 'S', 'fw_version': '1.0.0'},
    {'dp_model': None, 'serial': 'S', 'fw_version': '1.0.0'},
    {'serial': 'no model key', 'fw_version': '9.9.9'},
    {'dp_model': DP_MODEL_DUCKYPAD_PRO, 'serial': 'A-VERY-LONG-SERIAL', 'fw_version': ''},
]


@pytest.mark.parametrize('info', INFOS)
def test_dp_info_str_matches_legacy(info: dict[str, object]) -> None:
    assert ui_text.dp_info_str(info) == _legacy_dp_info_str(info)


def test_dp_info_str_columns() -> None:
    row = ui_text.dp_info_str(INFOS[0])
    assert row == ' duckyPad Pro      ABCD1234    3.2.0'


@pytest.mark.parametrize('missing', ['serial', 'fw_version'])
def test_dp_info_str_still_needs_serial_and_version(missing: str) -> None:
    info = {k: v for k, v in INFOS[0].items() if k != missing}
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


COLORS = update_label.LabelColors(fg='FG', bg='DEFAULT')


@pytest.mark.parametrize(
    ('status', 'text', 'bg', 'clickable'),
    [
        (0, 'This app (4.0.3): Up to date', 'DEFAULT', False),
        (1, 'This app (4.0.3): Update available! Click me!', 'orange', True),
        (2, 'This app (4.0.3): Unknown', 'DEFAULT', False),
        (7, 'This app (4.0.3): Unknown', 'DEFAULT', False),
    ],
)
def test_app_update_label(status: int, text: str, bg: str, clickable: bool) -> None:
    assert update_label.app_update_label(status, '4.0.3', COLORS) == update_label.UpdateLabel(
        text, 'black' if clickable else 'FG', bg, clickable
    )


def test_app_checking_label() -> None:
    assert update_label.app_checking_label('4.0.3', COLORS) == update_label.UpdateLabel(
        'This app (4.0.3): Checking...', 'FG', 'DEFAULT', clickable=False
    )


@pytest.mark.parametrize(
    ('status', 'text', 'bg', 'clickable'),
    [
        (0, 'Firmware (3.2.0): Up to date', 'DEFAULT', False),
        (1, 'Firmware (3.2.0): Update available! Click me!', 'orange', True),
        (2, 'Firmware: Unknown', 'DEFAULT', False),
    ],
)
def test_fw_update_label(status: int, text: str, bg: str, clickable: bool) -> None:
    assert update_label.fw_update_label(status, '3.2.0', COLORS) == update_label.UpdateLabel(
        text, 'black' if clickable else 'FG', bg, clickable
    )
