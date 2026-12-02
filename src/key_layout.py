"""Key slot mapping between duckyPad 2020 (15 keys) and duckyPad Pro (20 keys).

The in-memory model always uses the Pro layout. A 2020 tree is converted on
load; on save, each Pro slot is mapped back to the slot number of the target
model (docs/data-model.md).
"""

from collections.abc import Mapping, Sequence
from types import MappingProxyType

from device_model import DP_MODEL_DUCKYPAD_PRO
from dp_constants import MAX_KEY_COUNT
from duck_objs import dp_key


__all__ = ['DP20_TO_DP24_LOOKUP_0IDX', 'DP24_TO_DP20_LOOKUP_1IDX', 'dp20_keylist_to_dp24', 'get_appropriate_key_index']

# Pro key number (1-based) -> 2020 key number (1-based). Pro slots 4, 8, 12, 16
# and 20+ have no 2020 equivalent.
DP24_TO_DP20_LOOKUP_1IDX: Mapping[int, int] = MappingProxyType(
    {1: 1, 2: 2, 3: 3, 5: 4, 6: 5, 7: 6, 9: 7, 10: 8, 11: 9, 13: 10, 14: 11, 15: 12, 17: 13, 18: 14, 19: 15}
)
# 2020 key slot (0-based) -> Pro key slot (0-based).
DP20_TO_DP24_LOOKUP_0IDX: Mapping[int, int] = MappingProxyType(
    {0: 0, 1: 1, 2: 2, 3: 4, 4: 5, 5: 6, 6: 8, 7: 9, 8: 10, 9: 12, 10: 13, 11: 14, 12: 16, 13: 17, 14: 18}
)


def get_appropriate_key_index(key_index: int, device_type: int) -> int | None:
    """The key number to write for ``key_index`` on a ``device_type`` target, or None to skip it.

    B6, B13: any model other than Pro (including "unknown") gets the 2020 layout.
    """
    if device_type == DP_MODEL_DUCKYPAD_PRO:
        return key_index
    return DP24_TO_DP20_LOOKUP_1IDX.get(key_index)


def dp20_keylist_to_dp24(keylist: Sequence[dp_key | None]) -> list[dp_key | None]:
    """A Pro-layout key list holding the keys of a 2020-layout ``keylist``.

    B26 fixed: each moved key's ``index`` becomes its new 1-based key number.
    """
    new_klist: list[dp_key | None] = [None] * MAX_KEY_COUNT
    for dp20_slot, this_key in enumerate(keylist):
        if this_key is None:
            continue
        dp24_index = DP20_TO_DP24_LOOKUP_0IDX.get(dp20_slot)
        if dp24_index is None or dp24_index < 0 or dp24_index >= MAX_KEY_COUNT:
            continue
        # The freshly loaded keys are owned by the caller's load.
        this_key.index = dp24_index + 1
        new_klist[dp24_index] = this_key
    return new_klist
