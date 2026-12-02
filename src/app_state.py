"""The GUI's session model: which device is connected, what was loaded, and the editor's UI state.

``AppState`` is the one mutable object the GUI keeps (steps 7.5a and 7.5b).
Handlers read and write its fields instead of module globals, so a test can
hand the extracted glue one ``AppState`` and read the result back from it.

The model fields (``device``, ``settings``, ``profiles``, ``root_path``,
``skipped_on_load``) are required. The UI fields start at the values the GUI's
old globals had: no key selected, violet as the last picked colour, no drag,
expansion module 0, no one-time notice shown and an editor that was never
edited or checked, and onboard slots not placed yet. The grouped UI fields are frozen records that a handler
replaces (``dataclasses.replace``) instead of changing.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from device_model import DuckyPadDevice
from duck_objs import dp_global_settings, dp_profile
from load_notice import SkippedOnLoad
from profile_codec import Rgb


__all__ = ['INITIAL_LAST_RGB', 'AppState', 'DragState', 'EditorState', 'Notices', 'has_selected_key']

# The colour the "custom colour" checkboxes use before the user picks any colour.
INITIAL_LAST_RGB: Rgb = (238, 130, 238)


@dataclass(frozen=True)
class DragState:
    """The key slots of a drag in progress: where it started and the slot under the pointer."""

    source: int | None = None
    destination: int | None = None


@dataclass(frozen=True)
class Notices:
    """Which one-time "howdy!" notices this session has shown."""

    halfstep_shown: bool = False
    onrelease_shown: bool = False


@dataclass(frozen=True)
class EditorState:
    """The script editor's timer: when the box last changed, and the listing the last syntax check compiled."""

    last_edit: float = 0.0
    last_listing: tuple[str, ...] = ()


class AppState:
    """The model (device, settings, profiles, folder, load report) and the session's UI state."""

    __slots__ = (
        'device',
        'drag',
        'editor',
        'expansion_page',
        'keys_landscape',
        'last_rgb',
        'notices',
        'profiles',
        'root_path',
        'selected_key',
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
        # The key slot being edited (an index into key_button_list), or None.
        self.selected_key: int | None = None
        # The last colour picked or shown; the custom key and key-down colour checkboxes apply it.
        self.last_rgb: Rgb = INITIAL_LAST_RGB
        self.drag = DragState()
        # The expansion module shown (0 to MAX_EXPANSION_MODULE_COUNT - 1).
        self.expansion_page = 0
        # The layout the 20 onboard slots were last placed in (True: landscape); None before the first place.
        self.keys_landscape: bool | None = None
        self.notices = Notices()
        self.editor = EditorState()


def has_selected_key(state: AppState, profile_selection: Sequence[int]) -> bool:
    """A profile row is selected and a key slot is chosen: the guard of the key and script handlers.

    ``profile_selection`` is the profile list's selection (Tk: ``curselection()``).
    The one rule behind ``script_editor_flow`` (step 7.9c), ``key_config_flow``
    (step 7.9d) and ``key_grid_flow.rotate`` (step 7.9e, which replaced the GUI's
    ``is_key_selected``).
    """
    if len(profile_selection) <= 0:
        return False
    return state.selected_key is not None
