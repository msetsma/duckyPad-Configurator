import os
import sys
import time
from collections.abc import Sequence
from functools import partial
from datetime import datetime
from typing import Any, cast
import duck_objs
import check_update
import file_sync
import connect_flow
import fw_gate
import save_flow
import load_notice
import profile_list_flow
import script_editor_flow
import key_config_flow
import key_grid_flow
import profile_transfer
from app_state import AppState
import ui_app
import ui_dashboard
import ui_dialogs
import ui_header_editor
import ui_key_config
import ui_key_grid
import ui_profiles
import ui_script_editor
import ui_text
from app_config import AppConfig
from console_log import console
from ui_dashboard import TkStatusLine, TkUpdateLabel
from ui_key_grid import TkGridView
from ui_ports import (
    ConnectDeps,
    ConnectPorts,
    DeviceInfo,
    FwGatePorts,
    KeyConfigPorts,
    KeyGridPorts,
    ProfileListPorts,
    SaveDeps,
    SavePorts,
    ScriptEditorPorts,
)
from ui_theme import Theme
from device_model import DuckyPadDevice
from hid_common import duckypad_sync_rtc
from shared import (
    app_save_path,
    backup_path,
    ensure_dir,
    ext_lib_path,
    hid_dump_path,
    open_directory_in_file_browser,
    temp_dir_path,
)
from web_links import (
    app_update_click,
    open_discord_link,
    open_dpp_page,
    open_duckypad_troubleshooting_url,
    open_duckypad_user_manual_url,
    open_mac_linux_instruction,
    open_profile_autoswitcher_url,
    open_tindie_store,
    open_url_safe,
    script_instruction_click,
)
from progress_report import ui_print
from tkinter import (
    Button,
    Label,
    TclError,
    Tk,
)
from tkinter import filedialog
from tkinter import simpledialog
from tkinter.colorchooser import askcolor
from tkinter import messagebox
import subprocess
import hid_op
import dp20_dumpsd
import ds_stdlib
import darkdetect
import app_bootstrap

app_bootstrap.configure_process()

"""
0.13.5
changed old HOLD to EMUK command

0.13.6
Added japanese IME keys "KATAKANAHIRAGANA", "HENKAN", "MUHENKAN", "KATAKANA", "HIRAGANA", "ZENKAKUHANKAKU"

0.14.0
added EMUK replacement
only show last 50 characters when deleting folders
fixed syntax check bug where MMOUSE isnt recognized
script checking now provides error details
defaultdelay and defaultchardelay now resets correctly when running a new script in pc test-run
ask to confirm if trying to quit while saving data

0.15.0 2023 01 23
working on adding DSB support

1.0.0 2023 02 06
duckyScript 3 public beta

1.0.1 2023 02 13
minor bug fixes
better handles saving when code contains errors
removed unused code
fixed a function detection bug

1.1.0 2023 02 14
updated dsb binary format to allow banked loading
cleaned up opcode values

1.1.1 2023 02 16
changed loop break command to LBREAK to avoid conflict with BREAK keyboard key

1.2.0 2023 02 17
added profile import function
script display now hidden if no key is selected
automatically selects first profile after loading
added color to key apply and remove button
added minimum firmware version check

1.2.1 2023 02 21
added hid busy check

1.2.2 2023 03 01
fixed HID busy detection bug

1.3.0 2023 05 02
Fixed a firmware version parse bug
getting ready for public release
added firmware version compatibility check with upper and lower bound, both HID and file based.

1.3.5 2023 05 12
fixed a bug where it tries to load junk macOS files
added back COMMAND key 

1.4.0 2023 07 01
added _TIME_S read-only variable
Updated colour pickers to provide an appropriate initial colour and title for the dialog window. (PR#135)

1.4.1 2023 07 01
Fixed a crash when typing EMUK command too slowly

1.4.2 2023 09 12
added REM_BLOCK and REM_END

1.5.0 2023 09 18
added STRINGLN_BLOCK and STRINGLN_END
added STRING_BLOCK and STRING_END
adjust INJECT_MOD behaviour

1.5.1 2023 09 20
STRINGLN_BLOCK and STRING_BLOCK now preserves empty lines and white spaces

1.6.1 2023 10 10
automatically expands MOUSE_MOVE is value is more than 127
checks if duckypad is busy before trying to connect

1.6.2 2023 11 11
increased max profile to 64

1.6.3 2023 11 30
automatically splits STRING/STRINGLN commands if too long

1.6.4 2024 01 22
Fixed a bug where TRUE and FALSE is replaced with 1 and 0 inside STRING statements

2.0.0 2024 11 21
New for duckyPad Pro

2.0.1 2024 11 22
Fixed off-by-1 error in GOTO_PROFILE

2.0.2 2024 12 17
Fixed press-anykey-to-abort not working
Fixed text parsed as comments in STRING blocks

2.0.3 2024 12 19
Adjusted text visibility for macOS dark mode
Adjusted GOTO_PROFILE parsing order
Increased default USB MSC timeout
Adjusted macOS additional instruction warnings
updated linux "need sudo" text box

2.0.4 2024 12 26
Updated mac and linux unmount command

2.1.0 2025 01 06
Persistent global variables $_GV0 to $_GV15
Fixed variables name parsing bug

2.2.0
2025 01 17
Updated preprocessor with improved line numbering memory
Fixed a bug in preprocessing long STRINGLN commands

2.2.1
2025 03 11
fixed a bug where whitespace at end of KEYUP and KEYDOWN causes an syntax error

2.3.0
2025 03 20
Started working on unified configurator

3.0.0
Unified configurator public beta

3.1.0
Profile import/export
minor bug fixes

3.1.1
removes state.sps on edited profile

3.2.0
2025 06 14
Option for rotary encoder half-steps

3.2.1
2025 06 14
adjusted MSC timeout
added messagebox on MSC timeout

3.3.0
2025 06 27
Increased persistent global variables to 32
Now $_GV0 to $_GV31

3.4.0
2025 11 16
Added RTC reserved variables
Added print formatting reserved variables
Added Bitwise XOR support
    XOR is ^
    Power-of is now **
Added RTC Sync

4.0.0
2025 12 25
Supports DSVM2

4.0.1
2026 01 17
New HID command format

4.0.2
2026 01 28
Allows empty IF, WHILE, and FUN block
allows '\' in DEFINEs
chained boolops working
fixed SSL certificate not found error

4.0.3
2026 01 30
Dark mode detect
"""

