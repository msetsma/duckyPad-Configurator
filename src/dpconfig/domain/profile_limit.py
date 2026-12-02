"""How many profiles each duckyPad model loads (B103, B106)."""

from dpconfig.domain.device_model import DP_MODEL_OG_DUCKYPAD
from dpconfig.domain.dp_constants import MAX_PROFILE_COUNT_DP20, MAX_PROFILE_COUNT_PRO


__all__ = ['max_profile_count']


def max_profile_count(device_type: int) -> int:
    """The profile limit of ``device_type``: 31 on a duckyPad 2020, else 63 (a Pro or an unknown model)."""
    return MAX_PROFILE_COUNT_DP20 if device_type == DP_MODEL_OG_DUCKYPAD else MAX_PROFILE_COUNT_PRO
