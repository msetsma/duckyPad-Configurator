"""Where the GUI places the key slots, their captions and the resource buttons.

Every function takes the UI scale and returns frozen records in pixels, built
from the same expressions the GUI used inline. Every position, size and gap is
scaled (B42), and at scale 1 the results match the old code.

Which slots there are, and which of them show, is ``dpconfig.domain.key_slots``.
"""

from dataclasses import dataclass

from dpconfig.domain.dp_constants import CHANNELS_PER_EXPANSION_MODULE
from dpconfig.domain.key_slots import SLOT_ORDER
from dpconfig.service_layer.app_config import scale_px


__all__ = [
    'Caption',
    'Placement',
    'ResourceButton',
    'RotaryRow',
    'expansion_captions',
    'expansion_placements',
    'landscape_placements',
    'portrait_placements',
    'resource_buttons',
    'rotary_rows',
]


@dataclass(frozen=True)
class Placement:
    """Arguments for one ``.place`` call; ``None`` leaves that option out."""

    x: int
    y: int
    width: int | None = None
    height: int | None = None


@dataclass(frozen=True)
class Caption:
    """A text label and where it goes."""

    text: str
    place: Placement


@dataclass(frozen=True)
class RotaryRow:
    """One rotary-encoder slot: the slot label and the caption to its left."""

    slot: Placement
    caption: Caption


@dataclass(frozen=True)
class ResourceButton:
    """One button in the Resources frame; ``key`` names its link."""

    key: str
    text: str
    place: Placement


GRID_COLUMNS = 4
GRID_ROWS = 5

PORTRAIT_HEADROOM = 20
PORTRAIT_KEY_WIDTH = 60
PORTRAIT_KEY_HEIGHT = 50
PORTRAIT_KEY_GAP = 12
PORTRAIT_ROW_GAP = 6

LANDSCAPE_KEY_SIZE = 53
LANDSCAPE_GAP = 5
LANDSCAPE_Y_START = 45

ROTARY_SLOT_X = 60
ROTARY_SLOT_Y_START = 5
ROTARY_CAPTION_X = 5
ROTARY_CAPTION_Y_START = 7
ROTARY_ROW_STEP = 30
ROTARY_SLOT_WIDTH = 80
ROTARY_SLOT_HEIGHT = 25
ROTARY_CAPTIONS = ('RE1 -->', 'RE1 <--', 'RE1   ↓', 'RE2 -->', 'RE2 <--', 'RE2   ↓')

EXPANSION_CAPTION_X = 5
EXPANSION_SLOT_X = 45
EXPANSION_Y_START = 30
EXPANSION_Y_STEP = 27
EXPANSION_SLOT_Y_OFFSET = -2
EXPANSION_SLOT_WIDTH = 85
EXPANSION_SLOT_HEIGHT = 25

RESOURCE_BUTTONS = (
    ('user_manual', 'User\nManual', 10, 100),
    ('autoswitcher', 'Profile\nAutoswitcher', 150, 100),
    ('discord', 'Discord\nChatroom', 300, 100),
    ('troubleshooting', 'Trouble-\nshooting', 445, 110),
    ('tindie', 'Accessories &\nUpgrades', 600, 100),
)


def portrait_placements(scale: float) -> tuple[Placement, ...]:
    """The 20 grid keys in slot order, 4 per row."""
    width = scale_px(PORTRAIT_KEY_WIDTH, scale)
    height = scale_px(PORTRAIT_KEY_HEIGHT, scale)
    placements = []
    for slot in SLOT_ORDER.grid:
        row, column = divmod(slot, GRID_COLUMNS)
        x = PORTRAIT_KEY_GAP * (column + 1) + PORTRAIT_KEY_WIDTH * column
        y = PORTRAIT_HEADROOM + PORTRAIT_ROW_GAP * (row + 1) + PORTRAIT_KEY_HEIGHT * row
        placements.append(Placement(scale_px(x, scale), scale_px(y, scale), width, height))
    return tuple(placements)


def landscape_placements(scale: float) -> tuple[tuple[int, Placement], ...]:
    """``(slot, placement)`` for the 20 grid keys, in the GUI's call order.

    The grid turns a quarter to the left: portrait column ``c`` becomes
    landscape row ``3 - c``, and portrait row ``r`` becomes landscape column ``r``.
    """
    size = LANDSCAPE_KEY_SIZE
    scaled_size = scale_px(size, scale)
    placements = []
    for row in range(GRID_COLUMNS):
        for column in range(GRID_ROWS):
            slot = GRID_COLUMNS * column + (GRID_COLUMNS - 1 - row)
            x = scale_px(LANDSCAPE_GAP * (column + 1) + size * column, scale)
            y = scale_px(LANDSCAPE_Y_START + LANDSCAPE_GAP * row + size * row, scale)
            placements.append((slot, Placement(x, y, scaled_size, scaled_size)))
    return tuple(placements)


def rotary_rows(scale: float) -> tuple[RotaryRow, ...]:
    """The 6 rotary-encoder slots, top to bottom, with their captions."""
    width = scale_px(ROTARY_SLOT_WIDTH, scale)
    height = scale_px(ROTARY_SLOT_HEIGHT, scale)
    rows = []
    for index, text in enumerate(ROTARY_CAPTIONS):
        slot = Placement(
            scale_px(ROTARY_SLOT_X, scale),
            scale_px(ROTARY_SLOT_Y_START + ROTARY_ROW_STEP * index, scale),
            width,
            height,
        )
        caption = Placement(
            scale_px(ROTARY_CAPTION_X, scale), scale_px(ROTARY_CAPTION_Y_START + ROTARY_ROW_STEP * index, scale)
        )
        rows.append(RotaryRow(slot, Caption(text, caption)))
    return tuple(rows)


def expansion_captions(scale: float) -> tuple[Caption, ...]:
    """``CH1`` to ``CH8`` down the left of the expansion frame."""
    return tuple(
        Caption(
            f'CH{channel + 1}',
            Placement(
                scale_px(EXPANSION_CAPTION_X, scale), scale_px(EXPANSION_Y_START + EXPANSION_Y_STEP * channel, scale)
            ),
        )
        for channel in range(CHANNELS_PER_EXPANSION_MODULE)
    )


def expansion_placements(scale: float) -> tuple[Placement, ...]:
    """Where the 8 channels of the shown expansion module go, channel 1 first."""
    return tuple(
        Placement(
            scale_px(EXPANSION_SLOT_X, scale),
            scale_px(EXPANSION_Y_START + EXPANSION_Y_STEP * channel + EXPANSION_SLOT_Y_OFFSET, scale),
            scale_px(EXPANSION_SLOT_WIDTH, scale),
            scale_px(EXPANSION_SLOT_HEIGHT, scale),
        )
        for channel in range(CHANNELS_PER_EXPANSION_MODULE)
    )


def resource_buttons(scale: float) -> tuple[ResourceButton, ...]:
    """The Resources frame buttons, left to right."""
    return tuple(
        ResourceButton(key, text, Placement(scale_px(x, scale), scale_px(0, scale), scale_px(width, scale)))
        for key, text, x, width in RESOURCE_BUTTONS
    )
