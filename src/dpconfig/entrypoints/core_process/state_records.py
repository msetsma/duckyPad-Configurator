"""The ``State`` message and the views it holds: what the UI shows (F2 phase 3).

Part of the message contract: ``protocol`` re-exports every name here, and the
TypeScript types are generated from ``protocol``. Kept apart only to keep ``protocol`` short.
"""

from enum import StrEnum
from typing import Literal

from dpconfig.entrypoints.core_process.pad_copy_records import (
    DeployLineView,
    LibraryCopyView,
    PadCopyView,
    UnsavedMarksView,
)
from dpconfig.entrypoints.core_process.records import Record
from dpconfig.entrypoints.core_process.snippet_records import SnippetView


__all__ = [
    'AppSettings',
    'AppUpdate',
    'ConnectHint',
    'ConnectionKind',
    'DeviceModel',
    'EditorCheck',
    'FirmwareUpdate',
    'KeyClipView',
    'KeyEditor',
    'KeyNameLimitKind',
    'KeyUndo',
    'KeyView',
    'ProfileSummary',
    'ProfileView',
    'ScriptTab',
    'State',
    'StdlibFetch',
]


class DeviceModel(StrEnum):
    UNKNOWN = 'unknown'
    PRO = 'pro'
    DP20 = 'dp20'


class ConnectionKind(StrEnum):
    """How the loaded profiles reach their target: none yet, a local folder, the Pro's drive, or 2020 HID files."""

    NONE = 'none'
    LOCAL_DIR = 'local_dir'
    USB_DRIVE = 'usb_drive'
    HID = 'hid'


class ScriptTab(StrEnum):
    """The script editor's tab: the On Press or the On Release script."""

    PRESS = 'press'
    RELEASE = 'release'


class KeyNameLimitKind(StrEnum):
    """Which key-name hint to show: 5 letters on a Pro upright, 4 rotated, 7 and one line on a 2020 (KY-4)."""

    PORTRAIT = 'portrait'
    LANDSCAPE = 'landscape'
    DP20 = 'dp20'


class KeyView(Record):
    """A slot of the selected profile that holds a key, without its scripts.

    ``number`` is the key's file number on the target (``key<number>.txt``): the slot plus one
    on a Pro, the 2020 number on a 2020 (Pro key 5 is 2020 key 4), None when the target has
    no such key (KY-24). ``name`` and ``name_line2`` are the label lines as loaded (None when
    the file has none); ``label``, ``background`` and ``foreground`` are what the grid shows
    (``key_grid_flow.key_face``: cleaned text, the key's or the profile's colour, ``black`` or
    ``white`` text). ``color`` is the key's own colour, None for the profile's background.
    ``has_press_script`` and ``has_release_script`` mark a script that is not blank; ``problems``
    counts the key's scripts Save would refuse to compile (``script_problems.key_problems``).
    """

    slot: int
    number: int | None
    name: str | None
    name_line2: str | None
    label: str
    background: str
    foreground: str
    color: str | None
    allow_abort: bool
    dont_repeat: bool
    has_press_script: bool
    has_release_script: bool
    problems: int


class ProfileView(Record):
    """The selected profile: its settings and every slot that holds a key.

    ``kd_color`` None means the custom key-down colour is off. An empty slot is drawn in
    ``bg_color``, or in the UI's own dim colour when ``dim_unused`` (``key_grid_flow.redraw_keys``).
    """

    name: str
    bg_color: str
    kd_color: str | None
    dim_unused: bool
    landscape: bool
    upper_halfstep: bool
    lower_halfstep: bool
    keys: tuple[KeyView, ...]


class ProfileSummary(Record):
    """A row of the profile list beside its name: the background colour, the keys and their problems.

    ``keys`` counts the slots that hold a key; ``problems`` is the sum of their ``KeyView.problems``, or None
    until the core has checked the profile's scripts between commands (B202; the shown profile is always counted).
    """

    bg_color: str
    keys: int
    problems: int | None


class EditorCheck(Record):
    """A syntax check's result: ``text`` under the box, ``ok``, and ``line`` (from 1) to mark, None for none."""

    ok: bool
    text: str
    line: int | None


class KeyEditor(Record):
    """The selected slot: the name box's text and the shown tab's script.

    ``exists`` is False for an empty slot (the UI then shows a hint instead of the scripts).
    ``check`` is the last syntax check of the shown script: None before one and for an empty slot.
    """

    slot: int
    exists: bool
    name_text: str
    script: str
    check: EditorCheck | None


class KeyUndo(Record):
    """The key edit ``undo_key_edit`` would undo: the last key swap, Remove key or paste of the shown profile.

    ``kind`` ``swap``: the key moved to ``slot`` goes back; ``remove``: the key removed from ``slot``
    comes back; ``paste``: the key the paste replaced in ``slot`` comes back (an empty slot is empty
    again). Kept while its profile is selected, its slots are shown and ``slot`` still holds a
    key (swap), is still empty (remove) or still holds the pasted key as pasted (paste: an edit of it ends it); once not, it is gone for good.
    """

    kind: Literal['swap', 'remove', 'paste']
    slot: int


class KeyClipView(Record):
    """The key ``copy_key`` put on the in-app clipboard, as ``paste_key`` would paste it (F22b).

    ``name`` and ``name_line2`` are its label lines; ``color`` its own colour (``#rrggbb``), None
    for the profile's.
    """

    name: str | None
    name_line2: str | None
    color: str | None


