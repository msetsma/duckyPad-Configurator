"""profile_codec: the config.txt / profile_info.txt grammar as pure functions."""

import pytest

from profile_codec import (
    DEFAULT_BG_COLOR,
    KeyConfig,
    ProfileSettings,
    format_color_line,
    format_key_lines,
    format_profile_info,
    format_profile_lines,
    parse_config,
    parse_profile_order,
    profile_order_skips,
)
from shared import MAX_KEY_COUNT


def test_empty_config_gives_defaults() -> None:
    parsed = parse_config([])
    assert parsed.settings == ProfileSettings()
    assert parsed.settings.bg_color == DEFAULT_BG_COLOR
    assert dict(parsed.keys) == {}
    assert parsed.unparsed_lines == ()


def test_profile_lines() -> None:
    parsed = parse_config(['BG_COLOR 1 2 3', 'KEYDOWN_COLOR  4  5  6', 'DIM_UNUSED_KEYS 0', 'IS_LANDSCAPE 1'])
    assert parsed.settings == ProfileSettings(
        bg_color=(1, 2, 3), kd_color=(4, 5, 6), dim_unused=False, is_landscape=True
    )


def test_key_lines_build_one_key_per_slot() -> None:
    parsed = parse_config(['z3 Name', 'x3 Line two', 'ab 3', 'dr 3', 'SWCOLOR_3 7 8 9'])
    assert dict(parsed.keys) == {
        2: KeyConfig(number=3, name='Name', name_line2='Line two', color=(7, 8, 9), allow_abort=True, dont_repeat=True)
    }


def test_key_lines_are_kept_per_slot_as_written() -> None:
    """B57: the loader reports these lines as lost when it leaves a key out."""
    parsed = parse_config(['BG_COLOR 1 2 3', 'z3  Name', 'z1 A', 'SWCOLOR_3 7 8 9', 'FOO 1'])
    assert dict(parsed.key_lines) == {2: ((2, 'z3  Name'), (4, 'SWCOLOR_3 7 8 9')), 0: ((3, 'z1 A'),)}


@pytest.mark.parametrize('line', ['z0 Zero', 'x0 Two', 'ab 0', 'dr -1', 'SWCOLOR_0 1 2 3', 'z-67 Neg', 'z-500 Far'])
def test_key_number_below_one_skips_only_that_line(line: str) -> None:
    """B55 fixed: the line names no key (the firmware ignores it too); later lines still load."""
    parsed = parse_config([line, f'ab {MAX_KEY_COUNT}', 'z1 After'])
    assert dict(parsed.keys) == {
        MAX_KEY_COUNT - 1: KeyConfig(number=MAX_KEY_COUNT, allow_abort=True),
        0: KeyConfig(number=1, name='After'),
    }
    assert parsed.unparsed_lines == ((1, line),)
    assert parsed.error is None


def test_bad_line_ends_the_read_but_keeps_a_created_key() -> None:
    parsed = parse_config(['z1 A', 'z2', 'z3 C', 'BG_COLOR 1 2 3'])
    assert dict(parsed.keys) == {0: KeyConfig(number=1, name='A'), 1: KeyConfig(number=2)}
    assert parsed.unparsed_lines == ((2, 'z2'), (3, 'z3 C'), (4, 'BG_COLOR 1 2 3'))
    assert parsed.settings.bg_color == DEFAULT_BG_COLOR
    assert parsed.error == 'list index out of range'


def test_error_is_none_when_every_line_parses() -> None:
    assert parse_config(['z1 A', 'FOO 1']).error is None


def test_error_keeps_the_exception_text() -> None:
    assert parse_config(['BG_COLOR 1 2 abc']).error == "invalid literal for int() with base 10: 'abc'"


@pytest.mark.parametrize('line', ['z999 Far', f'z{MAX_KEY_COUNT + 1} Far', 'zebra 1', 'ab', 'BG_COLOR 1 2'])
def test_unparsable_line_creates_no_key(line: str) -> None:
    parsed = parse_config([line, 'z1 After'])
    assert dict(parsed.keys) == {}
    assert parsed.unparsed_lines == ((1, line), (2, 'z1 After'))


def test_unknown_lines_are_reported_and_defaults_are_not() -> None:
    parsed = parse_config(['FOO 1', '', 'DIM_UNUSED_KEYS 1', 'z1 A'])
    assert parsed.unparsed_lines == ((1, 'FOO 1'),)
    assert set(parsed.keys) == {0}


def test_writer_round_trips_through_the_reader() -> None:
    key = KeyConfig(number=5, name='Name', name_line2='Two', color=(1, 2, 3), allow_abort=True, dont_repeat=True)
    settings = ProfileSettings(bg_color=(9, 8, 7), kd_color=(1, 1, 1), dim_unused=False, is_lower_re_halfstep=True)
    text = format_key_lines(key) + format_profile_lines(settings) + format_color_line(key.number, (1, 2, 3))
    parsed = parse_config(text.splitlines())
    assert parsed.settings == settings
    assert dict(parsed.keys) == {4: key}
    assert parsed.unparsed_lines == ()


def test_writer_leaves_out_defaults() -> None:
    assert format_profile_lines(ProfileSettings()) == 'BG_COLOR 84 22 180\n'
    assert format_key_lines(KeyConfig(number=1, name='A', name_line2='')) == 'z1 A\n'


def test_profile_info_round_trip_and_skips() -> None:
    assert format_profile_info(['A', 'B C']) == '1 A\n2 B C\n'
    lines = ['2 B', 'junk', '1 A', '', '65 Big', '3 A']
    assert parse_profile_order(lines) == [(2, 'B'), (3, 'A')]
    assert profile_order_skips(lines) == [(2, 'junk'), (5, '65 Big')]


def test_b68_open_nameless_key_is_written_as_z_none() -> None:
    """B68 open (Save part): a key with no ``z<N>`` line loads with name None and is written as ``z3 None``.

    The next load names the key ``'None'``, and the firmware lights it with that label.
    The fix changes the save, export and roundtrip goldens, so it waits for an owner decision.
    """
    parsed = parse_config(['x3 foo', 'dr 3'])
    key = parsed.keys[2]
    assert (key.name, key.name_line2, key.dont_repeat) == (None, 'foo', True)
    text = format_key_lines(key)
    assert text == 'z3 None\nx3 foo\ndr 3\n'
    assert parse_config(text.splitlines()).keys[2].name == 'None'
