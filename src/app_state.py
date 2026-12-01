"""The GUI's session model: which device is connected and what was loaded from it.

``AppState`` is the one mutable object the GUI keeps for its model (step 7.5a).
Handlers read and write its fields instead of module globals, so a test can
hand the extracted glue one ``AppState`` and read the result back from it.
"""

from duck_objs import dp_global_settings, dp_profile
from hid_common import dp_type
from load_notice import SkippedOnLoad


__all__ = ['AppState']


class AppState:
    """The connected device, the settings, the loaded profiles, their folder and what the load skipped."""

    __slots__ = ('device', 'profiles', 'root_path', 'settings', 'skipped_on_load')

    def __init__(
        self,
        *,
        device: dp_type,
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
