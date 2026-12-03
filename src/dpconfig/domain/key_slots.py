"""The key slots of the in-memory model, in order, and which of them a model shows.

``SLOT_ORDER`` is the order of ``keylist`` and of the GUI's ``key_button_list``: the
20 grid keys, the 6 rotary-encoder slots, the 10 spare pads, then 4 expansion
modules of 8 channels each.

``visible_slots(model)`` is the set of slots the key grid shows for a model
(B13, fixed in step 7.11): ``key_grid_flow`` takes the onboard slots it leaves
out of the grid and only lets a drag drop on the slots it keeps.
``page_slots(page)`` is the 8 expansion slots of one module, the only ones shown.
"""

from dataclasses import dataclass

from dpconfig.domain.device_model import DP_MODEL_OG_DUCKYPAD
from dpconfig.domain.dp_constants import (
    CHANNELS_PER_EXPANSION_MODULE,
    EXP_BUTTON_START,
    MAX_EXPANSION_CHANNEL,
    MAX_KEY_COUNT,
    MECH_OBSW_COUNT,
    ONBOARD_SPARE_GPIO_COUNT,
    ROTARY_ENCODER_SW_COUNT,
)
from dpconfig.domain.key_layout import DP24_TO_DP20_LOOKUP_1IDX


__all__ = ['SLOT_ORDER', 'SlotOrder', 'page_slots', 'visible_slots']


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


def page_slots(page: int) -> range:
    """The 8 slots of expansion module ``page`` (from 0)."""
    start = EXP_BUTTON_START + page * CHANNELS_PER_EXPANSION_MODULE
    return range(start, start + CHANNELS_PER_EXPANSION_MODULE)


_DP20_SLOTS = frozenset(key_number - 1 for key_number in DP24_TO_DP20_LOOKUP_1IDX)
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
