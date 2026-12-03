"""The GUI's state: the session model and the editor's UI state, for any toolkit.

``AppState`` is the one mutable object the GUI keeps (steps 7.5a and 7.5b).
Handlers read and write its fields instead of module globals, so a test can
hand the extracted glue one ``AppState`` and read the result back from it.

The model is one required ``session.Session`` (step L4b: device, settings,
profiles, folder, load report), never replaced by another one. The UI fields
start at the values the GUI's old globals had: no key selected, violet as the
last picked colour, no drag, expansion module 0, no one-time notice shown and
an editor that was never edited or checked, and onboard slots not placed yet.
``operation`` names the running Connect, Save, Import or Export (step 8.1, B11); None when none runs.
``jobs`` runs its blocking calls on a worker, one at a time (step 8.3).
``background`` runs the startup network calls on daemon threads (step 8.5, B20).
The grouped UI fields are frozen records that a handler replaces (``dataclasses.replace``) instead of changing.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from dpconfig.domain.profile_codec import Rgb
from dpconfig.service_layer.background import BackgroundCalls
from dpconfig.service_layer.session import Session
from dpconfig.service_layer.worker import JobRunner


__all__ = [
    'INITIAL_LAST_RGB',
    'AppState',
    'DragState',
    'EditorState',
    'Notices',
    'has_one_line_labels',
    'has_selected_key',
]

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
    """The session model and the UI state that goes with it."""

    __slots__ = (
        'background',
        'drag',
        'editor',
        'expansion_page',
        'jobs',
        'keys_landscape',
        'last_rgb',
        'notices',
        'operation',
        'selected_key',
        'session',
    )

    def __init__(self, *, session: Session) -> None:
        self.session = session
        self.selected_key: int | None = None
        self.last_rgb: Rgb = INITIAL_LAST_RGB
        self.drag = DragState()
        self.expansion_page = 0
        self.keys_landscape: bool | None = None
        self.notices = Notices()
        self.editor = EditorState()
        self.operation: str | None = None
        self.jobs = JobRunner()
        self.background = BackgroundCalls()


def has_one_line_labels(state: AppState) -> bool:
    """The target is a duckyPad 2020, which shows only line 1 of a key label; False for a Pro and an unknown model."""
    device = state.session.device
    return device.device_type == device.dp20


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