class AppUpdate(Record):
    """The app update label: "This app (<version>): Checking...", then the check's result.

    ``update_available`` marks the label that offers the update. ``tag`` is the newest release's tag while
    ``update_available``, else None: the shell installs that release (F2 6.1).
    """

    text: str
    update_available: bool
    tag: str | None


class FirmwareUpdate(Record):
    """The firmware update label: "Firmware: Unknown" until Connect, then the firmware check's result (D8).

    It names the connected duckyPad's firmware; with no duckyPad connected (nothing loaded, a local
    folder, a duckyPad the firmware gate refused) it is "Firmware: Unknown". ``update_available``
    marks the label that offers the model's update page (``open_link`` ``firmware_update``).
    """

    text: str
    update_available: bool


class ConnectHint(Record):
    """Why the last Connect's scan loaded nothing (``title``) and what to try (``text``) (``connect_prompts.scan_hint``).

    No duckyPad found, or one found that could not be opened: then ``text`` is the Input Monitoring
    hint on macOS, the udev rule hint on Linux, and the core's tips on Windows.
    """

    title: str
    text: str


class StdlibFetch(Record):
    """The header editor's "Fetch Latest": ``running`` until it ends, then ``result`` (a ``stdlib_fetch_result`` name).

    The UI shows the result itself.
    """

    running: bool
    result: str | None


class AppSettings(Record):
    """The app settings the core holds: ``backup_keep``, how many model backups a finished Save keeps
    (``SetBackupKeep``; at start ``DUCKYPAD_BACKUP_KEEP`` or 20), ``ui_scale``, ``DUCKYPAD_UI_SCALE``
    or 1 (A4), which the UI takes as its default zoom, ``save_preview``, whether Save to an opened folder
    asks the ``save_preview`` question before it writes (``SetSavePreview``; on at start, F21),
    ``deploy_preview``, whether Deploy asks it (``SetDeployPreview``; on at start, F8 S4; a pad changed since
    the last Deploy is always shown), and ``library_root``, the folder of the pad copies (``SetLibraryRoot``;
    ``~/.duckypad_config`` at start, F8).
    """

    backup_keep: int
    ui_scale: float
    save_preview: bool
    deploy_preview: bool
    library_root: str


class State(Record):
    """What the UI shows. ``version`` grows with every state the core sends; a lower one is stale.

    ``operation`` names the running operation, None when idle; ``other_session`` (``OTHER_SESSION``)
    while another core holds the one-core lock, until this core gets it. ``unsaved`` is
    ``Session.has_unsaved_changes``. ``target_unknown`` is True from the start of a Save's sync
    until a Save ends well (``session.TargetUnknown``, B144): the target may hold old and new
    files, so the UI says to Save again. ``editable`` is False until a load and after a failed
    Connect (the UI disables its edit controls and Save then); every edit is refused meanwhile.
    ``max_profiles`` is the target model's profile limit (63 on a Pro, 31 on a 2020).
    ``profile_summaries`` has a row per row of ``profile_names``.
    ``visible_slots`` are the slots the grid shows: the model's (B13) and the shown expansion
    module's (``expansion_page``, 0 to 3). ``key_name_limit`` is None while no profile is selected.
    ``user_header`` is the user header as the header editor shows it; ``header_check`` the
    result of the last ``store_header``. ``app_update`` is None when the core runs no update
    check (no ``--app-version`` at start); ``stdlib_fetch`` is None before the first "Fetch Latest".
    ``key_undo`` is the key edit ``undo_key_edit`` undoes, None when there is none.
    ``clipboard`` is the key ``paste_key`` pastes, None until a ``copy_key`` (in-app only, kept across loads).
    ``snippets`` is the snippet library (F22d), by name without case; it outlasts loads and restarts.
    ``fw_update`` is the firmware update label of the connected duckyPad (D8).
    ``connect_hint`` is set by a Connect whose scan found no duckyPad it could open, and cleared by
    one whose scan found one (F18 R8). ``backups_dir`` is the folder Save writes its backups to.
    ``settings`` are the app settings (``AppSettings``).
    F8: ``pad_copy`` is the open pad copy, null for an opened folder or nothing; Save then writes the copy
    and ``deploy`` writes its pad. ``pad_connected``: the last Connect or Deploy found the copy's pad.
    ``deploy_line`` is the status bar's Deploy line (null without a copy); ``marks`` the unsaved marks.
    ``pad_copies`` is the pad list: every copy in the library folder, as read after the last F8 command.
    """

    type: Literal['state'] = 'state'
    version: int
    operation: str | None
    unsaved: bool
    target_unknown: bool
    root_path: str
    device_model: DeviceModel
    connection: ConnectionKind
    profile_names: tuple[str, ...]
    profile_summaries: tuple[ProfileSummary, ...]
    editable: bool
    max_profiles: int
    selected_profile: int | None
    profile: ProfileView | None
    expansion_page: int
    visible_slots: tuple[int, ...]
    key_name_limit: KeyNameLimitKind | None
    selected_key: int | None
    tab: ScriptTab
    key_editor: KeyEditor | None
    key_undo: KeyUndo | None
    clipboard: KeyClipView | None
    snippets: tuple[SnippetView, ...]
    user_header: str
    header_check: EditorCheck | None
    app_update: AppUpdate | None
    stdlib_fetch: StdlibFetch | None
    fw_update: FirmwareUpdate
    connect_hint: ConnectHint | None
    backups_dir: str
    settings: AppSettings
    pad_copy: PadCopyView | None
    pad_connected: bool
    deploy_line: DeployLineView | None
    marks: UnsavedMarksView
    pad_copies: tuple[LibraryCopyView, ...]
