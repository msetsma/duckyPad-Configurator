"""The core's key clipboard (F22b): ``copy_key`` and ``paste_key`` over ``Session.clipboard``.

The clipboard is in-app only (owner decision 5): the copied key is a ``KeyClip`` held in
``Session.clipboard`` for the life of the core, so it outlasts a load and works across
profiles, folders and models. Nothing goes on the OS clipboard.

A paste into a slot that holds a key replaces it (owner decision 4); ``KeyPaste`` keeps the
replaced key so ``undo_key_edit`` can put it back. The editor turns a ``KeyClipError`` into an
``invalid`` reply.
"""

from typing import cast

from dpconfig.domain.duck_objs import dp_key, dp_profile
from dpconfig.domain.key_clip import KeyClip, KeyClipError, copy_key, paste_key
from dpconfig.entrypoints.core_process.key_undo import KeyPaste
from dpconfig.entrypoints.core_process.protocol import KeyClipView
from dpconfig.service_layer.session import Session
from dpconfig.service_layer.ui_text import rgb_to_hex


__all__ = ['EMPTY_CLIPBOARD_TEXT', 'clipboard_view', 'copy_slot', 'paste_clip', 'paste_slot']

EMPTY_CLIPBOARD_TEXT = 'nothing to paste: copy a key first'


def copy_slot(session: Session, profile: dp_profile, slot: int) -> None:
    """Put the key in ``slot`` of ``profile`` on the clipboard; ``KeyClipError`` for an empty slot."""
    session.clipboard = copy_key(profile, slot)


def paste_slot(session: Session, profile: dp_profile, slot: int) -> KeyPaste:
    """Put a key made from the clipboard in ``slot`` of ``profile``, replacing any key there.

    ``KeyClipError`` when the clipboard is empty or the model has no ``slot``; then nothing changed.
    ``profile`` keeps its identity (the list, the undo and the selection hold it): only its slot changes.
    """
    clip = session.clipboard
    if clip is None:
        raise KeyClipError(EMPTY_CLIPBOARD_TEXT)
    return paste_clip(session, profile, slot, clip)


def paste_clip(session: Session, profile: dp_profile, slot: int, clip: KeyClip) -> KeyPaste:
    """Put a key made from ``clip`` in ``slot`` of ``profile`` as ``paste_slot`` does (a snippet's insert, F22d)."""
    pasted = paste_key(profile, slot, clip, model=session.device.device_type)
    key = cast('dp_key', pasted.profile.keylist[slot])
    profile.keylist[slot] = key
    return KeyPaste(profile=profile, slot=slot, clip=clip, pasted=key, replaced=pasted.replaced)


def clipboard_view(clip: KeyClip | None) -> KeyClipView | None:
    """``State.clipboard``: what Paste would put in a slot, None while nothing was copied."""
    if clip is None:
        return None
    return KeyClipView(
        name=clip.name, name_line2=clip.name_line2, color=None if clip.color is None else rgb_to_hex(clip.color)
    )