THIS_VERSION_NUMBER = '4.0.3'

APP_CONFIG = AppConfig.from_env(os.environ)
UI_SCALE = APP_CONFIG.ui_scale
USB_MSC_MOUNTPOINT = APP_CONFIG.msc_mountpoint
USB_MSC_SECONDS_TO_WAIT = APP_CONFIG.msc_timeout_s

APP_STATE = AppState(
    device=DuckyPadDevice(),
    settings=duck_objs.dp_global_settings(),
    profiles=[],
    root_path='',
    # B4: what the last load left out on disk, and whether Save has told the user yet.
    skipped_on_load=load_notice.SkippedOnLoad(),
)

# Step 7.10: the main window, held once start_gui (main() and the UI test runners) has built it.
# Empty at import: the handlers below read the widgets through WINDOW.app when they run.
WINDOW = ui_app.AppSlot()

WELCOME_LINES = (
    '\n\n--------------------------',
    '\n\nWelcome to duckyPad Configurator!\n',
    'This window prints debug information.',
)

def prepare_app_data() -> None:
    """The app-data folders, then the console's welcome lines (step 7.10: was import time, same order)."""
    ensure_dir(app_save_path)
    ensure_dir(backup_path)
    ensure_dir(hid_dump_path)
    for line in WELCOME_LINES:
        console.info('%s', line)

def load_stdlib() -> None:
    """The stdlib file, its startup fetch (a network call) and its lines in ``APP_STATE`` (step 7.10: was import time)."""
    ds_stdlib.ensure_dpds_stdlib(ext_lib_path)
    # B20: the automatic fetch gives up after 5 s; "Fetch Latest" keeps 30 s.
    ds_stdlib.fetch_update(ext_lib_path, timeout_s=ds_stdlib.STARTUP_FETCH_TIMEOUT_S)
    APP_STATE.settings.stdlib_line_list = ds_stdlib.get_latest_stdlib_lines(ext_lib_path)

def ui_reset() -> None:
    """Before a load (Connect's ``ui_reset``): ``key_grid_flow.reset_ui``."""
    key_grid_flow.reset_ui(APP_STATE, key_grid_ports())

