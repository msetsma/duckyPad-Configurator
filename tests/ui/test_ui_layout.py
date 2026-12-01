"""Step 7.4: the ``ui_layout`` tables keep the GUI's legacy placements.

Each ``_legacy_*`` function copies the layout code of ``duckypad_config.py`` at
``d59f48e`` line for line, with ``scaled_size(x)`` written as
``int(x * scale)`` and the upper-case local names lowered. The tests compare
every ``ui_layout`` table with its copy at several scales (1.33 makes the
truncation matter), and pin the anchors, the slot order, the unscaled sizes of
bug B42 and the resource-button wiring.
"""

import ast
from collections.abc import Callable
from dataclasses import astuple
from pathlib import Path

import pytest

import ui_layout
from shared import EXP_BUTTON_START, MAX_KEY_COUNT, MECH_OBSW_COUNT, is_expansion_button, is_rotary_encoder_button


SCALES = (0.75, 1, 1.25, 1.33, 1.5, 2)
GUI_SOURCE = Path(__file__).resolve().parents[2] / 'src' / 'duckypad_config.py'

PlaceArgs = tuple[int, int, int | None, int | None]
CaptionArgs = tuple[str, PlaceArgs]


def _scaler(scale: float) -> Callable[[float], int]:
    def scaled_size(size: float) -> int:
        return int(size * scale)

    return scaled_size


# ---------------------------------------------------------------- legacy copies


def _legacy_portrait(scale: float) -> list[PlaceArgs]:
    scaled_size = _scaler(scale)
    key_button_headroom = scaled_size(20)
    key_button_width = scaled_size(60)
    key_button_height = scaled_size(50)
    key_button_gap = 12
    col_gap = 6
    gap, width, height, top = key_button_gap, key_button_width, key_button_height, key_button_headroom

    key_button_xy_list = [
        # ROW 0
        (gap, top + col_gap),
        (gap * 2 + width, top + col_gap),
        (gap * 3 + width * 2, top + col_gap),
        (gap * 4 + width * 3, top + col_gap),
        # ROW 1
        (gap, top + col_gap * 2 + height),
        (gap * 2 + width, top + col_gap * 2 + height),
        (gap * 3 + width * 2, top + col_gap * 2 + height),
        (gap * 4 + width * 3, top + col_gap * 2 + height),
        # ROW 2
        (gap, top + col_gap * 3 + height * 2),
        (gap * 2 + width, top + col_gap * 3 + height * 2),
        (gap * 3 + width * 2, top + col_gap * 3 + height * 2),
        (gap * 4 + width * 3, top + col_gap * 3 + height * 2),
        # ROW 3
        (gap, top + col_gap * 4 + height * 3),
        (gap * 2 + width, top + col_gap * 4 + height * 3),
        (gap * 3 + width * 2, top + col_gap * 4 + height * 3),
        (gap * 4 + width * 3, top + col_gap * 4 + height * 3),
        # ROW 4
        (gap, top + col_gap * 5 + height * 4),
        (gap * 2 + width, top + col_gap * 5 + height * 4),
        (gap * 3 + width * 2, top + col_gap * 5 + height * 4),
        (gap * 4 + width * 3, top + col_gap * 5 + height * 4),
    ]
    return [(x, y, key_button_width, key_button_height) for x, y in key_button_xy_list]


def _legacy_landscape(scale: float) -> list[tuple[int, PlaceArgs]]:
    """``(slot, place args)`` of the 20 ``key_button_list[slot].place`` calls, in call order."""
    s = _scaler(scale)
    wh = 53  # ROTATED_BUTTON_WIDTH_HEIGHT
    gap = 5  # ROTATED_BUTTON_GAP
    y0 = 45  # ROTATED_BUTTON_Y_START
    calls = [
        (3, s(gap), s(y0)),
        (7, s(gap * 2 + wh), s(y0)),
        (11, s(gap * 3 + wh * 2), s(y0)),
        (15, s(gap * 4 + wh * 3), s(y0)),
        (19, s(gap * 5 + wh * 4), s(y0)),
        (2, s(gap), s(y0 + gap + wh)),
        (6, s(gap * 2 + wh), s(y0 + gap + wh)),
        (10, s(gap * 3 + wh * 2), s(y0 + gap + wh)),
        (14, s(gap * 4 + wh * 3), s(y0 + gap + wh)),
        (18, s(gap * 5 + wh * 4), s(y0 + gap + wh)),
        (1, s(gap), s(y0 + gap * 2 + wh * 2)),
        (5, s(gap * 2 + wh), s(y0 + gap * 2 + wh * 2)),
        (9, s(gap * 3 + wh * 2), s(y0 + gap * 2 + wh * 2)),
        (13, s(gap * 4 + wh * 3), s(y0 + gap * 2 + wh * 2)),
        (17, s(gap * 5 + wh * 4), s(y0 + gap * 2 + wh * 2)),
        (0, s(gap), s(y0 + gap * 3 + wh * 3)),
        (4, s(gap * 2 + wh), s(y0 + gap * 3 + wh * 3)),
        (8, s(gap * 3 + wh * 2), s(y0 + gap * 3 + wh * 3)),
        (12, s(gap * 4 + wh * 3), s(y0 + gap * 3 + wh * 3)),
        (16, s(gap * 5 + wh * 4), s(y0 + gap * 3 + wh * 3)),
    ]
    return [(slot, (x, y, wh, wh)) for slot, x, y in calls]


