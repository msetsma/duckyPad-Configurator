"""Tell from a screenshot whether the new app shows its main screen, ready, with no error (F2 phase 4 smoke test).

The check reads the theme colours of ``app/src/styles.css`` (light and dark; ``tests/release`` pins them to that
file) and looks for layout B as a freshly started app draws it with no duckyPad loaded:

- the stage: a band of ``--bg`` at least ``MIN_STAGE`` pixels in each direction;
- the top bar and the bottom bar: bands of ``--surface`` right above and right below the stage;
- the "No duckyPad loaded" card: ``--surface`` in the middle of the stage;
- no error: no ``--err`` or ``--err-bg`` pixel in the window (the red status dot of a stopped or refused core,
  an error card);
- the core is ready: of the bottom bar's buttons only Save is disabled (``--disabled-bg``). Until the core
  answers ``hello``, Open folder and Connect are disabled too.

A blank or unstyled page, a page that failed to load, a question dialog or the busy overlay (both tint the
stage), and an error all fail it. Sizes are in screenshot pixels at 100 % scale and grow with ``scale``.
"""

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from itertools import repeat

from screen_png import Screenshot


__all__ = ['DARK', 'LIGHT', 'THEMES', 'Frame', 'Theme', 'Verdict', 'check']

Colour = tuple[int, int, int]

TOLERANCE = 3  # per channel: the theme colours are exact on Windows and Linux; colour management may shift them
MIN_STAGE = 250  # px in each direction (the window is at least 900 x 600 CSS px)
MIN_BAR_ROWS = 20  # the top bar is 52 CSS px, the bottom bar about 52
BAR_SURFACE_SHARE = 0.4  # a bar row is at least this much --surface across the stage's width
BAR_GAP = 4  # rows of divider between a bar and the stage
MIN_CARD_ROWS = 40
MIN_CARD_ROW_PIXELS = 120
CARD_OFF_CENTRE = 0.2  # the card's centre may be this share of the stage away from the stage's centre
MAX_ERROR_PIXELS = 12
MIN_BUTTON_RUN = 16  # px of --disabled-bg in one row that count as a disabled button
READY_DISABLED_BUTTONS = 1  # Save, until a tree is loaded

# Classes in the class map: one byte per pixel.
OTHER, BG, SURFACE, DISABLED, ERROR = 0, 1, 2, 3, 4


@dataclass(frozen=True)
class Theme:
    """The colours of one theme that the check reads, from ``app/src/styles.css``."""

    name: str
    bg: Colour
    surface: Colour
    disabled_bg: Colour
    err: Colour
    err_bg: Colour

    def classes(self) -> Mapping[Colour, int]:
        """Each theme colour and the class of its pixels."""
        return {self.bg: BG, self.surface: SURFACE, self.disabled_bg: DISABLED, self.err: ERROR, self.err_bg: ERROR}


LIGHT = Theme(
    'light', (0xF4, 0xF4, 0xF2), (0xFF, 0xFF, 0xFF), (0xF0, 0xEF, 0xEC), (0xB4, 0x23, 0x23), (0xFD, 0xEC, 0xEC)
)
DARK = Theme('dark', (0x12, 0x12, 0x14), (0x1C, 0x1C, 0x20), (0x23, 0x23, 0x27), (0xFF, 0x7A, 0x7A), (0x3A, 0x1C, 0x1C))
THEMES = (LIGHT, DARK)


@dataclass(frozen=True)
class Frame:
    """Where layout B is in the screenshot: rows ``[start, stop)`` and the stage's columns."""

    top_bar: range
    stage: range
    bottom_bar: range
    left: int
    right: int


@dataclass(frozen=True)
class Verdict:
    """The check's result: no problems means the main screen is up and ready."""

    theme: str | None
    frame: Frame | None
    problems: tuple[str, ...]

    @property
    def passed(self) -> bool:
        """Whether the screenshot shows the ready main screen."""
        return not self.problems


@dataclass(frozen=True)
class _Classes:
    """One class byte per pixel of a screenshot, for one theme."""

    width: int
    height: int
    map: bytes

    def row(self, y: int, left: int = 0, right: int | None = None) -> bytes:
        start = y * self.width
        return self.map[start + left : start + (self.width if right is None else right)]


def _near(colour: Colour) -> Iterator[Colour]:
    span = range(-TOLERANCE, TOLERANCE + 1)
    r, g, b = colour
    for dr in span:
        for dg in span:
            for db in span:
                yield (r + dr, g + dg, b + db)


def _distance(a: Colour, b: Colour) -> int:
    return max(abs(x - y) for x, y in zip(a, b, strict=True))


def _lookup(theme: Theme) -> dict[Colour, int]:
    """Every colour within ``TOLERANCE`` of a theme colour, mapped to the class of the nearest one."""
    nearest: dict[Colour, tuple[int, int]] = {}
    for colour, kind in theme.classes().items():
        for near in _near(colour):
            distance = _distance(near, colour)
            if near not in nearest or distance < nearest[near][0]:
                nearest[near] = (distance, kind)
    return {colour: kind for colour, (_, kind) in nearest.items()}


def _classify(shot: Screenshot, theme: Theme) -> _Classes:
    lookup = _lookup(theme)
    pixels = zip(shot.rgb[0::3], shot.rgb[1::3], shot.rgb[2::3], strict=True)
    return _Classes(shot.width, shot.height, bytes(map(lookup.get, pixels, repeat(OTHER))))