def msc_wait() -> ui_dialogs.MscWait:
    """What the MSC wait calls, built on every call from this module's current globals (like ``connect_ports``)."""
    app = WINDOW.app
    return ui_dialogs.MscWait(
        mountpoint=USB_MSC_MOUNTPOINT,
        timeout_s=USB_MSC_SECONDS_TO_WAIT,
        get_drive=hid_op.get_duckypad_drive,
        sw_reset=hid_op.duckypad_hid_sw_reset,
        status=app.dashboard.status.set,
        pump=app.root.update,
        sleep=time.sleep,
        clock=time.time,
    )


def put_duckypad_in_msc_mode_and_get_drive_path(dp_info_dict: DeviceInfo) -> str | None:
    """Connect's and Save's ``msc_drive``: ``ui_dialogs.msc_drive_path`` over this GUI's device layer and status line."""
    return ui_dialogs.msc_drive_path(dp_info_dict, msc_wait())


make_dp_info_str = ui_text.dp_info_str


def ask_user_to_select_a_duckypad(dp_info_list: Sequence[DeviceInfo]) -> int:
    """Connect's ``pick``: the device picker (``ui_dialogs.pick_duckypad``) over the main window."""
    return ui_dialogs.pick_duckypad(WINDOW.app.root, [make_dp_info_str(x) for x in dp_info_list], UI_SCALE)


def show_device_progress(text: str) -> None:
    """Progress callback for dump_sd and file sync: show text in the status line, then root.update()."""
    app = WINDOW.app
    ui_print(text, app.root, app.dashboard.status)

# select_root_folder's guard around selecting and showing the first profile (connect_flow;
# `except Exception` until step 7.6). TclError: a Tk widget call failed. LookupError, TypeError,
# ValueError: a profile or key the display code indexes or formats (rgb_to_hex) does not fit.
# Any other error is a bug and propagates.
CONNECT_GRID_ERRORS = (TclError, LookupError, TypeError, ValueError)


class TkDialogs:
    """``ui_ports.Dialogs`` over ``messagebox`` and ``filedialog``, looked up on every call."""

    def askyesno(self, title: str | None = None, message: str | None = None) -> bool:
        return messagebox.askyesno(title=title, message=message)

    def askokcancel(self, title: str | None = None, message: str | None = None) -> bool:
        return messagebox.askokcancel(title=title, message=message)

    def showinfo(self, title: str | None = None, message: str | None = None) -> object:
        return messagebox.showinfo(title=title, message=message)

    def showerror(self, title: str | None = None, message: str | None = None) -> object:
        return messagebox.showerror(title=title, message=message)

    def askdirectory(self) -> str:
        return filedialog.askdirectory()

    def showwarning(self, title: str | None = None, message: str | None = None) -> object:
        return messagebox.showwarning(title=title, message=message)

    def askopenfilename(self, title: str) -> str:
        return filedialog.askopenfilename(title=title)

    def askyesno_warning(self, title: str, message: str) -> bool:
        return messagebox.askyesno(title=title, message=message, icon=messagebox.WARNING, default=messagebox.NO)


def status_line() -> TkStatusLine:
    """The Dashboard's status line as a ``ui_ports.StatusLine``, built per call (``root.update`` looked up then)."""
    app = WINDOW.app
    return TkStatusLine(app.dashboard.status, app.root.update)


def grid_view() -> TkGridView:
    """Connect's and Save's ``ui_ports.GridView`` over this module's functions, built per call (like ``connect_ports``)."""
    return TkGridView(
        reset=ui_reset,
        refresh=update_profile_display,
        enable=enable_buttons,
        show_encoders=show_relf,
        hide_encoders=hide_relf,
        listbox=WINDOW.app.profiles.listbox,
    )


def connect_ports() -> ConnectPorts:
    """Connect's ports, built on every call from this module's current globals.

    Not at import: the status line and widgets exist only once ``start_gui`` has
    built the window, and the dialog and device names can be replaced after import.
    """
    return ConnectPorts(
        dialogs=TkDialogs(),
        status=status_line(),
        grid=grid_view(),
        deps=ConnectDeps(
            platform=sys.platform,
            scan=hid_op.scan_duckypads,
            pick=ask_user_to_select_a_duckypad,
            fw_compatible=dpp_is_fw_compatible,
            sync_rtc=duckypad_sync_rtc,
            sleep=time.sleep,
            msc_drive=put_duckypad_in_msc_mode_and_get_drive_path,
            dump_sd=dp20_dumpsd.dump_sd,
            progress=show_device_progress,
            hid_dump_path=hid_dump_path,
            backup_path=backup_path,
            open_mac_linux_instruction=open_mac_linux_instruction,
        ),
        grid_errors=CONNECT_GRID_ERRORS,
    )


