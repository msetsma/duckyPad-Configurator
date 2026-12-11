"""Keys a Save to a duckyPad 2020 leaves out, and the Yes/No text that asks first (B69).

The model always uses the Pro layout. A Save to any model other than Pro maps
each key to a 2020 key number (``key_layout.get_appropriate_key_index``); Pro
column 4, the rotary encoders, the spare slots and the expansion channels have
none, so Save writes no file for them, neither on the target nor in the
backup. Since B13 the grid does not show those slots on a 2020, so the user
cannot see or move such keys there. Save asks first and lists them: Yes saves
without them (they stay in the app until the next load), No cancels Save.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from dpconfig.domain.dp_constants import (
    CHANNELS_PER_EXPANSION_MODULE,
    EXP_BUTTON_START,
    MECH_OBSW_COUNT,
    ROTARY_ENCODER_SW_COUNT,
)
from dpconfig.domain.duck_objs import dp_profile
from dpconfig.domain.key_layout import get_appropriate_key_index
from dpconfig.service_layer.ui_ports import Buttons


__all__ = [
    'DROPPED_BUTTONS',
    'DROPPED_TITLE',
    'MAX_LISTED',
    'DroppedKey',
    'dropped_question_text',
    'find_dropped',
    'slot_label',
]

DROPPED_TITLE = 'Keys a duckyPad 2020 does not have'
DROPPED_BUTTONS = Buttons(yes='Save without them', no='Cancel save')
MAX_LISTED = 12
_ENCODER_ACTIONS = ('turn right', 'turn left', 'push')
_ENCODER_START = MECH_OBSW_COUNT + 1
_SPARE_START = _ENCODER_START + ROTARY_ENCODER_SW_COUNT
_EXPANSION_START = EXP_BUTTON_START + 1

_HEADER = (
    'These keys are in slots a duckyPad 2020 does not have (the app hides them on a 2020), '
    'so Save leaves them out of the {target} and out of the backup:'
)
_KEEP = 'To keep them, export the profile first (Export keeps every slot), or save to a duckyPad Pro.'
_ANSWERS = (
    f'{DROPPED_BUTTONS.yes}: they stay in the app until the next load.\n{DROPPED_BUTTONS.no}: nothing is written.'
)


@dataclass(frozen=True)
class DroppedKey:
    """A key in profile ``profile`` at Pro key number ``key_number`` (1-based) that the target has no slot for."""

    profile: str
    key_number: int
    name: str


def slot_label(key_number: int) -> str:
    """Where Pro key number ``key_number`` (1-based) sits, as the dialog names it."""
    if key_number < _ENCODER_START:
        return f'key {key_number} (column 4)'
    if key_number < _SPARE_START:
        offset = key_number - _ENCODER_START
        encoder, action = divmod(offset, len(_ENCODER_ACTIONS))
        return f'rotary encoder {encoder + 1} {_ENCODER_ACTIONS[action]}'
    if key_number < _EXPANSION_START:
        return f'spare slot {key_number}'
    module, channel = divmod(key_number - _EXPANSION_START, CHANNELS_PER_EXPANSION_MODULE)
    return f'expansion module {module + 1} channel {channel + 1}'


def find_dropped(profiles: Sequence[dp_profile], device_type: int) -> tuple[DroppedKey, ...]:
    """Every key of ``profiles`` that a Save to a ``device_type`` target leaves out, in profile and slot order."""
    return tuple(
        DroppedKey(str(profile.name), key.index, key.name or '')
        for profile in profiles
        for key in profile.keylist
        if key is not None and get_appropriate_key_index(key.index, device_type) is None
    )


def _entry(item: DroppedKey) -> str:
    named = f' "{item.name}"' if item.name else ''
    return f'- Profile {item.profile}, {slot_label(item.key_number)}{named}'


def dropped_question_text(dropped: Sequence[DroppedKey], target: str = 'duckyPad', limit: int = MAX_LISTED) -> str:
    """The question for ``dropped`` (``target``: 'duckyPad' or 'folder'), the list cut at ``limit``."""
    shown = [_entry(item) for item in dropped[:limit]]
    hidden = len(dropped) - limit
    if hidden > 0:
        shown.append(f'...and {hidden} more')
    return '\n\n'.join(['\n'.join([_HEADER.format(target=target), *shown]), _KEEP, _ANSWERS])
