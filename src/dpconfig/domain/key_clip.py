"""Copy a key out of a profile and paste it into a slot (F22a, pure).

``KeyClip`` is a whole key as the user sees it: its two name lines, its colour, its two options and
its On Press and On Release scripts. It holds no slot, file number, path or bytecode, so it is the
same on every model and fits in a snippet file as plain values (decision 6): ``dataclasses.asdict``
gives only strings, ints, bools and None.

``copy_key`` reads a slot. ``paste_key`` returns a new profile with a new key in the slot and leaves
its argument as it was; ``PastedKey.replaced`` is the key object the slot held before, untouched, so
an undo can put it back (decision 4). The pasted key gets no paths and no bytecode: Save compiles
it and writes ``key<n>.txt`` and ``key<n>-release.txt`` for its own number, and a blank release
script writes no release file, so no file of the replaced key is left behind (B4).
"""

import copy
from dataclasses import dataclass

from dpconfig.domain.domain_errors import DuckypadError
from dpconfig.domain.duck_objs import dp_key, dp_profile
from dpconfig.domain.key_slots import visible_slots
from dpconfig.domain.profile_codec import Rgb


__all__ = ['KeyClip', 'KeyClipError', 'PastedKey', 'copy_key', 'paste_key']


class KeyClipError(DuckypadError):
    """A copy from an empty slot, or a paste into a slot the model does not show."""


@dataclass(frozen=True)
class KeyClip:
    """A key without its place: label lines, colour (None: the profile's), options and both scripts."""

    name: str | None
    name_line2: str | None
    color: Rgb | None
    allow_abort: bool
    dont_repeat: bool
    press_script: str
    release_script: str


@dataclass(frozen=True)
class PastedKey:
    """The profile ``paste_key`` made, and the key the slot held before (None for an empty slot)."""

    profile: dp_profile
    replaced: dp_key | None


def copy_key(profile: dp_profile, slot: int) -> KeyClip:
    """The key in ``slot`` of ``profile``; ``KeyClipError`` for an empty slot."""
    key = profile.keylist[slot] if 0 <= slot < len(profile.keylist) else None
    if key is None:
        raise KeyClipError(f'slot {slot} holds no key to copy')
    return KeyClip(
        name=key.name,
        name_line2=key.name_line2,
        color=None if key.color is None else (key.color[0], key.color[1], key.color[2]),
        allow_abort=bool(key.allow_abort),
        dont_repeat=bool(key.dont_repeat),
        press_script=key.script or '',
        release_script=key.script_on_release or '',
    )


def _key_from_clip(clip: KeyClip, slot: int) -> dp_key:
    key = dp_key()
    key.index = slot + 1
    key.name = clip.name
    key.name_line2 = clip.name_line2
    key.color = clip.color
    key.allow_abort = clip.allow_abort
    key.dont_repeat = clip.dont_repeat
    key.script = clip.press_script
    key.script_on_release = clip.release_script
    return key


def paste_key(profile: dp_profile, slot: int, clip: KeyClip, *, model: int) -> PastedKey:
    """A copy of ``profile`` with a key made from ``clip`` in ``slot``, replacing any key there.

    ``KeyClipError`` when ``model`` does not show ``slot`` (``key_slots.visible_slots``: a 2020 has
    no encoders, column 4 or expansion channels; no model shows the spare pads). ``profile`` and
    its keys do not change; the other slots of the copy hold the same key objects.
    """
    if slot not in visible_slots(model):
        raise KeyClipError(f'slot {slot} is not a key of this model')
    keylist = list(profile.keylist)
    replaced = keylist[slot]
    keylist[slot] = _key_from_clip(clip, slot)
    pasted = copy.copy(profile)
    pasted.keylist = keylist
    return PastedKey(profile=pasted, replaced=replaced)
