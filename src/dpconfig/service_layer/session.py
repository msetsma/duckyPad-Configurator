"""The session model: the connected device and what was loaded from it, without any UI state.

``Session`` is the half of the old ``AppState`` that Connect, Save, import and
export work on (step L4b). The GUI keeps one ``Session`` in ``AppState.session``
beside its UI state; another entrypoint can use a ``Session`` on its own.
``connect_flow`` and ``save_flow`` change its fields in place.

``saved`` is the model as last loaded or saved (B40): None until a load, set by ``mark_saved``,
``TargetUnknown`` from the start of a Save's sync until a Save ends well (B144).

``clipboard`` is the key the last Copy key copied (F22b, in-app only): None until one, kept across
loads, never saved.
"""

from dataclasses import dataclass

from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.domain.duck_objs import dp_global_settings, dp_profile
from dpconfig.domain.key_clip import KeyClip
from dpconfig.service_layer.load_notice import SkippedOnLoad
from dpconfig.service_layer.model_snapshot import ModelSnapshot, take_snapshot


__all__ = ['SavedModel', 'Session', 'TargetUnknown']


@dataclass(frozen=True)
class TargetUnknown:
    """A sync started and no Save ended well since: no model is known to be on the target, so every model is unsaved."""


SavedModel = ModelSnapshot | TargetUnknown | None


class Session:
    """The device, the settings, the profiles, the folder they came from and what the load skipped."""

    __slots__ = ('clipboard', 'device', 'profiles', 'root_path', 'saved', 'settings', 'skipped_on_load')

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
        self.clipboard: KeyClip | None = None

    def mark_saved(self) -> None:
        """The model now equals what was loaded or saved."""
        self.saved = take_snapshot(self.profiles, self.settings)

    def mark_sync_started(self) -> None:
        """The target is being changed: the model counts as unsaved until ``mark_saved`` (B144)."""
        self.saved = TargetUnknown()

    def has_unsaved_changes(self) -> bool:
        """The model differs from what was loaded or last saved, or a sync did not end well; False before a load."""
        return self.saved is not None and take_snapshot(self.profiles, self.settings) != self.saved