def connect_button_click() -> None:
    """The Connect button: ``connect_flow.connect_button_click`` over ``APP_STATE`` and this GUI's ports."""
    connect_flow.connect_button_click(APP_STATE, connect_ports())


def save_ports() -> SavePorts:
    """Save's, import's and export's ports, built on every call like ``connect_ports``."""
    return SavePorts(
        dialogs=TkDialogs(),
        status=status_line(),
        grid=grid_view(),
        deps=SaveDeps(
            backup_path=backup_path,
            hid_dump_path=hid_dump_path,
            temp_dir_path=temp_dir_path,
            msc_drive=put_duckypad_in_msc_mode_and_get_drive_path,
            eject=hid_op.eject_drive,
            sw_reset=hid_op.duckypad_hid_sw_reset,
            plan_sync=file_sync.plan_sync,
            apply_sync=file_sync.apply_sync,
            refresh_hid_mirror=file_sync.refresh_hid_mirror,
            progress=show_device_progress,
            sleep=time.sleep,
            now=datetime.now,
        ),
    )


def fw_gate_ports() -> FwGatePorts:
    """The firmware gate's ports, built on every call (the firmware label exists once the window is built)."""
    app = WINDOW.app
    return FwGatePorts(
        dialogs=TkDialogs(),
        label=TkUpdateLabel(app.footer.fw_update_label),
        open_url=open_url_safe,
        app_update_click=app_update_click,
        fw_status=check_update.get_firmware_update_status,
        default_button_color=app.theme.default_button_color,
    )


def dpp_is_fw_compatible(dp_info_dict: DeviceInfo) -> bool:
    """Connect's firmware gate (``fw_gate``); ``connect_ports`` passes it as ``fw_compatible``."""
    return fw_gate.dpp_is_fw_compatible(fw_gate_ports(), dp_info_dict)


def clear_key_grid() -> None:
    """Remove's ``clear_keys``: ``key_grid_flow.clear_keys`` (blank key grid, plain relief)."""
    key_grid_flow.clear_keys(APP_STATE, key_grid_ports())


def profile_list_ports() -> ProfileListPorts:
    """The profile-list ports, built on every click like ``connect_ports`` (dialogs looked up now)."""
    profiles = WINDOW.app.profiles
    return ProfileListPorts(
        view=ui_profiles.TkProfileListView(profiles),
        dialogs=ui_profiles.TkProfileDialogs(profiles.frame, simpledialog.askstring, askcolor, messagebox.showinfo),
        refresh=update_profile_display,
        clear_keys=clear_key_grid,
    )


def script_editor_ports() -> ScriptEditorPorts:
    """The script editor's ports, built on every call like ``connect_ports`` (``messagebox`` looked up now)."""
    app = WINDOW.app
    return ScriptEditorPorts(
        view=ui_script_editor.TkScriptEditorView(app.script_editor, app.theme),
        profiles=ui_profiles.TkProfileListView(app.profiles),
        show_info=messagebox.showinfo,
        clock=time.time,
    )


def session_view() -> ui_key_grid.TkSession:
    """The edit controls a reset disables and a load enables, built per call over the built window."""
    app = WINDOW.app
    return ui_key_grid.TkSession(app.dashboard, app.profiles, app.transfer, app.key_config, app.key_grid.onboard.rotate)


def key_grid_ports() -> KeyGridPorts:
    """The key grid's ports, built on every call like ``connect_ports`` (``check_syntax`` looked up now)."""
    app = WINDOW.app
    return KeyGridPorts(
        grid=ui_key_grid.TkKeyGridView(app.key_grid),
        profiles=ui_key_grid.TkProfilePanel(app.profiles),
        keys=ui_key_grid.TkKeyPanel(app.key_config),
        scripts=ui_key_grid.TkScriptPanel(
            ui_script_editor.TkScriptEditorView(app.script_editor, app.theme), app.key_grid.hint, UI_SCALE
        ),
        session=session_view(),
        check_syntax=check_syntax,
        pump=app.root.update,
        scale=UI_SCALE,
        default_color=app.theme.default_button_color,
    )


def enable_buttons() -> None:
    """After a load (Connect's ``enable_buttons``): enable the edit controls (``ui_key_grid.TkSession``)."""
    session_view().enable_controls()

def profile_shift_up() -> None:
    """The ↑ button: ``profile_list_flow.shift_up``."""
    profile_list_flow.shift_up(APP_STATE, profile_list_ports())

