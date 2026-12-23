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
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD
from dpconfig.domain.domain_errors import ProfileLoadError
from dpconfig.domain.duck_objs import dp_profile
from dpconfig.domain.key_layout import DP20_TO_DP24_LOOKUP_0IDX, get_appropriate_key_index


__all__ = [
    'MODEL_TOKENS',
    'FolderSign',
    'ProKey',
    'ProKeysError',
    'card_refusal',
    'import_refusal',
    'model_name',
    'pro_key',
    'sign_conflict_text',
    'wrong_model_text',
]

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


@dataclass(frozen=True)
class ProKey:
    """The first key of a tree read in a 2020's key numbers that a 2020 lacks: key ``key`` of ``profile``."""

    profile: str
    folder: str
    key: int


@dataclass(frozen=True)
class FolderSign:
    """The model a folder says it is for: by its name (``by_name``), by its ``pad.json`` (``record``), or both.

    ``device_copy``: only the name of a Save's device copy says it. An older version's Save from a folder of
    the other model wrote that copy in the other layout, so Open folder asks for it again.
    """

    model: int
    by_name: bool = False
    record: str | None = None
    device_copy: bool = False

    def said_by(self) -> str:
        """What says the model: 'its name', 'its <pad.json>', or both."""
        said = (['its name'] if self.by_name else []) + ([f'its {self.record}'] if self.record else [])
        return ' and '.join(said)

    def way_out(self) -> str:
        """What to change when the sign is wrong: rename the folder, fix or remove its ``pad.json``."""
        fixes = (['rename the folder'] if self.by_name else []) + (
            [f'fix "model" in {self.record} or remove that file'] if self.record else []
        )
        return f'If it is not for a {model_name(self.model)}, {" and ".join(fixes)}.'

    def refusal(self, folder: str, target: int, instead: str) -> str:
        """``wrong_model_text`` for ``folder``, naming what said its model, with ``instead`` and the way out."""
        what = f'{folder} ({self.said_by()} says so) is'
        return wrong_model_text(what, self.model, target, f'{instead} {self.way_out()}')


_FIRST_PRO_KEY = _DP20_KEY_COUNT + 1
# Every config.txt line that makes a key (profile_codec._key_line_number), shown for the first Pro key.
_REMOVE_KEY_LINES = (
    f'remove from config.txt every line for key {_FIRST_PRO_KEY} and up (z{_FIRST_PRO_KEY}, x{_FIRST_PRO_KEY}, '
    f'ab {_FIRST_PRO_KEY}, dr {_FIRST_PRO_KEY}, SWCOLOR_{_FIRST_PRO_KEY} and the same lines for higher keys)'
)


class ProKeysError(ProfileLoadError):
    """A tree read for a 2020 holds a Pro's key (``found``); the text is for a folder (``card_refusal``: a card)."""

    def __init__(self, found: ProKey) -> None:
        super().__init__(
            f'These profiles are for a duckyPad Pro, not a duckyPad 2020: profile {found.profile} has key '
            f'{found.key}, and a duckyPad 2020 has keys 1 to {_DP20_KEY_COUNT}.\n\n{_NOT_COMPATIBLE}\n\n'
            f"If they are a Pro's profiles, use them with a duckyPad Pro. If they are for a duckyPad 2020, "
            f'{_REMOVE_KEY_LINES} in each profile folder ({found.folder}/config.txt has key {found.key}).'
        )
        self.found = found


def pro_key(profiles: Sequence[dp_profile]) -> ProKey | None:
    """The first key past 15 of a tree read in a 2020's key numbers; None when it has none.

    ``profiles`` are as read from disk, before ``key_layout`` places them: slot ``n`` is key ``n + 1``.
    """
    for profile in profiles:
        for slot, key in enumerate(profile.keylist):
            if key is not None and slot >= _DP20_KEY_COUNT:
                return ProKey(str(profile.name), Path(str(profile.path)).name, slot + 1)
    return None


def card_refusal(found: ProKey) -> str:
    """Why Connect stops at a 2020 whose own SD card holds a Pro's key, and what to change on that card."""
    return (
        f"This duckyPad 2020's SD card holds a duckyPad Pro's key: {found.folder}/config.txt has key "
        f'{found.key}, and a duckyPad 2020 has keys 1 to {_DP20_KEY_COUNT}.\n\n{_NOT_COMPATIBLE}\n\n'
        f'With a card reader, {_REMOVE_KEY_LINES} in each profile folder on the SD card, then Connect again.'
    )


def sign_conflict_text(folder: str, first: tuple[int, str], second: tuple[int, str]) -> str:
    """Two things that each name a model for ``folder`` disagree: (model, what said it) twice. No guess is made."""
    return (
        f'{folder} says two models: {first[1]} says a {model_name(first[0])}, and {second[1]} says a '
        f'{model_name(second[0])}.\n\n{_NOT_COMPATIBLE}\n\nThe app does not guess which. Fix the one that is '
        'wrong, then try again.'
    )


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
