"""Text grammar of ``config.txt`` and ``profile_info.txt``, without file I/O.

The reader turns the lines of a file into frozen records; the writer turns
records back into lines. File access stays in ``profile_reader`` (load) and
``profile_store`` (save). Known bugs are preserved and tagged with their
docs/archive/tech-debt-fixed.md IDs.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from types import MappingProxyType

from dpconfig.domain.dp_constants import MAX_KEY_COUNT, MAX_PROFILE_COUNT


__all__ = [
    'DEFAULT_BG_COLOR',
    'KeyConfig',
    'NumberedLine',
    'ParsedConfig',
    'ProfileSettings',
    'Rgb',
    'format_color_line',
    'format_config',
    'format_key_lines',
    'format_profile_info',
    'format_profile_lines',
    'parse_config',
    'parse_profile_order',
    'profile_order_lines',
    'profile_order_skips',
]

Rgb = tuple[int, int, int]
NumberedLine = tuple[int, str]
"""A line of a file as (1-based line number, text without line ending)."""

DEFAULT_BG_COLOR: Rgb = (84, 22, 180)

_COLOR_LINES = (('BG_COLOR ', 'bg_color'), ('KEYDOWN_COLOR ', 'kd_color'))
_FLAG_LINES = (
    ('DIM_UNUSED_KEYS 0', 'dim_unused', False),
    ('IS_LANDSCAPE 1', 'is_landscape', True),
    ('UPPER_HS 1', 'is_upper_re_halfstep', True),
    ('LOWER_HS 1', 'is_lower_re_halfstep', True),
)
_DEFAULT_VALUE_DIRECTIVES = frozenset({'DIM_UNUSED_KEYS', 'IS_LANDSCAPE', 'UPPER_HS', 'LOWER_HS'})


@dataclass(frozen=True)
class ProfileSettings:
    """The profile-wide lines of ``config.txt``."""

    bg_color: Rgb = DEFAULT_BG_COLOR
    kd_color: Rgb | None = None
    dim_unused: bool = True
    is_landscape: bool = False
    is_upper_re_halfstep: bool = False
    is_lower_re_halfstep: bool = False


@dataclass(frozen=True)
class KeyConfig:
    """The ``config.txt`` lines of one key.

    ``number`` is the key number as written in the file (``z<number>``,
    ``key<number>.txt``), 1-based for every valid key.
    """

    number: int
    name: str | None = None
    name_line2: str | None = None
    color: Rgb | None = None
    allow_abort: bool = False
    dont_repeat: bool = False


@dataclass(frozen=True)
class ParsedConfig:
    """What the reader took from ``config.txt``.

    ``keys`` maps a 0-based key-list slot to its key, in the order the keys
    were first named. ``unparsed_lines`` are the lines not loaded (B4).
    ``error`` is the reason the read stopped early, or None. ``key_lines``
    maps a slot to the lines its key was read from, so a loader that leaves
    the key out can report them (B57).
    """

    settings: ProfileSettings = ProfileSettings()
    keys: Mapping[int, KeyConfig] = field(default_factory=lambda: MappingProxyType({}))
    unparsed_lines: tuple[NumberedLine, ...] = ()
    error: str | None = None
    key_lines: Mapping[int, tuple[NumberedLine, ...]] = field(default_factory=lambda: MappingProxyType({}))


def _squeeze_spaces(line: str) -> str:
    while '  ' in line:
        line = line.replace('  ', ' ')
    return line


def _parse_rgb(line: str) -> Rgb:
    """The three numbers after the first word of a color line (extra words are ignored)."""
    words = line.split(' ')
    return (int(words[1]), int(words[2]), int(words[3]))


def _is_lost_line(first_word: str) -> bool:
    """True for a non-blank line that no rule of the reader used (B4)."""
    return first_word.strip() != '' and first_word not in _DEFAULT_VALUE_DIRECTIVES


def _apply_profile_line(settings: ProfileSettings, line: str) -> ProfileSettings | None:
    """``settings`` with ``line`` applied, or None when it is not a profile line."""
    for prefix, attr in _COLOR_LINES:
        if line.startswith(prefix):
            return replace(settings, **{attr: _parse_rgb(line)})
    for prefix, attr, value in _FLAG_LINES:
        if line.startswith(prefix):
            return replace(settings, **{attr: value})
    return None


def _key_line_number(words: Sequence[str]) -> int | None:
    """The key number a key line names, or None when it is not a key line."""
    first = words[0]
    if first.startswith(('z', 'x')):
        return int(first[1:])
    if first.startswith(('ab', 'dr')):
        return int(words[1])
    if first.startswith('SWCOLOR_'):
        return int(first.split('_')[-1])
    return None


def _apply_key_fields(key: KeyConfig, words: Sequence[str], line: str) -> KeyConfig:
    first = words[0]
    if first.startswith('z'):
        return replace(key, name=words[1])
    if first.startswith('x'):
        return replace(key, name_line2=words[1])
    if first.startswith('ab'):
        return replace(key, allow_abort=True)
    if first.startswith('dr'):
        return replace(key, dont_repeat=True)
    return replace(key, color=_parse_rgb(line))


def _key_slot(number: int, key_count: int) -> int:
    """The 0-based key-list slot of key ``number`` (1-based, at least 1).

    A number above ``key_count`` raises IndexError like the list index did,
    which ends the read (B4).
    """
    if number > key_count:
        raise IndexError('list index out of range')
    return number - 1


def _with_key(keys: Mapping[int, KeyConfig], slot: int, number: int) -> Mapping[int, KeyConfig]:
    """``keys`` with an empty key ``number`` in ``slot`` if that slot has none."""
    if slot in keys:
        return keys
    return {**keys, slot: KeyConfig(number=number)}


@dataclass(frozen=True)
class _ReadState:
    settings: ProfileSettings = ProfileSettings()
    keys: Mapping[int, KeyConfig] = field(default_factory=dict)
    key_lines: Mapping[int, tuple[NumberedLine, ...]] = field(default_factory=dict)


class _LineError(Exception):
    """A line the reader cannot parse; ``state`` is what it loaded before failing."""

    def __init__(self, state: _ReadState, reason: Exception) -> None:
        super().__init__(str(reason))
        self.state = state


def _apply_line(state: _ReadState, numbered: NumberedLine) -> tuple[_ReadState, bool]:
    """``state`` with one numbered line applied (spaces squeezed), and whether a rule used it.

    Raises _LineError on a line it cannot parse. A key line creates its key
    before the rest of the line is read, so the key stays in the error's
    state (characterized). A key line that loads is kept in ``key_lines``.
    """
    line = _squeeze_spaces(numbered[1])
    words = line.split(' ', 1)
    try:
        settings = _apply_profile_line(state.settings, line)
        if settings is not None:
            return replace(state, settings=settings), True
        number = _key_line_number(words)
        if number is None:
            return state, not _is_lost_line(words[0])
        if number < 1:
            return state, False
        slot = _key_slot(number, MAX_KEY_COUNT)
    except (ValueError, IndexError) as e:
        raise _LineError(state, e) from e
    state = replace(state, keys=_with_key(state.keys, slot, number))
    try:
        key = _apply_key_fields(state.keys[slot], words, line)
    except (ValueError, IndexError) as e:
        raise _LineError(state, e) from e
    key_lines = {**state.key_lines, slot: (*state.key_lines.get(slot, ()), numbered)}
    return replace(state, keys={**state.keys, slot: key}, key_lines=key_lines), True


def parse_config(lines: Sequence[str]) -> ParsedConfig:
    """Read the lines of a ``config.txt`` (line endings removed).

    The first line that does not parse ends the read: it and every later line
    go to ``unparsed_lines`` with the other lines no rule used (B4).
    """
    state = _ReadState()
    unparsed: list[NumberedLine] = []
    error: str | None = None
    numbered = list(enumerate(lines, start=1))
    for line_number, line in numbered:
        try:
            state, is_loaded = _apply_line(state, (line_number, line))
        except _LineError as e:
            state, error = e.state, str(e)
            unparsed += numbered[line_number - 1 :]
            break
        if not is_loaded:
            unparsed.append((line_number, line))
    return ParsedConfig(
        settings=state.settings,
        keys=MappingProxyType(dict(state.keys)),
        unparsed_lines=tuple(unparsed),
        error=error,
        key_lines=MappingProxyType(dict(state.key_lines)),
    )


def _fmt_rgb(color: Sequence[int]) -> str:
    red, green, blue = color
    return f'{int(red)} {int(green)} {int(blue)}'


def _has_line2(key: KeyConfig) -> bool:
    return key.name_line2 is not None and len(key.name_line2) > 0


def _writes_other_line(key: KeyConfig) -> bool:
    """True when ``key`` gets an ``x``, ``ab``, ``dr`` or ``SWCOLOR_`` line, any of which creates it on load."""
    return _has_line2(key) or key.allow_abort or key.dont_repeat or key.color is not None


def _name_line(key: KeyConfig) -> str:
    """The ``z<N>`` line of ``key``.

    B68 fixed: a key with no name (no ``z<N>`` line, or a bare ``z<N>``, on
    load) is written without one when another of its lines creates it on the
    next load, else as ``z<N> `` (empty name). The firmware reads both as an
    empty name and dims the key, as it did before the load; the key used to be
    written as ``z<N> None``. The ``SWCOLOR_`` line counts: the store writes it
    (``format_color_line``) whenever ``color`` is not None.
    """
    if key.name is not None:
        return f'z{key.number} {key.name}\n'
    if _writes_other_line(key):
        return ''
    return f'z{key.number} \n'


def format_key_lines(key: KeyConfig) -> str:
    """The name and option lines of ``key`` (its color line comes later, see format_color_line).

    Label line 2 is written for a 2020 too: its firmware skips the line, and a profile made for a Pro keeps it (B50).
    """
    out = _name_line(key)
    if _has_line2(key):
        out += f'x{key.number} {key.name_line2}\n'
    if key.allow_abort:
        out += f'ab {key.number}\n'
    if key.dont_repeat:
        out += f'dr {key.number}\n'
    return out


def format_profile_lines(settings: ProfileSettings) -> str:
    """The profile-wide lines; options at their default value are left out."""
    out = f'BG_COLOR {_fmt_rgb(settings.bg_color)}\n'
    if settings.kd_color is not None:
        out += f'KEYDOWN_COLOR {_fmt_rgb(settings.kd_color)}\n'
    if settings.dim_unused is False:
        out += 'DIM_UNUSED_KEYS 0\n'
    if settings.is_landscape:
        out += 'IS_LANDSCAPE 1\n'
    if settings.is_upper_re_halfstep:
        out += 'UPPER_HS 1\n'
    if settings.is_lower_re_halfstep:
        out += 'LOWER_HS 1\n'
    return out


def format_color_line(number: int, color: Sequence[int]) -> str:
    """The ``SWCOLOR_<number>`` line of a key."""
    return f'SWCOLOR_{number} {_fmt_rgb(color)}\n'


def format_config(settings: ProfileSettings, keys: Sequence[KeyConfig]) -> str:
    """A whole ``config.txt``: each key's name and option lines, the profile lines, then each key's colour line."""
    out = ''.join(format_key_lines(key) for key in keys)
    out += format_profile_lines(settings)
    return out + ''.join(format_color_line(key.number, key.color) for key in keys if key.color is not None)


def _parse_profile_order_line(line: str) -> tuple[int, str] | None:
    """(number, name) of one ``profile_info.txt`` line, or None when the loader ignores it."""
    # Notepad may save a list written by hand with a byte order mark.
    line_split = line.removeprefix('\ufeff').strip(' \r\n').split(' ', 1)
    if len(line_split) < 2:
        return None
    try:
        pf_number = int(line_split[0])
    except ValueError:
        return None
    if pf_number > MAX_PROFILE_COUNT:
        return None
    return pf_number, line_split[1]


def profile_order_lines(text: str) -> list[str]:
    """The lines of ``profile_info.txt``; ``UnicodeError`` when it was saved as UTF-16 (dpc-ego)."""
    # In UTF-16 of either byte order, with or without a mark, the space after a number follows a NUL.
    if '\0 ' in text:
        raise UnicodeError('The file is saved as UTF-16, not UTF-8.')
    return text.split('\n')


def parse_profile_order(lines: Sequence[str]) -> list[tuple[int, str]]:
    """(number, name) per profile, sorted by number; a repeated name keeps its last number."""
    numbers: dict[str, int] = {}
    for line in lines:
        parsed = _parse_profile_order_line(line)
        if parsed is not None:
            pf_number, pf_name = parsed
            numbers[pf_name] = pf_number
    return sorted(((number, name) for name, number in numbers.items()), key=lambda item: item[0])


def profile_order_skips(lines: Sequence[str]) -> list[NumberedLine]:
    """Non-blank ``profile_info.txt`` lines the loader ignores (B4)."""
    return [
        (number, line)
        for number, line in enumerate(lines, start=1)
        if line.strip() != '' and _parse_profile_order_line(line) is None
    ]


def format_profile_info(names: Sequence[str]) -> str:
    """``profile_info.txt`` for profiles ``names`` in order, numbered from 1."""
    return ''.join(f'{index + 1} {name}\n' for index, name in enumerate(names))