def profile_shift_down() -> None:
    """The ↓ button: ``profile_list_flow.shift_down``."""
    profile_list_flow.shift_down(APP_STATE, profile_list_ports())

def update_profile_display() -> None:
    """Show the profile names and the selected profile: ``key_grid_flow.refresh_profile``."""
    key_grid_flow.refresh_profile(APP_STATE, key_grid_ports())

def update_key_button_appearances(profile_index: int | None) -> None:
    """Draw the key slots of a profile, or blank them for None: ``key_grid_flow.redraw_keys``."""
    key_grid_flow.redraw_keys(APP_STATE, key_grid_ports(), profile_index)

def dim_unused_keys_click() -> None:
    """The "Dim Unused Keys" box: ``profile_list_flow.set_dim_unused``."""
    profile_list_flow.set_dim_unused(APP_STATE, profile_list_ports())

def on_profile_lstbox_select(event: object) -> None:
    """A pick in the profile list: ``key_grid_flow.select_profile``."""
    del event
    key_grid_flow.select_profile(APP_STATE, key_grid_ports())

def bg_color_click(event: object) -> None:
    """A click on the background swatch: ``profile_list_flow.pick_bg_color``."""
    del event
    profile_list_flow.pick_bg_color(APP_STATE, profile_list_ports())

def kd_color_click(event: object) -> None:
    """A click on the key-down swatch: ``profile_list_flow.pick_kd_color``."""
    del event
    profile_list_flow.pick_kd_color(APP_STATE, profile_list_ports())

def profile_add_click() -> None:
    """The New button: ``profile_list_flow.add_profile``."""
    profile_list_flow.add_profile(APP_STATE, profile_list_ports())

def profile_remove_click() -> None:
    """The X button: ``profile_list_flow.remove_selected``."""
    profile_list_flow.remove_selected(APP_STATE, profile_list_ports())

def profile_dupe_click() -> None:
    """The Duplicate button: ``profile_list_flow.duplicate_selected``."""
    profile_list_flow.duplicate_selected(APP_STATE, profile_list_ports())

def profile_rename_click() -> None:
    """The Rename button: ``profile_list_flow.rename_selected``."""
    profile_list_flow.rename_selected(APP_STATE, profile_list_ports())

def save_click() -> None:
    """The Save button: ``save_flow.save_click`` over ``APP_STATE`` and this GUI's ports."""
    save_flow.save_click(APP_STATE, save_ports())

def backup_button_click():
    messagebox.showinfo("Backups", "All your backups are here!\n\nCopy back to SD card to restore")
    if 'darwin' in sys.platform:
        subprocess.Popen(["open", backup_path])
    elif 'linux' in sys.platform:
        subprocess.Popen(["xdg-open", backup_path])
    else:
        open_url_safe(backup_path)

def key_button_click_event(event):
    key_button_click(event.widget)

def key_button_click(button_widget: Label) -> None:
    """A click on a key slot: ``key_grid_flow.click_key`` for its index in the grid's slots."""
    key_grid_flow.click_key(APP_STATE, key_grid_ports(), WINDOW.app.key_grid.slots.index(button_widget))

def halfstep_checkbox_click() -> None:
    """Both half-step boxes: ``profile_list_flow.set_halfstep``."""
    profile_list_flow.set_halfstep(APP_STATE, profile_list_ports())

def kd_color_checkbox_click() -> None:
    """The "Custom Key-down Color" box: ``profile_list_flow.set_kd_color_enabled``."""
    profile_list_flow.set_kd_color_enabled(APP_STATE, profile_list_ports())

# ------------- Folder select -------------
def update_header_button_color(btn_widget: Button, setting_obj: duck_objs.dp_global_settings) -> None:
    """Mark the "Edit Headers" button when the user header has content (``repeat_func`` and the editor's close)."""
    ui_header_editor.color_header_button(btn_widget, setting_obj.user_header_line_list, WINDOW.app.theme, sys.platform)

def header_editor_deps() -> ui_header_editor.HeaderEditorDeps:
    """The header window's deps, built on every click like ``connect_ports`` (``check_syntax`` looked up now)."""
    return ui_header_editor.HeaderEditorDeps(
        dialogs=TkDialogs(),
        stdlib_path=ext_lib_path,
        open_folder=open_directory_in_file_browser,
        recheck_script=partial(check_syntax, force=True),
        theme=WINDOW.app.theme,
        scale=UI_SCALE,
    )

