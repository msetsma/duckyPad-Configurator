"""Where the GUI places the key slots, their captions and the resource buttons.

Every function takes the UI scale and returns frozen records in pixels, built
from the same expressions the GUI used inline, so the results match it at
every scale. Some sizes are not scaled (the portrait gaps, the landscape key
size, the expansion channel size); that is bug B42, kept on purpose.

``SLOT_ORDER`` is the order of ``key_button_list``: the 20 grid keys, the 6
rotary-encoder slots, the 10 spare pads, then 4 expansion modules of 8
channels each.

``visible_slots(model)`` is the set of slots the key grid shows for a model
(B13, step 7.11). Nothing reads it yet: since step 7.9e the key grid lives in
``key_grid_flow`` and ``ui_key_grid``, which start hiding slots in step 7.11.
"""

from dataclasses import dataclass

from app_config import scale_px
from hid_common import DP_MODEL_OG_DUCKYPAD
from key_layout import DP24_TO_DP20_LOOKUP_1IDX
from shared import (
    CHANNELS_PER_EXPANSION_MODULE,
    EXP_BUTTON_START,
    MAX_EXPANSION_CHANNEL,
    MAX_KEY_COUNT,
    MECH_OBSW_COUNT,
    ONBOARD_SPARE_GPIO_COUNT,
    ROTARY_ENCODER_SW_COUNT,
)


__all__ = [
    'SLOT_ORDER',
    'Caption',
    'Placement',
    'ResourceButton',
    'RotaryRow',
    'SlotOrder',
    'expansion_captions',
    'expansion_placements',
    'landscape_placements',
    'portrait_placements',
    'resource_buttons',
    'rotary_rows',
    'visible_slots',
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


@dataclass(frozen=True)
class SlotOrder:
    """The index ranges of ``key_button_list``, in the order the GUI appends them."""

    grid: range
    rotary: range
    spare: range
    expansion: range

    @property
    def total(self) -> int:
        """Number of slots."""
        return self.expansion.stop


def _slot_order() -> SlotOrder:
    rotary_start = MECH_OBSW_COUNT
    spare_start = rotary_start + ROTARY_ENCODER_SW_COUNT
    expansion_start = spare_start + ONBOARD_SPARE_GPIO_COUNT
    order = SlotOrder(
        grid=range(MECH_OBSW_COUNT),
        rotary=range(rotary_start, spare_start),
        spare=range(spare_start, expansion_start),
        expansion=range(expansion_start, expansion_start + MAX_EXPANSION_CHANNEL),
    )
    if order.total != MAX_KEY_COUNT:
        raise RuntimeError(f'slot order covers {order.total} slots, expected {MAX_KEY_COUNT}')
    if order.expansion.start != EXP_BUTTON_START:
        raise RuntimeError(f'expansion slots start at {order.expansion.start}, expected {EXP_BUTTON_START}')
    return order


SLOT_ORDER = _slot_order()

GRID_COLUMNS = 4
GRID_ROWS = 5

# Portrait grid: the headroom and key size scale, the gaps do not (B42).
PORTRAIT_HEADROOM = 20
PORTRAIT_KEY_WIDTH = 60
PORTRAIT_KEY_HEIGHT = 50
PORTRAIT_KEY_GAP = 12
PORTRAIT_ROW_GAP = 6

# Landscape grid: positions scale, the key size does not (B42).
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

# Expansion channels: positions scale, the channel size does not (B42).
EXPANSION_CAPTION_X = 5
EXPANSION_SLOT_X = 45
EXPANSION_Y_START = 30
EXPANSION_Y_STEP = 27
EXPANSION_SLOT_Y_OFFSET = -2
EXPANSION_SLOT_WIDTH = 85
EXPANSION_SLOT_HEIGHT = 25

# (key, text, x, width) at scale 1; every button sits at y = 0.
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
    headroom = scale_px(PORTRAIT_HEADROOM, scale)
    placements = []
    for slot in SLOT_ORDER.grid:
        row, column = divmod(slot, GRID_COLUMNS)
        x = PORTRAIT_KEY_GAP * (column + 1) + width * column
        y = headroom + PORTRAIT_ROW_GAP * (row + 1) + height * row
        placements.append(Placement(x, y, width, height))
    return tuple(placements)


def landscape_placements(scale: float) -> tuple[tuple[int, Placement], ...]:
    """``(slot, placement)`` for the 20 grid keys, in the GUI's call order.

    The grid turns a quarter to the left: portrait column ``c`` becomes
    landscape row ``3 - c``, and portrait row ``r`` becomes landscape column ``r``.
    """
    size = LANDSCAPE_KEY_SIZE
    placements = []
    for row in range(GRID_COLUMNS):
        for column in range(GRID_ROWS):
            slot = GRID_COLUMNS * column + (GRID_COLUMNS - 1 - row)
            x = scale_px(LANDSCAPE_GAP * (column + 1) + size * column, scale)
            y = scale_px(LANDSCAPE_Y_START + LANDSCAPE_GAP * row + size * row, scale)
            placements.append((slot, Placement(x, y, size, size)))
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
            EXPANSION_SLOT_WIDTH,
            EXPANSION_SLOT_HEIGHT,
        )
        for channel in range(CHANNELS_PER_EXPANSION_MODULE)
    )


def resource_buttons(scale: float) -> tuple[ResourceButton, ...]:
    """The Resources frame buttons, left to right."""
    return tuple(
        ResourceButton(key, text, Placement(scale_px(x, scale), scale_px(0, scale), scale_px(width, scale)))
        for key, text, x, width in RESOURCE_BUTTONS
    )


# The 15 grid slots a duckyPad 2020 has: the Pro slots its save mapping keeps
# (Pro column 4, slots 3, 7, 11, 15, 19, has no 2020 key).
_DP20_SLOTS = frozenset(key_number - 1 for key_number in DP24_TO_DP20_LOOKUP_1IDX)
# Every slot the GUI places: the spare pads are created but never placed.
_ALL_PLACED_SLOTS = frozenset((*SLOT_ORDER.grid, *SLOT_ORDER.rotary, *SLOT_ORDER.expansion))


def visible_slots(model: int) -> frozenset[int]:
    """The ``key_button_list`` slots the key grid shows for ``model`` (B13).

    A duckyPad 2020 shows only the 15 grid slots its save mapping keeps, so no
    key is shown that Save would drop. Every other model, including a Pro and
    an unknown device, shows every placed slot as before: the 20 grid keys, the
    6 rotary-encoder slots and the 32 expansion channels. The 10 spare pads are
    never shown. The 2020 rule matches ``connect_state.rotary_panel_visible``:
    only a 2020 hides anything.
    """
    if model == DP_MODEL_OG_DUCKYPAD:
        return _DP20_SLOTS
    return _ALL_PLACED_SLOTS