def _legacy_rotary(scale: float) -> list[tuple[PlaceArgs, CaptionArgs]]:
    """``(slot place, (caption text, caption place))`` of the 6 RE blocks, top to bottom."""
    s = _scaler(scale)
    re_button_width = s(80)
    re_button_height = s(25)
    blocks = [
        ((s(60), s(5)), ('RE1 -->', s(5), s(7))),
        ((s(60), s(35)), ('RE1 <--', s(5), s(37))),
        ((s(60), s(65)), ('RE1   ↓', s(5), s(67))),
        ((s(60), s(95)), ('RE2 -->', s(5), s(97))),
        ((s(60), s(125)), ('RE2 <--', s(5), s(127))),
        ((s(60), s(155)), ('RE2   ↓', s(5), s(157))),
    ]
    return [
        ((sx, sy, re_button_width, re_button_height), (text, (cx, cy, None, None)))
        for (sx, sy), (text, cx, cy) in blocks
    ]


def _legacy_expansion_captions(scale: float) -> list[CaptionArgs]:
    s = _scaler(scale)
    ch_label_x = 5
    chy_start = 30
    chy_step = 27
    labels = [
        ('CH1', s(ch_label_x), s(chy_start + chy_step * 0)),
        ('CH2', s(ch_label_x), s(chy_start + chy_step * 1)),
        ('CH3', s(ch_label_x), s(chy_start + chy_step * 2)),
        ('CH4', s(ch_label_x), s(chy_start + chy_step * 3)),
        ('CH5', s(ch_label_x), s(chy_start + chy_step * 4)),
        ('CH6', s(ch_label_x), s(chy_start + chy_step * 5)),
        ('CH7', s(ch_label_x), s(chy_start + chy_step * 6)),
        ('CH8', s(ch_label_x), s(chy_start + chy_step * 7)),
    ]
    return [(text, (x, y, None, None)) for text, x, y in labels]


def _legacy_expansion_places(scale: float) -> list[PlaceArgs]:
    s = _scaler(scale)
    chy_start = 30
    chy_step = 27
    ch_button_x = 45
    ch_button_width = 85
    return [
        (s(ch_button_x), s(chy_start + chy_step * 0 - 2), ch_button_width, 25),
        (s(ch_button_x), s(chy_start + chy_step * 1 - 2), ch_button_width, 25),
        (s(ch_button_x), s(chy_start + chy_step * 2 - 2), ch_button_width, 25),
        (s(ch_button_x), s(chy_start + chy_step * 3 - 2), ch_button_width, 25),
        (s(ch_button_x), s(chy_start + chy_step * 4 - 2), ch_button_width, 25),
        (s(ch_button_x), s(chy_start + chy_step * 5 - 2), ch_button_width, 25),
        (s(ch_button_x), s(chy_start + chy_step * 6 - 2), ch_button_width, 25),
        (s(ch_button_x), s(chy_start + chy_step * 7 - 2), ch_button_width, 25),
    ]


def _legacy_resource_buttons(scale: float) -> list[tuple[str, str, PlaceArgs]]:
    """``(text, command name, place args)`` of the 5 Resources buttons, left to right."""
    s = _scaler(scale)
    buttons = [
        ('User\nManual', 'open_duckypad_user_manual_url', s(10), s(0), s(100)),
        ('Profile\nAutoswitcher', 'open_profile_autoswitcher_url', s(150), s(0), s(100)),
        ('Discord\nChatroom', 'open_discord_link', s(300), s(0), s(100)),
        ('Trouble-\nshooting', 'open_duckypad_troubleshooting_url', s(445), s(0), s(110)),
        ('Accessories &\nUpgrades', 'open_tindie_store', s(600), s(0), s(100)),
    ]
    return [(text, command, (x, y, width, None)) for text, command, x, y, width in buttons]


# ---------------------------------------------------------------- helpers


def _args(spot: ui_layout.Placement) -> PlaceArgs:
    x, y, width, height = astuple(spot)
    return (x, y, width, height)


def _caption_args(caption: ui_layout.Caption) -> CaptionArgs:
    return (caption.text, _args(caption.place))