def edit_header_button_click(global_setting_obj: duck_objs.dp_global_settings) -> None:
    """The "Edit Headers" button (through its lambda): the modal header window, then the button's colour."""
    app = WINDOW.app
    ui_header_editor.open_header_editor(app.root, global_setting_obj, header_editor_deps())
    update_header_button_color(app.dashboard.edit_header_button, global_setting_obj)

# ------------- Key grid: encoders and Onboard Switches -------------
# Step 7.9e: built by ui_key_grid; the handlers are one-line wrappers over key_grid_flow.
def hide_relf() -> None:
    """A 2020: the "None on this duckyPad" frames instead of the encoder and expansion ones, its 15 slots (B13)."""
    key_grid = WINDOW.app.key_grid
    ui_key_grid.hide_encoders(key_grid.onboard)
    ui_key_grid.hide_expansion(key_grid.expansion)
    key_grid_flow.show_model(APP_STATE, key_grid_ports())

def show_relf() -> None:
    """A Pro or an unknown model: the encoder and expansion frames and every onboard slot (B13)."""
    key_grid = WINDOW.app.key_grid
    ui_key_grid.show_encoders(key_grid.onboard)
    ui_key_grid.show_expansion(key_grid.expansion)
    key_grid_flow.show_model(APP_STATE, key_grid_ports())

def rotate_keys_click() -> None:
    """The Rotate box: ``key_grid_flow.rotate``."""
    key_grid_flow.rotate(APP_STATE, key_grid_ports())

def button_drag_start(event: Any) -> None:
    """A slot's ``<B1-Motion>``: ``key_grid_flow.start_drag`` from that slot, to the pointer."""
    slot = WINDOW.app.key_grid.slots.index(event.widget)
    key_grid_flow.start_drag(APP_STATE, key_grid_ports(), slot, event.x_root, event.y_root)

def button_drag_release(event: object) -> None:
    """A slot's ``<ButtonRelease-1>``: ``key_grid_flow.release_drag``."""
    del event
    key_grid_flow.release_drag(APP_STATE, key_grid_ports())

def update_keylist_index() -> None:
    """Number the selected profile's keys by slot: ``key_grid_flow.renumber_keys``."""
    key_grid_flow.renumber_keys(APP_STATE, key_grid_ports())

def exp_page_plus_button_click() -> None:
    """The + button: ``key_grid_flow.next_page``."""
    key_grid_flow.next_page(APP_STATE, key_grid_ports())

def exp_page_minus_button_click() -> None:
    """The - button: ``key_grid_flow.previous_page``."""
    key_grid_flow.previous_page(APP_STATE, key_grid_ports())

# ------------- Key Config frame -------------
# Step 7.9d: built by ui_key_config; the handlers are one-line wrappers over key_config_flow.
def click_selected_key() -> None:
    """Click the selected key again (``key_config_flow``'s ``reselect_key``): redraws Key Config and Scripts."""
    key_button_click(selected_key_button())

def key_config_ports() -> KeyConfigPorts:
    """The key config's ports, built on every call like ``connect_ports`` (``askcolor`` looked up now)."""
    app = WINDOW.app
    return KeyConfigPorts(
        view=ui_key_config.TkKeyConfigView(app.key_config),
        profiles=ui_profiles.TkProfileListView(app.profiles),
        dialogs=ui_key_config.TkColorPicker(askcolor),
        redraw_keys=update_key_button_appearances,
        renumber_keys=update_keylist_index,
        reselect_key=click_selected_key,
    )

def keyname_textbox_modified_event(event: object) -> None:
    """The name box's ``<<Modified>>``: rename the key, then clear Tk's modified flag so the next edit fires again."""
    del event
    key_rename_click()
    WINDOW.app.key_config.name_box.edit_modified(False)

def key_rename_click() -> None:
    """The name box changed: ``key_config_flow.rename_key``."""
    key_config_flow.rename_key(APP_STATE, key_config_ports())

def key_remove_click() -> None:
    """The "Remove Key" button: ``key_config_flow.remove_key``."""
    key_config_flow.remove_key(APP_STATE, key_config_ports())

def selected_key_button() -> Label:
    """The slot widget of the selected key; callers check ``app_state.has_selected_key`` first (key_config_flow's guard)."""
    key = APP_STATE.selected_key
    if key is None:
        # Before step 7.5b, key_button_list[None] raised TypeError here.
        raise TypeError('no key is selected')
    return WINDOW.app.key_grid.slots[key]

