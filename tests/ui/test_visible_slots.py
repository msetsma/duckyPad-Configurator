"""Step 7.11, pure part: ``ui_layout.visible_slots`` per model (B13).

The table pins which ``key_button_list`` slots each model shows. A 2020 shows
the 15 grid slots its save mapping keeps; a Pro and an unknown device show
every placed slot, as today (owner decision 1(d) of the step-7 plan). The grid
does not read the table yet; that waits for the KeyGrid frame (step 7.9e).
"""

import pytest

from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD, DuckyPadDevice
from dpconfig.domain.dp_constants import MAX_KEY_COUNT
from dpconfig.domain.key_layout import get_appropriate_key_index
from dpconfig.entrypoints.tk import ui_layout
from dpconfig.service_layer.connect_state import rotary_panel_visible


UNKNOWN_MODEL = DuckyPadDevice().unknown

DP20_SLOTS = frozenset({0, 1, 2, 4, 5, 6, 8, 9, 10, 12, 13, 14, 16, 17, 18})
GRID_COLUMN_4 = frozenset({3, 7, 11, 15, 19})
ROTARY_SLOTS = frozenset(range(20, 26))
SPARE_SLOTS = frozenset(range(26, 36))
EXPANSION_SLOTS = frozenset(range(36, 68))
ALL_PLACED_SLOTS = frozenset(range(20)) | ROTARY_SLOTS | EXPANSION_SLOTS

MODELS = (DP_MODEL_OG_DUCKYPAD, DP_MODEL_DUCKYPAD_PRO, UNKNOWN_MODEL)


@pytest.mark.parametrize(
    ('model', 'expected'),
    [(DP_MODEL_OG_DUCKYPAD, DP20_SLOTS), (DP_MODEL_DUCKYPAD_PRO, ALL_PLACED_SLOTS), (UNKNOWN_MODEL, ALL_PLACED_SLOTS)],
    ids=['dp20', 'pro', 'unknown'],
)
def test_visible_slots_table(model: int, expected: frozenset[int]) -> None:
    assert ui_layout.visible_slots(model) == expected


@pytest.mark.parametrize(('model', 'count'), [(DP_MODEL_OG_DUCKYPAD, 15), (DP_MODEL_DUCKYPAD_PRO, 58)])
def test_visible_slot_counts(model: int, count: int) -> None:
    assert len(ui_layout.visible_slots(model)) == count


@pytest.mark.parametrize('model', MODELS)
def test_visible_slots_are_valid_slot_indexes(model: int) -> None:
    assert ui_layout.visible_slots(model) <= frozenset(range(MAX_KEY_COUNT))


@pytest.mark.parametrize('model', MODELS)
def test_spare_pads_are_never_visible(model: int) -> None:
    assert not ui_layout.visible_slots(model) & SPARE_SLOTS


def test_dp20_hides_column_4_rotary_and_expansion() -> None:
    hidden = frozenset(range(MAX_KEY_COUNT)) - ui_layout.visible_slots(DP_MODEL_OG_DUCKYPAD)
    assert hidden == GRID_COLUMN_4 | ROTARY_SLOTS | SPARE_SLOTS | EXPANSION_SLOTS


def test_dp20_shows_exactly_the_slots_save_keeps() -> None:
    kept = frozenset(
        slot for slot in range(MAX_KEY_COUNT) if get_appropriate_key_index(slot + 1, DP_MODEL_OG_DUCKYPAD) is not None
    )
    assert ui_layout.visible_slots(DP_MODEL_OG_DUCKYPAD) == kept


@pytest.mark.parametrize('model', MODELS)
def test_rotary_slots_follow_the_encoder_panel(model: int) -> None:
    shown = ui_layout.visible_slots(model) & ROTARY_SLOTS
    assert shown == (ROTARY_SLOTS if rotary_panel_visible(model) else frozenset())


def test_visible_slots_are_immutable() -> None:
    assert isinstance(ui_layout.visible_slots(DP_MODEL_DUCKYPAD_PRO), frozenset)
    assert isinstance(ui_layout.visible_slots(DP_MODEL_OG_DUCKYPAD), frozenset)
