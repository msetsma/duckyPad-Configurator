"""The session model: the connected device and what was loaded from it, without any UI state.

``Session`` is the half of the old ``AppState`` that Connect, Save, import and
export work on (step L4b). The GUI keeps one ``Session`` in ``AppState.session``
beside its UI state; another entrypoint can use a ``Session`` on its own.
``connect_flow`` and ``save_flow`` change its fields in place.

``saved`` is the model as last loaded or saved (B40): None until a load, set by ``mark_saved``.
"""

from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.domain.duck_objs import dp_global_settings, dp_profile
from dpconfig.service_layer.load_notice import SkippedOnLoad
from dpconfig.service_layer.model_snapshot import ModelSnapshot, take_snapshot


__all__ = ['Session']


class Session:
    """The device, the settings, the profiles, the folder they came from and what the load skipped."""

    __slots__ = ('device', 'profiles', 'root_path', 'saved', 'settings', 'skipped_on_load')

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
        self.saved: ModelSnapshot | None = None

    def mark_saved(self) -> None:
        """The model now equals what was loaded or saved."""
        self.saved = take_snapshot(self.profiles, self.settings)

    def has_unsaved_changes(self) -> bool:
        """The model differs from what was loaded or last saved; False when nothing was loaded."""
        return self.saved is not None and take_snapshot(self.profiles, self.settings) != self.saved