def key_color_button_click(event: object) -> None:
    """A click on the key colour swatch: ``key_config_flow.pick_key_color``."""
    del event
    key_config_flow.pick_key_color(APP_STATE, key_config_ports())

def custom_key_color_click() -> None:
    """The "Custom Key Color" box: ``key_config_flow.set_custom_color``."""
    key_config_flow.set_custom_color(APP_STATE, key_config_ports())

def allow_abort_click() -> None:
    """The "Press Any Key to Abort" box: ``key_config_flow.set_allow_abort``."""
    key_config_flow.set_allow_abort(APP_STATE, key_config_ports())

def dont_repeat_click() -> None:
    """The "Disable Auto-Repeat" box: ``key_config_flow.set_dont_repeat``."""
    key_config_flow.set_dont_repeat(APP_STATE, key_config_ports())

# ------------- Scripts frame -------------
# Step 7.9c: built by ui_script_editor; the handlers are one-line wrappers over script_editor_flow.
def script_textbox_modified() -> None:
    """The script box changed: ``script_editor_flow.store_edit``."""
    script_editor_flow.store_edit(APP_STATE, script_editor_ports())

def script_textbox_event(event: object) -> None:
    """The box's ``<<Modified>>``: store the edit, then clear Tk's modified flag so the next edit fires again."""
    del event
    script_textbox_modified()
    WINDOW.app.script_editor.textbox.edit_modified(False)

def on_press_rb_click() -> None:
    """The On Press tab: ``script_editor_flow.show_press_script``."""
    script_editor_flow.show_press_script(APP_STATE, script_editor_ports())

def on_release_rb_click() -> None:
    """The On Release tab: ``script_editor_flow.show_release_script``."""
    script_editor_flow.show_release_script(APP_STATE, script_editor_ports())

def check_syntax(*, force: bool = False) -> None:
    """The live syntax check (``repeat_func``, a key click, the header window): ``script_editor_flow.check_syntax``."""
    script_editor_flow.check_syntax(APP_STATE, script_editor_ports(), force=force)

# ------------- Footer, Import and Export -------------
def show_app_update(label: Label, default_color: str) -> None:
    """The startup app-update check (a network call) and its label; ``build_footer`` calls it once, mid-build."""
    update_stats = check_update.get_pc_app_update_status(THIS_VERSION_NUMBER)
    label_text = ui_text.app_update_label(update_stats, THIS_VERSION_NUMBER, default_color)
    fw_gate.show_update_label(TkUpdateLabel(label), label_text, app_update_click)

def import_profile_click() -> None:
    """The Import button: ``save_flow.import_profile`` over ``APP_STATE`` and this GUI's ports."""
    save_flow.import_profile(APP_STATE, save_ports())

def ask_export_dir() -> str:
    """The export's folder dialog; '' when cancelled."""
    return filedialog.askdirectory(title='Export Location')

def export_profiles(selected_profiles: Sequence[int], zip_output_dir: str) -> None:
    """Save every profile to the temp folder, zip the selected ones into ``zip_output_dir``, offer to show them."""
    temp_dp = DuckyPadDevice()
    temp_dp.device_type = temp_dp.dp24
    if save_flow.save_profile_to_temp_dir(APP_STATE, save_ports(), temp_dp):
        profile_transfer.zip_profiles(APP_STATE.profiles, selected_profiles, zip_output_dir)
        if messagebox.askyesno("Info", "Export Complete!\n\nFeel Free to Share Them!\n\nSee the Files?"):
            open_directory_in_file_browser(zip_output_dir)

def export_profile_click() -> None:
    """The Export button: pick profiles and a folder (``ui_dialogs.pick_profiles_to_export``), then ``export_profiles``."""
    names = [cast('str', x.name) for x in APP_STATE.profiles]
    ui_dialogs.pick_profiles_to_export(WINDOW.app.root, names, UI_SCALE, ask_export_dir, export_profiles)