def _resource_links() -> dict[str, str]:
    """``RESOURCE_LINKS`` of the GUI as ``{key: command name}``, read with ``ast``."""
    tree = ast.parse(GUI_SOURCE.read_text(encoding='utf-8'))
    for node in tree.body:
        if not isinstance(node, ast.Assign) or not isinstance(node.value, ast.Dict):
            continue
        if [target.id for target in node.targets if isinstance(target, ast.Name)] != ['RESOURCE_LINKS']:
            continue
        return {
            key.value: value.id
            for key, value in zip(node.value.keys, node.value.values, strict=True)
            if isinstance(key, ast.Constant) and isinstance(key.value, str) and isinstance(value, ast.Name)
        }
    pytest.fail('RESOURCE_LINKS not found in duckypad_config.py')


# ---------------------------------------------------------------- legacy parity


@pytest.mark.parametrize('scale', SCALES)
def test_portrait_matches_legacy(scale: float) -> None:
    assert [_args(spot) for spot in ui_layout.portrait_placements(scale)] == _legacy_portrait(scale)


@pytest.mark.parametrize('scale', SCALES)
def test_landscape_matches_legacy_call_order(scale: float) -> None:
    got = [(slot, _args(spot)) for slot, spot in ui_layout.landscape_placements(scale)]
    assert got == _legacy_landscape(scale)


@pytest.mark.parametrize('scale', SCALES)
def test_rotary_rows_match_legacy(scale: float) -> None:
    got = [(_args(row.slot), _caption_args(row.caption)) for row in ui_layout.rotary_rows(scale)]
    assert got == _legacy_rotary(scale)


@pytest.mark.parametrize('scale', SCALES)
def test_expansion_captions_match_legacy(scale: float) -> None:
    got = [_caption_args(caption) for caption in ui_layout.expansion_captions(scale)]
    assert got == _legacy_expansion_captions(scale)


@pytest.mark.parametrize('scale', SCALES)
def test_expansion_placements_match_legacy(scale: float) -> None:
    got = [_args(spot) for spot in ui_layout.expansion_placements(scale)]
    assert got == _legacy_expansion_places(scale)


@pytest.mark.parametrize('scale', SCALES)
def test_resource_buttons_match_legacy(scale: float) -> None:
    links = _resource_links()
    got = [(button.text, links[button.key], _args(button.place)) for button in ui_layout.resource_buttons(scale)]
    assert got == _legacy_resource_buttons(scale)


# ---------------------------------------------------------------- anchors and invariants


@pytest.mark.parametrize(('slot', 'expected'), [(0, (12, 26, 60, 50)), (19, (228, 250, 60, 50))])
def test_portrait_anchors_at_scale_1(slot: int, expected: PlaceArgs) -> None:
    assert _args(ui_layout.portrait_placements(1)[slot]) == expected


def test_landscape_covers_every_grid_slot_once() -> None:
    slots = [slot for slot, _ in ui_layout.landscape_placements(1)]
    assert sorted(slots) == list(range(MECH_OBSW_COUNT))


def test_slot_order_ranges() -> None:
    order = ui_layout.SLOT_ORDER
    assert order.grid == range(20)
    assert order.rotary == range(20, 26)
    assert order.spare == range(26, 36)
    assert order.expansion == range(36, 68)
    assert order.total == 68


def test_slot_order_agrees_with_shared() -> None:
    order = ui_layout.SLOT_ORDER
    assert order.grid.stop == MECH_OBSW_COUNT
    assert order.expansion.start == EXP_BUTTON_START
    assert order.total == MAX_KEY_COUNT
    assert [is_rotary_encoder_button(i) for i in range(order.total)] == [i in order.rotary for i in range(order.total)]
    assert [is_expansion_button(i) for i in range(order.total)] == [i in order.expansion for i in range(order.total)]


def test_slot_order_raises_runtime_error_on_count_mismatch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ui_layout, 'MAX_KEY_COUNT', MAX_KEY_COUNT + 1)
    slot_order = ui_layout.__dict__['_slot_order']
    with pytest.raises(RuntimeError, match='expected 69'):
        slot_order()


@pytest.mark.parametrize('scale', SCALES)
def test_b42_unscaled_sizes(scale: float) -> None:
    assert {(spot.width, spot.height) for _, spot in ui_layout.landscape_placements(scale)} == {(53, 53)}
    assert {(spot.width, spot.height) for spot in ui_layout.expansion_placements(scale)} == {(85, 25)}
    portrait = ui_layout.portrait_placements(scale)
    assert [spot.x for spot in portrait[:4]] == [12 * (c + 1) + int(60 * scale) * c for c in range(4)]


def test_resource_keys_match_gui_wiring() -> None:
    keys = [button.key for button in ui_layout.resource_buttons(1)]
    assert keys == list(_resource_links())
