"""The session model: the connected device and what was loaded from it, without any UI state.

``Session`` is the half of the old ``AppState`` that Connect, Save, import and
export work on (step L4b). The GUI keeps one ``Session`` in ``AppState.session``
beside its UI state; another entrypoint can use a ``Session`` on its own.
``connect_flow`` and ``save_flow`` change its fields in place.

``profiles`` is a new list after every load and the same list through edits, Undo and Save, so its identity tells
one loaded model from the next (the core's undo history follows it).

``saved`` is the model as last loaded or saved (B40): None until a load, set by ``mark_saved``,
``TargetUnknown`` from the start of a Save's sync until a Save ends well (B144).

``clipboard`` is the key the last Copy key copied (F22b, in-app only): None until one, kept across
loads, never saved.

F8: ``pad_copy`` is the open pad copy (``pad_copy_store.PadCopy``), None for an opened folder and before a
load; Save then writes the copy, not a pad. ``pad`` is the info of the copy's pad as the last Connect or
Deploy found it (None: not seen since the copy opened), and ``pad_changed`` is True after a Connect found the
pad changed since the last Deploy and the owner kept the copy, until the next Deploy ends well.

``disk`` holds the folder's files as the app last read or wrote them (dpc-267, ``disk_guard``): one record after a
load or a Save, one more for each Save that stopped in its sync, which leaves old and new files; empty before a load.

F5: ``folder_is_pro`` tells which model's key numbers the files at ``root_path`` use: the answer given at the load,
then the target model once a Save wrote them.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from dpconfig.adapters.disk_files import DiskFiles
from dpconfig.adapters.pad_copy_store import PadCopy
from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.domain.duck_objs import dp_global_settings, dp_profile
from dpconfig.domain.key_clip import KeyClip
from dpconfig.service_layer.load_notice import SkippedOnLoad
from dpconfig.service_layer.model_snapshot import ModelSnapshot, take_snapshot


__all__ = ['KnownFiles', 'SavedModel', 'Session', 'TargetUnknown']

KnownFiles = tuple[DiskFiles, ...]


@dataclass(frozen=True)
class TargetUnknown:
    """A sync started and no Save ended well since: no model is known to be on the target, so every model is unsaved."""


SavedModel = ModelSnapshot | TargetUnknown | None


class Session:
    """The device, the settings, the profiles, the folder they came from and what the load skipped."""

    __slots__ = (
        'clipboard',
        'device',
        'disk',
        'folder_is_pro',
        'loads',
        'pad',
        'pad_changed',
        'pad_copy',
        'profiles',
        'root_path',
        'saved',
        'settings',
        'skipped_on_load',
    )

    def __init__(
        self,
        *,
        device: DuckyPadDevice,
        settings: dp_global_settings,
        profiles: list[dp_profile],
        root_path: str,
        skipped_on_load: SkippedOnLoad,
    ) -> None:
        self.device = device
        self.settings = settings
        self.profiles = profiles
        self.root_path = root_path
        self.skipped_on_load = skipped_on_load
        self.saved: SavedModel = None
        self.disk: KnownFiles = ()
        self.clipboard: KeyClip | None = None
        self.pad_copy: PadCopy | None = None
        self.pad: Mapping[str, Any] | None = None
        self.pad_changed = False
        self.folder_is_pro = False
        self.loads = 0

    def mark_saved(self) -> None:
        """The model now equals what was loaded or saved."""
        self.saved = take_snapshot(self.profiles, self.settings)

    def mark_sync_started(self) -> None:
        """The target is being changed: the model counts as unsaved until ``mark_saved`` (B144)."""
        self.saved = TargetUnknown()

    def open_copy(self, copy: PadCopy | None) -> None:
        """F8: ``copy`` is now the open pad copy (None: an opened folder); its pad is not seen yet."""
        self.pad_copy = copy
        self.pad = None
        self.pad_changed = False

    def has_unsaved_changes(self) -> bool:
        """The model differs from what was loaded or last saved, or a sync did not end well; False before a load."""
        return self.saved is not None and take_snapshot(self.profiles, self.settings) != self.saved