# ------------- What the frames call -------------
# Each record carries the GUI's same-named functions, so Tk's registered command names (and the
# UI snapshots) stay. The Edit Headers command stays a lambda: the snapshots record its name, '<lambda>'.
DASHBOARD_CALLBACKS = ui_dashboard.DashboardCallbacks(
    connect=connect_button_click,
    save=save_click,
    backups=backup_button_click,
    edit_header=lambda: edit_header_button_click(APP_STATE.settings),
)
PROFILES_CALLBACKS = ui_profiles.ProfilesCallbacks(
    select=on_profile_lstbox_select,
    shift_up=profile_shift_up,
    remove=profile_remove_click,
    shift_down=profile_shift_down,
    add=profile_add_click,
    duplicate=profile_dupe_click,
    rename=profile_rename_click,
    bg_color=bg_color_click,
    kd_color=kd_color_click,
    dim_unused=dim_unused_keys_click,
    halfstep=halfstep_checkbox_click,
    kd_checkbox=kd_color_checkbox_click,
)
KEY_GRID_CALLBACKS = ui_key_grid.KeyGridCallbacks(
    rotate=rotate_keys_click,
    click=key_button_click_event,
    drag_start=button_drag_start,
    drag_release=button_drag_release,
    page_minus=exp_page_minus_button_click,
    page_plus=exp_page_plus_button_click,
    open_dpp=open_dpp_page,
)
KEY_CONFIG_CALLBACKS = ui_key_config.KeyConfigCallbacks(
    name_modified=keyname_textbox_modified_event,
    remove=key_remove_click,
    custom_color=custom_key_color_click,
    allow_abort=allow_abort_click,
    dont_repeat=dont_repeat_click,
    color=key_color_button_click,
)
SCRIPT_EDITOR_CALLBACKS = ui_script_editor.ScriptEditorCallbacks(
    instructions=script_instruction_click,
    modified=script_textbox_event,
    press=on_press_rb_click,
    release=on_release_rb_click,
)
RESOURCE_LINKS = {
    'user_manual': open_duckypad_user_manual_url,
    'autoswitcher': open_profile_autoswitcher_url,
    'discord': open_discord_link,
    'troubleshooting': open_duckypad_troubleshooting_url,
    'tindie': open_tindie_store,
}
TRANSFER_CALLBACKS = ui_profiles.TransferCallbacks(import_profiles=import_profile_click, export_profiles=export_profile_click)

# ------------- Startup --------------------

def app_callbacks(theme: Theme) -> ui_app.AppCallbacks:
    """Every frame's callbacks; the update check draws its label with ``theme``'s default button colour."""
    return ui_app.AppCallbacks(
        dashboard=DASHBOARD_CALLBACKS,
        profiles=PROFILES_CALLBACKS,
        key_grid=KEY_GRID_CALLBACKS,
        key_config=KEY_CONFIG_CALLBACKS,
        script_editor=SCRIPT_EDITOR_CALLBACKS,
        show_app_update=partial(show_app_update, default_color=theme.default_button_color),
        resource_links=RESOURCE_LINKS,
        transfer=TRANSFER_CALLBACKS,
    )

def start_gui() -> ui_app.App:
    """Build the main window in the order import used to (step 7.10), hold it in ``WINDOW`` and return it.

    The dark-mode check, the app-data folders and welcome lines, the stdlib load
    (its fetch is a network call), the window (``ui_app.build_app``; the app-update
    check, another network call, runs inside it between the two update labels), then
    expansion module 1 and one ``root.update()``. ``main`` calls it, and so do the UI
    test runners.
    """
    # darkdetect.isDark() can return None (no dark-mode support), which means light.
    theme = Theme.detect(is_dark=bool(darkdetect.isDark()), platform=sys.platform)
    prepare_app_data()
    load_stdlib()
    spec = ui_app.WindowSpec(version=THIS_VERSION_NUMBER, scale=UI_SCALE, theme=theme)
    app = ui_app.build_app(Tk, spec, app_callbacks(theme))
    WINDOW.fill(app)
    # Module 1 (the old exp_page_update()); the flow's page buttons and profile pick call show_page themselves.
    key_grid_flow.show_page(APP_STATE, key_grid_ports())
    app.root.update()
    return app

def repeat_func() -> None:
    """The 500 ms timer: the live syntax check once the script box is idle, the header button's colour, re-arm."""
    if time.time() - APP_STATE.editor.last_edit >= 0.75:
        check_syntax()
    app = WINDOW.app
    update_header_button_color(app.dashboard.edit_header_button, APP_STATE.settings)
    app.root.after(500, repeat_func)

def main() -> None:
    """``python duckypad_config.py`` and both PyInstaller builds: build the window, arm the timer, run Tk."""
    root = start_gui().root
    root.after(500, repeat_func)
    root.mainloop()

# Step 7.10: importing this module builds nothing and opens no window; running it as a program does.
if __name__ == '__main__':
    main()