def _longest_run(flags: list[bool]) -> range:
    best = range(0)
    start = None
    for i, flag in enumerate([*flags, False]):
        if flag and start is None:
            start = i
        elif not flag and start is not None:
            if i - start > len(best):
                best = range(start, i)
            start = None
    return best


def _bar(classes: _Classes, rows: range, left: int, right: int) -> range:
    """The run of bar rows (mostly ``--surface``) that starts within ``BAR_GAP`` of the first row of ``rows``."""
    need = BAR_SURFACE_SHARE * (right - left)
    flags = [classes.row(y, left, right).count(SURFACE) >= need for y in rows]
    first = next((i for i, flag in enumerate(flags[: BAR_GAP + 1]) if flag), None)
    if first is None:
        return range(0)
    end = next((i for i in range(first, len(flags)) if not flags[i]), len(flags))
    ys = (rows[first], rows[end - 1])
    return range(min(ys), max(ys) + 1)


def _frame(classes: _Classes, scale: float) -> Frame | str:
    min_stage = round(MIN_STAGE * scale)
    stage = _longest_run([classes.row(y).count(BG) >= min_stage for y in range(classes.height)])
    if len(stage) < min_stage:
        return f'no stage: the longest band of the theme background is {len(stage)} rows, expected {min_stage}'
    top_row = classes.row(stage.start)
    left, right = top_row.find(BG.to_bytes()), top_row.rfind(BG.to_bytes()) + 1
    if right - left < min_stage:
        return f'no stage: the theme background is {right - left} px wide, expected {min_stage}'
    top_bar = _bar(classes, range(stage.start - 1, -1, -1), left, right)
    bottom_bar = _bar(classes, range(stage.stop, classes.height), left, right)
    return Frame(top_bar, stage, bottom_bar, left, right)


def _bar_problems(frame: Frame, scale: float) -> list[str]:
    need = round(MIN_BAR_ROWS * scale)
    bars = (('top bar', frame.top_bar), ('bottom bar', frame.bottom_bar))
    return [
        f'no {name}: {len(rows)} rows of the bar colour, expected {need}' for name, rows in bars if len(rows) < need
    ]


def _card_problem(classes: _Classes, frame: Frame, scale: float) -> str | None:
    min_pixels = round(MIN_CARD_ROW_PIXELS * scale)
    rows = [y for y in frame.stage if classes.row(y, frame.left, frame.right).count(SURFACE) >= min_pixels]
    if len(rows) < MIN_CARD_ROWS * scale:
        return f'no "No duckyPad loaded" card: {len(rows)} rows of the card colour in the stage'
    middle = classes.row(rows[len(rows) // 2], frame.left, frame.right)
    card_x = (middle.find(SURFACE.to_bytes()) + middle.rfind(SURFACE.to_bytes())) / 2
    card_y = (rows[0] + rows[-1]) / 2
    off_x = abs(card_x - (frame.right - frame.left) / 2) / (frame.right - frame.left)
    off_y = abs(card_y - (frame.stage.start + frame.stage.stop) / 2) / len(frame.stage)
    if max(off_x, off_y) > CARD_OFF_CENTRE:
        return 'the card colour in the stage is not the centred "No duckyPad loaded" card'
    return None


def _window_rows(frame: Frame) -> range:
    start = frame.top_bar.start if frame.top_bar else frame.stage.start
    stop = frame.bottom_bar.stop if frame.bottom_bar else frame.stage.stop
    return range(start, stop)


def _error_problem(classes: _Classes, frame: Frame) -> str | None:
    count = sum(classes.row(y, frame.left, frame.right).count(ERROR) for y in _window_rows(frame))
    if count > MAX_ERROR_PIXELS:
        return f'{count} px of the error colours: the window shows an error (red status dot or error card)'
    return None


def _runs(row: bytes, kind: int, min_length: int) -> int:
    runs = 0
    length = 0
    for value in [*row, OTHER]:
        if value == kind:
            length += 1
            continue
        runs += length >= min_length
        length = 0
    return runs


def _ready_problem(classes: _Classes, frame: Frame, scale: float) -> str | None:
    if not frame.bottom_bar:
        return None
    rows = [classes.row(y, frame.left, frame.right) for y in frame.bottom_bar]
    busiest = max(rows, key=lambda row: row.count(DISABLED))
    disabled = _runs(busiest, DISABLED, round(MIN_BUTTON_RUN * scale))
    if disabled != READY_DISABLED_BUTTONS:
        return (
            f'{disabled} disabled buttons in the bottom bar, expected {READY_DISABLED_BUTTONS} (Save): '
            'Open folder and Connect stay disabled until the core is ready'
        )
    return None


def _check_theme(shot: Screenshot, theme: Theme, scale: float) -> Verdict:
    classes = _classify(shot, theme)
    frame = _frame(classes, scale)
    if isinstance(frame, str):
        return Verdict(theme.name, None, (frame,))
    problems = [
        *_bar_problems(frame, scale),
        _card_problem(classes, frame, scale),
        _error_problem(classes, frame),
        _ready_problem(classes, frame, scale),
    ]
    return Verdict(theme.name, frame, tuple(p for p in problems if p))


def check(shot: Screenshot, *, scale: float = 1.0) -> Verdict:
    """Check ``shot`` against each theme; the first theme that passes wins, else the one with a stage."""
    verdicts = [_check_theme(shot, theme, scale) for theme in THEMES]
    passed = [v for v in verdicts if v.passed]
    if passed:
        return passed[0]
    framed = [v for v in verdicts if v.frame]
    if framed:
        return framed[0]
    return Verdict(None, None, tuple(f'{v.theme}: {p}' for v in verdicts for p in v.problems))
