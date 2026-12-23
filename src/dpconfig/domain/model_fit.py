"""A duckyPad 2020 and a duckyPad Pro never use each other's profiles (owner decision 2026-12-23, dpc-7yv).

The two models are not compatible, so the app converts no profile of one model into the other. Each
load, import and push takes its files as the model they are for and refuses another model's. The
in-memory Pro layout of a 2020 tree (``key_layout``) is how the app holds a 2020's profiles, not a
conversion: a 2020 tree is saved back to a 2020 in its own key numbers.

What tells a model: a connected pad, a pad copy's ``pad.json``, a backup's name, the "made from" answer, or
the mark Export writes in a zip (``MODEL_TOKENS``). The files themselves tell only one thing: a key number
past 15 is not a 2020's.
"""

from collections.abc import Mapping, Sequence
from types import MappingProxyType

from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD
from dpconfig.domain.duck_objs import dp_profile
from dpconfig.domain.key_layout import DP20_TO_DP24_LOOKUP_0IDX, get_appropriate_key_index


__all__ = ['MODEL_TOKENS', 'import_refusal', 'model_name', 'pro_tree_refusal', 'wrong_model_text']

MODEL_TOKENS: Mapping[str, int] = MappingProxyType({'pro': DP_MODEL_DUCKYPAD_PRO, '2020': DP_MODEL_OG_DUCKYPAD})
_DP20_KEY_COUNT = len(DP20_TO_DP24_LOOKUP_0IDX)
_NOT_COMPATIBLE = (
    "A duckyPad 2020 and a duckyPad Pro are not compatible, so the app does not use one model's profiles on the other."
)


def model_name(model: int) -> str:
    """'duckyPad Pro' or 'duckyPad 2020'; any model but a Pro is a 2020, as ``key_layout`` saves it."""
    return 'duckyPad Pro' if model == DP_MODEL_DUCKYPAD_PRO else 'duckyPad 2020'


def wrong_model_text(what: str, made_for: int, target: int, instead: str) -> str:
    """'<what> for a <made_for>, and the target is a <target>.', the reason, then ``instead``, what to do."""
    return (
        f'{what} for a {model_name(made_for)}, and the target is a {model_name(target)}.\n\n'
        f'{_NOT_COMPATIBLE}\n\n{instead}'
    )


def pro_tree_refusal(profiles: Sequence[dp_profile]) -> str | None:
    """Why a tree read in a 2020's key numbers is a Pro's: its first key past 15; None when it has none.

    ``profiles`` are as read from disk, before ``key_layout`` places them: slot ``n`` is key ``n + 1``.
    """
    for profile in profiles:
        for slot, key in enumerate(profile.keylist):
            if key is not None and slot >= _DP20_KEY_COUNT:
                return (
                    f'These profiles are for a duckyPad Pro, not a duckyPad 2020: profile {profile.name} has key '
                    f'{slot + 1}, and a duckyPad 2020 has keys 1 to {_DP20_KEY_COUNT}.\n\n{_NOT_COMPATIBLE}\n\n'
                    'Open them as a duckyPad Pro, or use them on a duckyPad Pro.'
                )
    return None


def import_refusal(profile: dp_profile, made_for: int | None, target: int) -> str | None:
    """Why ``profile`` (read in the Pro layout) cannot be imported on a ``target``; None when it can.

    ``made_for`` is the model Export marked, or None for a zip without a mark (an older export, or one
    zipped by hand). Such a zip has the Pro layout: a 2020 refuses it only when it has a key a 2020 lacks.
    """
    instead = f'Import it while profiles for a {model_name(made_for or DP_MODEL_DUCKYPAD_PRO)} are open.'
    if made_for is not None and made_for != target:
        return (
            f'This profile was exported from a {model_name(made_for)}, and the open profiles are for a '
            f'{model_name(target)}.\n\n{_NOT_COMPATIBLE}\n\n{instead}'
        )
    if made_for is not None or target == DP_MODEL_DUCKYPAD_PRO:
        return None
    extra = [
        key.index for key in profile.keylist if key is not None and get_appropriate_key_index(key.index, target) is None
    ]
    if not extra:
        return None
    return (
        f'This profile has keys a duckyPad 2020 does not have (Pro keys {", ".join(map(str, extra))}), so it is for '
        f'a duckyPad Pro.\n\n{_NOT_COMPATIBLE}\n\n{instead}'
    )
