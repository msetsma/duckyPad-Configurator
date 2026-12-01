import os
import sys
import time
import copy
import shutil
from datetime import datetime
import duck_objs
import check_update
import dsvm_make_bytecode
import file_sync
import compile_service
import connect_prompts
import connect_state
import device_backup
import load_notice
import profile_delete_confirm
import profile_store
import profile_transfer
import stale_key_files
from domain_errors import CompileError, DeviceBackupError, DeviceError, ProfileImportError, SaveError
from profile_store import SaveHooks, SaveTarget, clean_input
from script_text import is_blank_script
from dsvm_common import make_list_of_ds_line_obj_from_str_listing
from hid_common import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD, dp_type, duckypad_sync_rtc
from shared import (
    CHANNELS_PER_EXPANSION_MODULE,
    EXP_BUTTON_START,
    KEY_NAME_MAX_CHAR_PER_LINE,
    MAX_EXPANSION_MODULE_COUNT,
    MAX_PROFILE_NAME_LEN,
    MECH_OBSW_COUNT,
    ONBOARD_SPARE_GPIO_COUNT,
    app_save_path,
    app_update_click,
    backup_path,
    edit_header_button_name,
    ensure_dir,
    ext_lib_path,
    hid_dump_path,
    is_expansion_button,
    is_rotary_encoder_button,
    open_directory_in_file_browser,
    open_discord_link,
    open_dpp_page,
    open_duckypad_troubleshooting_url,
    open_duckypad_user_manual_url,
    open_mac_linux_instruction,
    open_profile_autoswitcher_url,
    open_tindie_store,
    open_url_safe,
    rgb_to_hex,
    script_instruction_click,
    temp_dir_path,
    ui_print,
    user_header_source_tag_NO_SPACE,
)
from tkinter import (
    DISABLED,
    END,
    FALSE,
    NORMAL,
    Button,
    Checkbutton,
    Frame,
    IntVar,
    Label,
    LabelFrame,
    Listbox,
    Menu,
    Radiobutton,
    StringVar,
    Text,
    Tk,
    Toplevel,
)
from tkinter import filedialog
from tkinter import simpledialog
from tkinter.colorchooser import askcolor
from tkinter import messagebox
import subprocess
import hid_op
import traceback
import dp20_dumpsd
from tkinter import font
import ds_stdlib
import darkdetect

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

THIS_DUCKYPAD = dp_type()

MIN_DUCKYPAD_PRO_FIRMWARE_VERSION = "3.0.0"
MAX_DUCKYPAD_PRO_FIRMWARE_VERSION = "3.10.0"
MIN_DUCKYPAD_2020_FIRMWARE_VERSION = "3.0.0"
MAX_DUCKYPAD_2020_FIRMWARE_VERSION = "3.10.0"

UI_SCALE = float(os.getenv("DUCKYPAD_UI_SCALE", default=1))
USB_MSC_MOUNTPOINT = os.getenv("DUCKYPAD_MS_MOUNTPOINT", default=None)
USB_MSC_SECONDS_TO_WAIT = int(os.getenv("DUCKYPAD_MS_TIMEOUT", default=20))

this_global_setting = duck_objs.dp_global_settings()

def scaled_size(size: int) -> int:
    return int(size * UI_SCALE)

color_blue_both_light_and_dark_mode = 'blue'
if darkdetect.isDark():
    color_blue_both_light_and_dark_mode = "skyblue1"

color_green_both_light_and_dark_mode = 'green'
if darkdetect.isDark():
    color_green_both_light_and_dark_mode = "palegreen"

text_color_both_light_and_dark_mode = 'black'
if darkdetect.isDark():
    text_color_both_light_and_dark_mode = "white"

ensure_dir(app_save_path)
ensure_dir(backup_path)
ensure_dir(hid_dump_path)

print("\n\n--------------------------")
print("\n\nWelcome to duckyPad Configurator!\n")
print("This window prints debug information.")

default_button_color = 'SystemButtonFace'
if 'linux' in sys.platform:
    default_button_color = 'grey'

MAIN_WINDOW_WIDTH = scaled_size(1070)
MAIN_WINDOW_HEIGHT = scaled_size(605)
PADDING = scaled_size(10)
HEIGHT_ROOT_FOLDER_LF = scaled_size(50)
INVALID_ROOT_FOLDER_STRING = "<---- Press to connect"
last_rgb = (238,130,238)

ds_stdlib.ensure_dpds_stdlib(ext_lib_path)
# B20: the automatic fetch gives up after 5 s; "Fetch Latest" keeps 30 s.
ds_stdlib.fetch_update(ext_lib_path, timeout_s=ds_stdlib.STARTUP_FETCH_TIMEOUT_S)
this_global_setting.stdlib_line_list = ds_stdlib.get_latest_stdlib_lines(ext_lib_path)

def get_monospace_font():
    platform = sys.platform
    if platform == "win32":
        family = "Consolas" 
    elif platform == "darwin":
        family = "Menlo"
    elif platform.startswith("linux"):
        family = "Monospace"
    else:
        family = "Courier"
    return (family, 10)

def reset_key_button_relief():
    for item in key_button_list:
        item.config(borderwidth=1, relief="solid")

def add_right_click_menu(text_widget):
    menu = Menu(text_widget, tearoff=0)

    # --- Standard Clipboard ---
    menu.add_command(label="Cut", command=lambda: text_widget.event_generate("<<Cut>>"))
    menu.add_command(label="Copy", command=lambda: text_widget.event_generate("<<Copy>>"))
    menu.add_command(label="Paste", command=lambda: text_widget.event_generate("<<Paste>>"))
    menu.add_command(label="Delete", command=lambda: text_widget.delete("sel.first", "sel.last"))
    menu.add_separator()

    # --- Undo / Redo ---
    menu.add_command(label="Undo", command=lambda: text_widget.event_generate("<<Undo>>"))
    menu.add_command(label="Redo", command=lambda: text_widget.event_generate("<<Redo>>"))
    menu.add_separator()
    
    # --- Selection ---
    menu.add_command(label="Select All", command=lambda: text_widget.event_generate("<<SelectAll>>"))

    def show_menu(event):
        # 1. Check if there is a selection (for Cut, Copy, Delete)
        try:
            text_widget.get("sel.first", "sel.last")
            selection_state = "normal"
        except Exception:
            selection_state = "disabled"

        # 2. Check if there is clipboard content (for Paste)
        try:
            text_widget.clipboard_get()
            paste_state = "normal"
        except Exception:
            paste_state = "disabled"

        # Update menu states
        menu.entryconfig("Cut", state=selection_state)
        menu.entryconfig("Copy", state=selection_state)
        menu.entryconfig("Delete", state=selection_state)
        menu.entryconfig("Paste", state=paste_state)
        
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    # Bindings for various platforms (Right Click)
    text_widget.bind("<Button-3>", show_menu)
    text_widget.bind("<Button-2>", show_menu) # macOS specific often
    text_widget.bind("<Control-Button-1>", show_menu)

def ui_reset():
    global selected_key
    profile_add_button.config(state=DISABLED)
    profile_remove_button.config(state=DISABLED)
    profile_rename_button.config(state=DISABLED)
    profile_up_button.config(state=DISABLED)
    profile_down_button.config(state=DISABLED)
    profile_dupe_button.config(state=DISABLED)
    save_button.config(state=DISABLED)
    keydown_color_checkbox.config(state=DISABLED)
    dim_unused_keys_checkbox.config(state=DISABLED)
    half_step_upper_checkbox.config(state=DISABLED)
    half_step_lower_checkbox.config(state=DISABLED)
    rotate_keys_checkbox.config(state=DISABLED)
    key_remove_button.config(state=DISABLED)
    key_name_textbox.config(state=DISABLED)
    reset_key_button_relief()
    update_key_button_appearances(None)
    key_name_textbox.delete('1.0', 'end')
    selected_key = None
    key_color_button.config(background=default_button_color)
    bg_color_button.config(background=default_button_color)
    kd_color_button.config(background=default_button_color)
    custom_key_color_checkbox.deselect()
    custom_key_color_checkbox.config(state=DISABLED)
    allow_abort_checkbox.config(state=DISABLED)
    dont_repeat_checkbox.config(state=DISABLED)
    script_textbox.delete(1.0, 'end')
    profile_lstbox.place_forget()
    check_syntax_label.config(text="", fg=color_green_both_light_and_dark_mode)
    profile_import_button.config(state=DISABLED)
    profile_export_button.config(state=DISABLED)
    # exp_page_plus_button.config(state=DISABLED)
    # exp_page_minus_button.config(state=DISABLED)
    root.update()

def fw_update_click(event, dp_info_dict):
    if dp_info_dict['dp_model'] == DP_MODEL_OG_DUCKYPAD:
        open_url_safe("https://dekunukem.github.io/duckyPad/firmware_updates_and_version_history.html")
    elif dp_info_dict['dp_model'] == DP_MODEL_DUCKYPAD_PRO:
        open_url_safe('https://dekunukem.github.io/duckyPad-Pro/doc/fw_update.html')

def print_fw_update_label(dp_info_dict):
    this_version = dp_info_dict["fw_version"]
    fw_result = check_update.get_firmware_update_status(dp_info_dict)
    if fw_result == 0:
        dp_fw_update_label.config(text=f'Firmware ({this_version}): Up to date', fg='black', bg=default_button_color)
        dp_fw_update_label.unbind("<Button-1>")
    elif fw_result == 1:
        dp_fw_update_label.config(text=f'Firmware ({this_version}): Update available! Click me!', fg='black', bg='orange', cursor="hand2")
        dp_fw_update_label.bind("<Button-1>", lambda event: fw_update_click(event, dp_info_dict))
    else:
        dp_fw_update_label.config(text='Firmware: Unknown', fg='black', bg=default_button_color)
        dp_fw_update_label.unbind("<Button-1>")
    return this_version

def select_root_folder(root_path=None, is_dir_for_dp24=None):
    global profile_list
    global dp_root_folder_path

    if root_path is None:
        root_path = filedialog.askdirectory()
    if len(root_path) <= 0:
        return False

    if is_dir_for_dp24 is None:
        is_dir_for_dp24 = messagebox.askyesno(message="Which duckyPad model was this backup made from?\n\nPress YES for duckyPad Pro (2024)\n\nPress NO for OG duckyPad (2020)")

    if THIS_DUCKYPAD.device_type == THIS_DUCKYPAD.unknown:
        if messagebox.askyesno(message="Which duckyPad are you planning to use this backup on?\n\nPress YES for duckyPad Pro (2024)\n\nPress NO for OG duckyPad (2020)"):
            THIS_DUCKYPAD.device_type = THIS_DUCKYPAD.dp24
            show_relf()
        else:
            THIS_DUCKYPAD.device_type = THIS_DUCKYPAD.dp20
            hide_relf()

    loaded = profile_store.load_tree(root_path, is_dir_for_dp24=is_dir_for_dp24)
    # B6: the target path changes only once the tree has loaded, so a failed
    # load during Connect leaves the previous target in place.
    dp_root_folder_path = root_path
    dp_root_folder_display.set("Selected: " + root_path)
    profile_list = loaded.profiles
    # B4 (fixed in data-loss pass): what the load left out stays on the device;
    # the first Save after this load says so once.
    skipped_on_load.loaded(loaded.report)
    # B16: an unreadable user_header.txt keeps the previous header.
    if loaded.user_header is not None:
        this_global_setting.user_header_line_list = loaded.user_header

    ui_reset()
    update_profile_display()
    enable_buttons()
    try:
        profile_lstbox.select_set(0)
        update_profile_display()
    except Exception as e:
        print("select_root_folder:", e)
    return True

def put_duckypad_in_msc_mode_and_get_drive_path(dp_info_dict):
    disk_label = None
    if USB_MSC_MOUNTPOINT:
        disk_label = USB_MSC_MOUNTPOINT
    else:
        hid_msg = dp_info_dict['hid_msg']
        disk_label = f'DP{hid_msg[6]}_{hid_msg[9]:02X}{hid_msg[10]:02X}'
    print("disk label should be", disk_label)
    duckypad_drive_path = hid_op.get_duckypad_drive(disk_label)
    # already mounted
    if duckypad_drive_path is not None:
        return duckypad_drive_path
    
    hid_op.duckypad_hid_sw_reset(dp_info_dict, reboot_into_usb_msc_mode=1)

    entry_time = time.time()
    while 1:
        duckypad_drive_path = hid_op.get_duckypad_drive(disk_label)
        if duckypad_drive_path is not None:
            break
        time_elapsed = time.time() - entry_time
        if time_elapsed > USB_MSC_SECONDS_TO_WAIT:
            break
        dp_root_folder_display.set(f"duckyPad detected! Waiting for storage... {int(USB_MSC_SECONDS_TO_WAIT - time_elapsed)}")
        root.update()
        time.sleep(0.5)
    dp_root_folder_display.set("")
    return duckypad_drive_path

def make_dp_info_str(dp_info_dict):
    dp_model_lookup = {DP_MODEL_OG_DUCKYPAD:"duckyPad(2020)", DP_MODEL_DUCKYPAD_PRO:"duckyPad Pro"}
    try:
        dp_model_str = dp_model_lookup[dp_info_dict['dp_model']]
    except:
        dp_model_str = "Unknown"
    return f" {dp_model_str:<18}{dp_info_dict['serial']:<12}{dp_info_dict['fw_version']}"

def ask_user_to_select_a_duckypad(dp_info_list):
    dp_select_window = Toplevel(root)
    dp_select_window.title("Select-a-duckyPad")
    dp_select_window.geometry(f"{scaled_size(360)}x{scaled_size(320)}")
    dp_select_window.resizable(width=FALSE, height=FALSE)
    dp_select_window.grab_set()
    dp_select_window.focus_set()

    dp_select_text_label = Label(master=dp_select_window, text="Multiple duckyPads detected!\nDouble click to select one")
    dp_select_text_label.place(x=scaled_size(90), y=scaled_size(10))

    dp_select_column_label = Label(master=dp_select_window, text=f"{'Model':<16}{'Serial':<10}Firmware", font='TkFixedFont')
    dp_select_column_label.place(x=scaled_size(50), y=scaled_size(50))
    selected_duckypad = IntVar()
    selected_duckypad.set(-1)

    def dp_select_button_click(wtf=None):
        this_selection = dp_select_listbox.curselection()
        if len(this_selection) == 0:
            return
        selected_duckypad.set(this_selection[0])
        dp_select_window.destroy()

    dp_select_var = StringVar(value=[make_dp_info_str(x) for x in dp_info_list])
    dp_select_listbox = Listbox(dp_select_window, listvariable=dp_select_var, height=16, exportselection=0, font='TkFixedFont', selectmode='single')
    dp_select_listbox.place(x=scaled_size(20), y=scaled_size(70), width=scaled_size(320), height=scaled_size(200))
    dp_select_listbox.bind('<Double-Button>', dp_select_button_click)

    dp_select_button = Button(dp_select_window, text="Select", command=dp_select_button_click)
    dp_select_button.place(x=scaled_size(20), y=scaled_size(280), width=scaled_size(320))

    root.wait_window(dp_select_window)
    return selected_duckypad.get()

FW_OK = 0
FW_TOO_LOW = 1
FW_TOO_HIGH = 2
FW_UNKNOWN = 3

def is_dp_fw_valid(dp_info_dict):
    current_fw_str = dp_info_dict["fw_version"]
    
    if dp_info_dict['dp_model'] == DP_MODEL_DUCKYPAD_PRO:
        min_fw = MIN_DUCKYPAD_PRO_FIRMWARE_VERSION
        max_fw = MAX_DUCKYPAD_PRO_FIRMWARE_VERSION
    elif dp_info_dict['dp_model'] == DP_MODEL_OG_DUCKYPAD:
        min_fw = MIN_DUCKYPAD_2020_FIRMWARE_VERSION
        max_fw = MAX_DUCKYPAD_2020_FIRMWARE_VERSION
    else:
        return FW_UNKNOWN
    
    if check_update.versiontuple(current_fw_str) < check_update.versiontuple(min_fw):
        if messagebox.askokcancel("Info", f"duckyPad firmware too old!\n\nCurrent: {current_fw_str}\nSupported: Between {min_fw} and {max_fw}.\n\nSee how to update it?"):
            fw_update_click(None, dp_info_dict)
        return FW_TOO_LOW
    if check_update.versiontuple(current_fw_str) > check_update.versiontuple(max_fw):
        if messagebox.askokcancel("Info", f"duckyPad firmware too new!\n\nCurrent: {current_fw_str}\nSupported: Between {min_fw} and {max_fw}.\n\nSee how to update this app?"):
            app_update_click(None)
        return FW_TOO_HIGH
    return FW_OK

def dpp_is_fw_compatible(dp_info_dict):
    print_fw_update_label(dp_info_dict)
    if is_dp_fw_valid(dp_info_dict) != FW_OK:
        return False
    return True

def show_device_progress(text: str) -> None:
    """Progress callback for dump_sd and file sync: show text in the status line, then root.update()."""
    ui_print(text, root, dp_root_folder_display)

def _restore_connection(previous: connect_state.ConnectionState) -> None:
    connect_state.apply_connection(THIS_DUCKYPAD, previous)
    dp_root_folder_display.set(previous.root_folder_display)
    if connect_state.rotary_panel_visible(previous.device_type):
        show_relf()
    else:
        hide_relf()


def connect_button_click() -> None:
    # B6 (fixed in data-loss pass): a Connect that loads no new tree (cancel,
    # no device, failed scan, firmware rejected, storage timeout, empty HID
    # response, exception) puts the previous target back, so Save does not use
    # the 2020 layout or a plain folder sync on the old tree. The root folder
    # path changes only when select_root_folder loads a tree.
    previous = connect_state.capture_connection(THIS_DUCKYPAD, dp_root_folder_display.get())
    connected = False
    try:
        connected = _connect_and_load()
    except DeviceError as e:
        # B9/B11 (step 5): a silent or failing device ends Connect with a dialog.
        messagebox.showerror('Connect failed', str(e))
    finally:
        if not connected:
            _restore_connection(previous)


def _scan_failed_fallback() -> bool:
    # B17 (fixed in step 2): every platform, Windows included, now gets a message.
    scan_failed_text = connect_prompts.scan_failed_text(sys.platform)
    if connect_prompts.scan_failed_asks_yes_no(sys.platform):
        box_result = messagebox.askyesno('Info', scan_failed_text)
        if box_result is True:
            open_mac_linux_instruction()
        elif box_result is False:
            return select_root_folder()
    elif messagebox.askokcancel('Info', scan_failed_text):
        return select_root_folder()
    return False


def _not_found_fallback() -> bool:
    if(messagebox.askokcancel("Info", "duckyPad not found!\n\n* Use Upper USB Port\n\n* Ensure not in Bluetooth Mode\n\n* Try Another Cable\n\n* Try an USB Hub\n\nClick OK to Select a Local Folder") == False):
        return False
    return select_root_folder()


def _pick_duckypad(all_dp_info_list: list[dict]) -> dict | None:
    if len(all_dp_info_list) == 1:
        return all_dp_info_list[0]
    selected_index = ask_user_to_select_a_duckypad(all_dp_info_list)
    if selected_index == -1:
        return None
    return all_dp_info_list[selected_index]


def _load_pro(user_selected_dp: dict) -> bool:
    show_relf()
    duckypad_drive_path = put_duckypad_in_msc_mode_and_get_drive_path(user_selected_dp)
    if duckypad_drive_path is None:
        messagebox.showinfo("Oops", "duckyPad didn't show up in time!\n\nTry pressing the connect button again.")
        return False
    if not select_root_folder(duckypad_drive_path, is_dir_for_dp24=True):
        return False
    THIS_DUCKYPAD.connection_type = THIS_DUCKYPAD.usbmsc
    return True


def _load_dp20(user_selected_dp: dict) -> bool:
    hide_relf()
    if dp20_dumpsd.dump_sd(user_selected_dp['hid_path'], hid_dump_path, backup_path, show_device_progress) is False:
        messagebox.showerror("Error", "Empty HID response!\n\nTry a different USB Port\nOr a USB Hub")
        return False
    if not select_root_folder(hid_dump_path, is_dir_for_dp24=False):
        return False
    THIS_DUCKYPAD.connection_type = THIS_DUCKYPAD.hidmsg
    return True


def _connect_and_load() -> bool:
    THIS_DUCKYPAD.device_type = THIS_DUCKYPAD.unknown
    THIS_DUCKYPAD.connection_type = THIS_DUCKYPAD.local_dir
    all_dp_info_list = hid_op.scan_duckypads()
    if all_dp_info_list is None:
        return _scan_failed_fallback()
    elif len(all_dp_info_list) == 0:
        return _not_found_fallback()
    user_selected_dp = _pick_duckypad(all_dp_info_list)
    if user_selected_dp is None:
        return False
    print("user selected:", user_selected_dp)
    if dpp_is_fw_compatible(user_selected_dp) is False:
        return False
    
    THIS_DUCKYPAD.device_type = user_selected_dp['dp_model']
    THIS_DUCKYPAD.info_dict = user_selected_dp
    ui_reset()

    duckypad_sync_rtc(user_selected_dp['hid_path'])
    time.sleep(0.1)

    if user_selected_dp['dp_model'] == DP_MODEL_DUCKYPAD_PRO:
        connected = _load_pro(user_selected_dp)
    elif user_selected_dp['dp_model'] == DP_MODEL_OG_DUCKYPAD:
        connected = _load_dp20(user_selected_dp)
    else:
        connected = False
    if connected:
        print(THIS_DUCKYPAD)
    return connected

def enable_buttons():
    profile_add_button.config(state=NORMAL)
    profile_remove_button.config(state=NORMAL)
    profile_rename_button.config(state=NORMAL)
    profile_up_button.config(state=NORMAL)
    profile_down_button.config(state=NORMAL)
    profile_dupe_button.config(state=NORMAL)
    save_button.config(state=NORMAL)
    backup_button.config(state=NORMAL)
    keydown_color_checkbox.config(state=NORMAL)
    dim_unused_keys_checkbox.config(state=NORMAL)
    half_step_upper_checkbox.config(state=NORMAL)
    half_step_lower_checkbox.config(state=NORMAL)
    rotate_keys_checkbox.config(state=NORMAL)
    key_remove_button.config(state=NORMAL)
    profile_import_button.config(state=NORMAL)
    profile_export_button.config(state=NORMAL)
    # exp_page_plus_button.config(state=NORMAL)
    # exp_page_minus_button.config(state=NORMAL)
    edit_header_button.config(state=NORMAL)

def profile_shift_up():
    global profile_list
    selection = profile_lstbox.curselection()
    if len(selection) <= 0 or selection[0] == 0:
        return
    source = selection[0]
    destination = selection[0] - 1
    profile_list[destination], profile_list[source] = profile_list[source], profile_list[destination]
    update_profile_display()
    profile_lstbox.selection_clear(0, len(profile_list))
    profile_lstbox.selection_set(destination)
    update_profile_display()

def profile_shift_down():
    global profile_list
    selection = profile_lstbox.curselection()
    if len(selection) <= 0 or selection[0] == len(profile_list) - 1:
        return
    source = selection[0]
    destination = selection[0] + 1
    profile_list[destination], profile_list[source] = profile_list[source], profile_list[destination]
    update_profile_display()
    profile_lstbox.selection_clear(0, len(profile_list))
    profile_lstbox.selection_set(destination)
    update_profile_display()

def adapt_color(rgb_tuple):
    if (rgb_tuple[0]*0.299 + rgb_tuple[1]*0.587 + rgb_tuple[2]*0.114) > 145:
        return "black"
    return 'white'

def update_profile_display():
    global selected_key
    profile_var.set([' '+x.name for x in profile_list]) # update profile listbox
    if len(profile_lstbox.curselection()) <= 0:
        return
    index = profile_lstbox.curselection()[0]
    bg_color_hex = rgb_to_hex(profile_list[index].bg_color)
    bg_color_button.config(background=bg_color_hex)
    profile_lstbox.place(x=scaled_size(32), y=scaled_size(5), width=scaled_size(182), height=scaled_size(270))

    if profile_list[index].kd_color is None:
        keydown_color_checkbox.deselect()
        kd_color_button.config(background=default_button_color)
    else:
        keydown_color_checkbox.select()
        kd_color_button.config(background=rgb_to_hex(profile_list[index].kd_color))

    if profile_list[index].dim_unused:
        dim_unused_keys_checkbox.select()
    else:
        dim_unused_keys_checkbox.deselect()

    if profile_list[index].is_landscape:
        rotate_keys_checkbox.select()
    else:
        rotate_keys_checkbox.deselect()

    if profile_list[index].is_upper_re_halfstep:
        half_step_upper_checkbox.select()
    else:
        half_step_upper_checkbox.deselect()

    if profile_list[index].is_lower_re_halfstep:
        half_step_lower_checkbox.select()
    else:
        half_step_lower_checkbox.deselect()

    update_key_button_appearances(index)
    reset_key_button_relief()
    key_name_textbox.delete('1.0', 'end')
    selected_key = None
    key_color_button.config(background=default_button_color)
    custom_key_color_checkbox.deselect()
    custom_key_color_checkbox.config(state=DISABLED)
    allow_abort_checkbox.config(state=DISABLED)
    dont_repeat_checkbox.config(state=DISABLED)
    script_textbox.delete(1.0, 'end')
    check_syntax_label.config(text="", fg=color_green_both_light_and_dark_mode)

def make_key_button_text_from_two_lines(line1, line2):
    if line1 is None:
        return ''
    if line2 is None or len(line2) == 0:
        return clean_input(line1, KEY_NAME_MAX_CHAR_PER_LINE, is_filename=False)
    return clean_input(line1, KEY_NAME_MAX_CHAR_PER_LINE, is_filename=False) + "\n" + clean_input(line2, KEY_NAME_MAX_CHAR_PER_LINE, is_filename=False)

def update_key_button_appearances(profile_index):
    if profile_index is None:
        place_obsw_buttons_portrait()
        for x in range(MECH_OBSW_COUNT):
            key_button_list[x].config(background=default_button_color, text='')
        return
    if profile_list[profile_index].is_landscape:
        place_obsw_buttons_landscape()
    else:
        place_obsw_buttons_portrait()
    for key_index, item in enumerate(profile_list[profile_index].keylist):
        if item is not None:
            this_color = None
            if item.color is not None:
                key_button_list[key_index].config(background=rgb_to_hex(item.color))
                this_color = item.color
            else:
                key_button_list[key_index].config(background=rgb_to_hex(profile_list[profile_index].bg_color))
                this_color = profile_list[profile_index].bg_color
            this_key_name = make_key_button_text_from_two_lines(item.name, item.name_line2)
            if is_rotary_encoder_button(key_index):
                this_key_name = item.name
            key_button_list[key_index].config(text=this_key_name, foreground=adapt_color(this_color))
        elif item is None and profile_list[profile_index].dim_unused is False:
            key_button_list[key_index].config(text='', background=rgb_to_hex(profile_list[profile_index].bg_color))
        elif item is None and profile_list[profile_index].dim_unused:
            key_button_list[key_index].config(background=default_button_color, text='')

def dim_unused_keys_click():
    global profile_list
    selection = profile_lstbox.curselection()
    if len(selection) <= 0:
        return
    profile_list[selection[0]].dim_unused = bool(dim_unused_keys_checkbox_var.get())
    update_profile_display()

def on_profile_lstbox_select(event):
    global current_selected_expansion_module
    current_selected_expansion_module = 0
    exp_page_update()
    scripts_lf.place_forget()
    empty_script_label.place(x=scaled_size(800), y=scaled_size(200))
    key_name_textbox.delete('1.0', 'end')
    key_name_textbox.config(state=DISABLED)
    update_profile_display()

def bg_color_click(event):
    global profile_list
    global last_rgb
    selection = profile_lstbox.curselection()
    if len(selection) <= 0:
        return
    result = askcolor(color=profile_list[selection[0]].bg_color, title="Background color for " + profile_list[selection[0]].name + " profile")[0]
    if result is None:
        return
    last_rgb = result
    profile_list[selection[0]].bg_color = result
    update_profile_display()

def kd_color_click(event):
    global profile_list
    selection = profile_lstbox.curselection()
    if len(selection) <= 0 or kd_color_var.get() == 0:
        return
    result = askcolor(color=profile_list[selection[0]].kd_color, title="Activation color for " + profile_list[selection[0]].name + " profile")[0]
    if result is None:
        return
    profile_list[selection[0]].kd_color = result
    update_profile_display()

def profile_add_click():
    global profile_list
    if len(profile_list) >= duck_objs.MAX_PROFILE_COUNT:
        return
    answer = simpledialog.askstring("Input", "New profile name?", parent=profiles_lf)
    if answer is None:
        return

    insert_point = len(profile_list)
    try:
        insert_point = profile_lstbox.curselection()[0] + 1
    except Exception as e:
        # print('insert:', e)
        pass

    answer = clean_input(answer, MAX_PROFILE_NAME_LEN)

    if len(answer) <= 0:# or answer in [x.name for x in profile_list]:
        return

    new_profile = duck_objs.dp_profile()
    new_profile.name = answer
    profile_list.insert(insert_point, new_profile)
    update_profile_display()
    profile_lstbox.selection_clear(0, len(profile_list))
    profile_lstbox.selection_set(insert_point)
    update_profile_display()

def profile_remove_click():
    global profile_list
    selection = profile_lstbox.curselection()
    if len(selection) <= 0:
        return
    profile_list.pop(selection[0])
    update_profile_display()
    profile_lstbox.selection_clear(0, len(profile_list))
    profile_lstbox.selection_set(selection[0])
    update_profile_display()
    if len(profile_list) <= 0 or len(profile_lstbox.curselection()) <= 0:
        update_key_button_appearances(None)
        reset_key_button_relief()

def profile_dupe_click():
    global profile_list
    selection = profile_lstbox.curselection()
    if len(selection) <= 0:
        return
    answer = simpledialog.askstring("Input", "New name?", parent=profiles_lf, initialvalue=profile_list[selection[0]].name)
    if answer is None:
        return
    answer = clean_input(answer, MAX_PROFILE_NAME_LEN)
    if len(answer) <= 0: # or answer in [x.name for x in profile_list]:
        return
    new_profile = copy.deepcopy(profile_list[selection[0]])
    new_profile.name = answer
    profile_list.insert(selection[0] + 1, new_profile)
    update_profile_display()
    profile_lstbox.selection_clear(0, len(profile_list))
    profile_lstbox.selection_set(selection[0] + 1)
    update_profile_display()

def profile_rename_click():
    global profile_list
    selection = profile_lstbox.curselection()
    if len(selection) <= 0:
        return
    answer = simpledialog.askstring("Input", "New name?", parent=profiles_lf, initialvalue=profile_list[selection[0]].name)
    if answer is None:
        return
    answer = clean_input(answer, MAX_PROFILE_NAME_LEN)
    if len(answer) <= 0 or answer in [x.name for x in profile_list]:
        return
    profile_list[selection[0]].name = answer
    update_profile_display()

def _show_save_status(message: str) -> None:
    dp_root_folder_display.set(message)
    root.update()

# The 50 ms pause after each profile folder is kept from the original save loop.
SAVE_HOOKS = SaveHooks(status=_show_save_status, after_mkdir=lambda: time.sleep(0.05))

def save_everything(save_path: str, dp_obj: dp_type) -> bool:
    try:
        compile_service.compile_all_scripts(profile_list, this_global_setting)
    except CompileError as e:
        messagebox.showerror('Error', str(e))
        return False
    dp_root_folder_display.set('Saving...')
    root.update()
    target = SaveTarget(save_path=save_path, device_type=dp_obj.device_type)
    try:
        profile_store.write_profile_tree(profile_list, this_global_setting, target, SAVE_HOOKS)
    except SaveError as e:
        messagebox.showerror('Error', str(e))
        dp_root_folder_display.set('Save FAILED!')
        return False
    return True

def make_backup_dir_name() -> str:
    return profile_store.make_backup_dir_name(THIS_DUCKYPAD.device_type, datetime.now().astimezone())

def show_skipped_notice_once() -> None:
    """B4: tell the user once per load which skipped items Save keeps on the device."""
    notice = skipped_on_load.take_notice()
    if notice:
        messagebox.showwarning(load_notice.NOTICE_TITLE, notice)

def confirm_profile_deletes(plan: file_sync.SyncPlan) -> bool:
    """Guardrail: ask before a sync deletes profile folders the device has; True when there are none."""
    changes = profile_delete_confirm.profile_changes(plan.ops, plan.model_root)
    if not changes.needs_confirm:
        return True
    target = profile_delete_confirm.target_name(THIS_DUCKYPAD)
    text = profile_delete_confirm.confirm_delete_text(changes, target)
    # No is the default button: Enter must not delete profiles.
    answer = messagebox.askyesno(profile_delete_confirm.CONFIRM_TITLE, text, icon=messagebox.WARNING, default=messagebox.NO)
    return bool(answer)

def ask_stale_key_files(plan: file_sync.SyncPlan, protected: frozenset[str]) -> frozenset[str]:
    """B4: ask whether to delete old key files the model would revive for a reassigned key; the paths to delete."""
    stale = stale_key_files.find_stale(protected, plan.device_root, plan.model_root)
    stale = tuple(item for item in stale if item.path not in skipped_on_load.kept)
    if not stale:
        return frozenset()
    paths = frozenset(item.path for item in stale)
    text = stale_key_files.stale_question_text(stale, profile_delete_confirm.target_name(THIS_DUCKYPAD))
    # No is the default button: Enter must not delete files.
    if messagebox.askyesno(stale_key_files.STALE_TITLE, text, icon=messagebox.WARNING, default=messagebox.NO):
        return paths
    skipped_on_load.keep(paths)
    return frozenset()

def back_up_device(plan: file_sync.SyncPlan) -> bool:
    """Guardrail: copy the device's current tree next to the new backup; False (after a dialog) when that fails."""
    dp_root_folder_display.set(device_backup.BACKUP_STATUS)
    root.update()
    target = profile_delete_confirm.target_name(THIS_DUCKYPAD)
    try:
        destination = device_backup.free_device_backup_path(plan.model_root)
        device_backup.back_up_device_tree(plan.device_root, destination, target)
    except DeviceBackupError as e:
        messagebox.showerror('Error', str(e))
        dp_root_folder_display.set('Save cancelled')
        return False
    return True

def save_click():
    this_backup_path = os.path.join(backup_path, make_backup_dir_name())
    if save_everything(this_backup_path, THIS_DUCKYPAD) is False:
        messagebox.showerror("Error", "Backup save failed")
        return
    show_skipped_notice_once()
    # B4: paths the load left out are never deleted by the sync.
    protected = skipped_on_load.report.protected_paths
    try:
        if os.path.isdir(dp_root_folder_path) is False:
            put_duckypad_in_msc_mode_and_get_drive_path(THIS_DUCKYPAD.info_dict)
        plan = file_sync.plan_sync(dp_root_folder_path, this_backup_path, protected)
        # No keeps the new backup and the edits in the app; nothing reaches the device.
        if not confirm_profile_deletes(plan):
            dp_root_folder_display.set('Save cancelled')
            return
        # B4: old key files of a reassigned key are deleted only when the user says Yes.
        deleting = ask_stale_key_files(plan, protected)
        if deleting:
            protected = stale_key_files.release(protected, deleting, plan.device_root)
            plan = file_sync.plan_sync(dp_root_folder_path, this_backup_path, protected)
        # Nothing reaches the device unless its current tree is copied to app data first.
        if not back_up_device(plan):
            return
        file_sync.apply_sync(plan, THIS_DUCKYPAD, show_device_progress)
        # The device now holds the model's version of any skipped file the sync
        # wrote over, so a later Save may delete it like any model file.
        skipped_on_load.synced(this_backup_path, deleting)
        if THIS_DUCKYPAD.connection_type == THIS_DUCKYPAD.usbmsc:
            dp_root_folder_display.set("Ejecting...")
            root.update()
            hid_op.eject_drive(dp_root_folder_path)
            hid_op.duckypad_hid_sw_reset(THIS_DUCKYPAD.info_dict)
        elif THIS_DUCKYPAD.connection_type == THIS_DUCKYPAD.hidmsg:
            hid_op.duckypad_hid_sw_reset(THIS_DUCKYPAD.info_dict)
            # The card keeps the protected paths, so the mirror keeps them too.
            file_sync.refresh_hid_mirror(hid_dump_path, this_backup_path, protected)
        dp_root_folder_display.set("Done!")
    except DeviceError as e:
        # B9 (step 5): the device rejected an op or stopped answering; the sync
        # stopped there, so no reboot and no HID mirror refresh.
        dp_root_folder_display.set('Save failed')
        messagebox.showerror('Save failed', str(e))
    except Exception as e:
        print('save_click:',e)
        print(str(traceback.format_exc()))
        messagebox.showinfo("save_click", str(e))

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

root = Tk()
root.title("duckyPad Configurator v" + THIS_VERSION_NUMBER)
root.geometry(str(MAIN_WINDOW_WIDTH) + "x" + str(MAIN_WINDOW_HEIGHT))
root.resizable(width=FALSE, height=FALSE)
profile_list = []
# B4: what the last load left out on disk, and whether Save has told the user yet.
skipped_on_load = load_notice.SkippedOnLoad()

on_press_release_rb_var = IntVar()
on_press_release_rb_var.set(0)

def get_correct_script_text(key_obj):
    if on_press_release_rb_var.get() == 1:
        return key_obj.script_on_release.lstrip(" \t").rstrip('\r\n')
    return key_obj.script.lstrip(" \t").rstrip('\r\n')

def key_button_click(button_widget):
    global last_rgb
    global selected_key
    if len(profile_lstbox.curselection()) <= 0:
        return
    key_name_textbox.config(state=NORMAL)
    profile_index = profile_lstbox.curselection()[0]
    selected_key = key_button_list.index(button_widget)
    reset_key_button_relief()
    this_borderwidth = scaled_size(7)
    if is_rotary_encoder_button(selected_key) or is_expansion_button(selected_key):
        this_borderwidth = scaled_size(5)
    button_widget.config(borderwidth=this_borderwidth, relief='sunken')
    key_name_textbox.delete('1.0', 'end')
    on_press_release_rb_var.set(0)
    thissss_key = profile_list[profile_index].keylist[selected_key]
    if thissss_key is not None:
        scripts_lf.place(x=scaled_size(750), y=scaled_size(50))
        empty_script_label.place_forget()
        this_key_name = make_key_button_text_from_two_lines(thissss_key.name, thissss_key.name_line2)
        key_name_textbox.insert(1.0, this_key_name)
        script_textbox.delete(1.0, 'end')
        # script_textbox.tag_remove("error", '1.0', 'end')
        script_text = get_correct_script_text(thissss_key)
        script_textbox.insert(1.0, script_text)
        if len(thissss_key.script_on_release) > 1:
            on_release_rb.configure(fg=color_green_both_light_and_dark_mode)
        else:
            on_release_rb.configure(fg=text_color_both_light_and_dark_mode)
    else:
        scripts_lf.place_forget()
        empty_script_label.place(x=scaled_size(800), y=scaled_size(200))
        key_color_button.config(background=default_button_color)
        custom_key_color_checkbox.deselect()
        custom_key_color_checkbox.config(state=DISABLED)
        allow_abort_checkbox.config(state=DISABLED)
        dont_repeat_checkbox.config(state=DISABLED)
        script_textbox.delete(1.0, 'end')
        return

    custom_key_color_checkbox.config(state=NORMAL)
    allow_abort_checkbox.config(state=NORMAL)
    dont_repeat_checkbox.config(state=NORMAL)
    if thissss_key.color is None:
        custom_key_color_checkbox.deselect()
        key_color_button.config(background=default_button_color)
    else:
        custom_key_color_checkbox.select()
        last_rgb = thissss_key.color
        key_color_button.config(background=rgb_to_hex(thissss_key.color))

    if thissss_key.allow_abort:
        allow_abort_checkbox.select()
    else:
        allow_abort_checkbox.deselect()

    if thissss_key.dont_repeat:
        dont_repeat_checkbox.select()
    else:
        dont_repeat_checkbox.deselect()
    check_syntax()

is_halfstep_warning_shown = False
def halfstep_checkbox_click():
    global is_halfstep_warning_shown
    if is_halfstep_warning_shown is False:
        messagebox.showinfo("howdy!", "This doubles the rotary encoder's sensitivity.\n\nOnly for SMOOTH encoders!\n\nLeave unchecked if unsure.")
        is_halfstep_warning_shown = True
    if len(profile_lstbox.curselection()) <= 0:
        return
    profile_index = profile_lstbox.curselection()[0]
    profile_list[profile_index].is_upper_re_halfstep = bool(half_step_upper_checkbox_var.get())
    profile_list[profile_index].is_lower_re_halfstep = bool(half_step_lower_checkbox_var.get())

# ------------- Folder select -------------
dp_root_folder_display = StringVar()
dp_root_folder_path= ''
dp_root_folder_display.set(INVALID_ROOT_FOLDER_STRING)

root_folder_lf = LabelFrame(root, text="Dashboard", width=scaled_size(1050), height=HEIGHT_ROOT_FOLDER_LF)
root_folder_lf.place(x=PADDING, y=0)
root.update()

root_folder_select_button = Button(root_folder_lf, text="Connect", command=connect_button_click)
root_folder_select_button.place(x=scaled_size(5), y=0, width=scaled_size(75), height=scaled_size(25))

root_folder_path_label = Label(master=root_folder_lf, textvariable=dp_root_folder_display, foreground=color_blue_both_light_and_dark_mode)
root_folder_path_label.place(x=scaled_size(90), y=0)

save_button = Button(root_folder_lf, text="Save", command=save_click, state=DISABLED)
save_button.place(x=scaled_size(630+170), y=0, width=scaled_size(65), height=scaled_size(25))

backup_button = Button(root_folder_lf, text="Backups", command=backup_button_click)
backup_button.place(x=scaled_size(700+170), y=0, width=scaled_size(65), height=scaled_size(25))

def update_header_button_color(btn_widget, setting_obj):
    has_content = False
    if setting_obj.user_header_line_list:
        has_content = any(line.strip() for line in setting_obj.user_header_line_list)

    if has_content:
        if sys.platform == 'darwin':
            btn_widget.configure(highlightbackground=color_green_both_light_and_dark_mode)
        else:
            btn_widget.configure(fg=color_green_both_light_and_dark_mode)
    else:
        if sys.platform == 'darwin':
            btn_widget.configure(highlightbackground=default_button_color)
        else:
            btn_widget.configure(fg='black')

def stdlib_fetch_click():
    fetch_result = ds_stdlib.fetch_update(ext_lib_path, force_fetch=True)
    result_string = f"Fetch result: {fetch_result.name}\n\nSee fetched file?"
    this_global_setting.stdlib_line_list = ds_stdlib.get_latest_stdlib_lines(ext_lib_path)
    if messagebox.askyesno("Info", result_string):
        open_directory_in_file_browser(ext_lib_path)

def edit_header_button_click(global_setting_obj):
    header_edit_window = Toplevel(root)
    header_edit_window.title(edit_header_button_name)

    header_edit_window.geometry(f"{scaled_size(640)}x{scaled_size(600)}") 
    
    # pack the StdLib frame at the BOTTOM first, so it's always visible.
    stdlib_frame = LabelFrame(header_edit_window, text="duckyPad Standard Library")
    stdlib_frame.pack(side="bottom", fill="x", padx=10, pady=(0, 10))

    # pack the User Header frame to fill the REST of the space.
    user_header_frame = LabelFrame(header_edit_window, text="User Header")
    user_header_frame.pack(side="top", fill="both", expand=True, padx=10, pady=10)

    # --- 2. Populate "duckyPad Standard Library" Frame ---
    stdlib_info_label = Label(
        stdlib_frame,
        text="duckyPad STDLIB contains many handy helper functions.\nTo include, add \"USE_STDLIB\" to your script.\nClick \"Docs\" button to learn more.  Updates checked daily.",
        justify="center"
    )
    stdlib_info_label.pack(side="top", pady=(5, 5))

    # Container for buttons to ensure they are next to each other
    stdlib_btn_container = Frame(stdlib_frame)
    stdlib_btn_container.pack(side="bottom", fill="x", padx=5, pady=5)

    btn_stdlib_docs = Button(stdlib_btn_container, text="StdLib Docs", command=ds_stdlib.open_stdlib_doc_url)
    btn_stdlib_docs.pack(side="left", fill="x", expand=True, padx=(0, 2))

    btn_fetch_latest = Button(stdlib_btn_container, text="Fetch Latest", command=stdlib_fetch_click)
    btn_fetch_latest.pack(side="right", fill="x", expand=True, padx=(2, 0))

    # --- 3. Populate "User Header" Frame (Existing UI Elements) ---
    
    top_label = Label(
        user_header_frame, 
        text=f"To include this header, add  \"{user_header_source_tag_NO_SPACE}\"  to your script.",
        justify="center",
    )
    top_label.pack(side="top", pady=(0, 0))

    save_btn = Button(
        user_header_frame, 
        text="Save & Close", 
        command=lambda: [check_user_header_syntax(), header_edit_window.destroy(), check_syntax(force=True)]
    )
    save_btn.pack(side="bottom", fill="x", padx=10, pady=(0, 10))

    bottom_label = Label(
        user_header_frame, 
        text="Initializing...", # Placeholder
        justify="center"
    )
    bottom_label.pack(side="bottom", pady=(5, 10))

    script_box_font = get_monospace_font()
    char_width = font.Font(font=script_box_font).measure("0")
    header_script_textbox = Text(user_header_frame, relief='solid', font=script_box_font, borderwidth=1, padx=2, pady=2, spacing3=5, wrap="word", undo=True)
    header_script_textbox.configure(font=script_box_font, tabs=(char_width * 2))
    header_script_textbox.pack(side="top", fill="both", expand=True, padx=10)
    add_right_click_menu(header_script_textbox)
    header_script_textbox.tag_config("error_highlight", background="yellow")

    # --- 4. Logic & Bindings (Unchanged, just layout updates) ---

    # Preload the existing content
    if global_setting_obj.user_header_line_list:
        # Join the list of lines into a single string with newlines
        initial_content = "\n".join(global_setting_obj.user_header_line_list)
        header_script_textbox.insert("1.0", initial_content)

    def check_user_header_syntax():
        if not header_script_textbox.winfo_exists():
            return
        
        header_script_textbox.tag_remove("error_highlight", "1.0", "end")

        program_listing = header_script_textbox.get("1.0", "end-1c").replace("\r", "").split("\n")
        global_setting_obj.user_header_line_list = program_listing
        # import_str_dict = {user_header_source_tag_NO_SPACE: program_listing}
        # print(import_str_dict)
        # exit()
        ds_line_obj_list = make_list_of_ds_line_obj_from_str_listing(program_listing, source_fn=user_header_source_tag_NO_SPACE)
        comp_result = dsvm_make_bytecode.make_dsb_no_exception(ds_line_obj_list, remove_unused_func=False)
        
        if comp_result.is_success:
            bottom_label.config(text="Code seems OK...", fg=color_green_both_light_and_dark_mode)
        else:
            bottom_label.config(text=comp_result.error_comment, fg="red")
            line_no = comp_result.error_line_number_starting_from_1
            line_no = abs(line_no)
            start_index = f"{line_no}.0"
            end_index = f"{line_no + 1}.0" # +1 to highlight the whole line
            header_script_textbox.tag_add("error_highlight", start_index, end_index)

    def save_and_close(event=None):
        check_user_header_syntax()
        header_edit_window.destroy()
        check_syntax(force=True)

    def schedule_syntax_check(event=None):
        if hasattr(header_script_textbox, '_syntax_timer'):
            header_edit_window.after_cancel(header_script_textbox._syntax_timer)
        header_script_textbox._syntax_timer = header_edit_window.after(500, check_user_header_syntax)

    header_script_textbox.bind("<KeyRelease>", schedule_syntax_check)
    header_script_textbox.bind("<<Paste>>", schedule_syntax_check)
    header_script_textbox.bind("<<Cut>>", schedule_syntax_check)
    header_script_textbox.bind("<<Undo>>", schedule_syntax_check)
    header_script_textbox.bind("<<Redo>>", schedule_syntax_check)
    header_edit_window.bind("<Escape>", save_and_close)
    save_btn.config(command=save_and_close)

    # Run the check immediately on window open
    check_user_header_syntax()
    header_edit_window.grab_set()
    header_script_textbox.focus_set()

    root.wait_window(header_edit_window)
    update_header_button_color(edit_header_button, global_setting_obj)

edit_header_button = Button(root_folder_lf, text=edit_header_button_name, command=lambda: edit_header_button_click(this_global_setting), state=DISABLED)
edit_header_button.place(x=scaled_size(770+170), y=0, width=scaled_size(100), height=scaled_size(25))

# ------------- Profiles frame -------------

profile_var = StringVar()
profiles_lf = LabelFrame(root, text="Profiles", width=scaled_size(260), height=scaled_size(473))
profiles_lf.place(x=PADDING, y=HEIGHT_ROOT_FOLDER_LF)
root.update()

profile_lstbox = Listbox(profiles_lf, listvariable=profile_var, height=16, exportselection=0) #, selectmode='single'?
profile_lstbox.place(x=scaled_size(32), y=scaled_size(5), width=scaled_size(182), height=scaled_size(270))
profile_lstbox.bind('<<ListboxSelect>>', on_profile_lstbox_select)

profile_up_button = Button(profiles_lf, text="↑", command=profile_shift_up, state=DISABLED)
profile_up_button.place(x=scaled_size(5), y=scaled_size(60), width=scaled_size(20), height=scaled_size(40))

profile_remove_button = Button(profiles_lf, text="X", command=profile_remove_click, state=DISABLED)
profile_remove_button.place(x=scaled_size(5), y=scaled_size(110), width=scaled_size(20), height=scaled_size(40))

profile_down_button = Button(profiles_lf, text="↓", command=profile_shift_down, state=DISABLED)
profile_down_button.place(x=scaled_size(5), y=scaled_size(160), width=scaled_size(20), height=scaled_size(40))

BUTTON_WIDTH = int(profiles_lf.winfo_width() / 2.5)
BUTTON_HEIGHT = scaled_size(25)
BUTTON_Y_POS = scaled_size(285)

profile_add_button = Button(profiles_lf, text="New", command=profile_add_click, state=DISABLED)
profile_add_button.place(x=PADDING*2, y=BUTTON_Y_POS, width=BUTTON_WIDTH, height=BUTTON_HEIGHT)

profile_dupe_button = Button(profiles_lf, text="Duplicate", command=profile_dupe_click, state=DISABLED)
profile_dupe_button.place(x=PADDING * 2.5 + BUTTON_WIDTH, y=BUTTON_Y_POS, width=BUTTON_WIDTH, height=BUTTON_HEIGHT)

profile_rename_button = Button(profiles_lf, text="Rename", command=profile_rename_click, state=DISABLED)
profile_rename_button.place(x=PADDING * 2.5 + BUTTON_WIDTH + scaled_size(34), y=BUTTON_Y_POS + BUTTON_HEIGHT + int(PADDING/2), width=scaled_size(70), height=BUTTON_HEIGHT)

bg_color_label = Label(master=profiles_lf, text="Background Color:")
bg_color_label.place(x=scaled_size(40), y=scaled_size(350))

bg_color_button = Label(master=profiles_lf, borderwidth=1, relief="solid")
bg_color_button.place(x=scaled_size(160), y=scaled_size(350), width=scaled_size(60), height=scaled_size(20))
bg_color_button.bind("<Button-1>", bg_color_click)

kd_color_button = Label(master=profiles_lf, borderwidth=1, relief="solid")
kd_color_button.place(x=scaled_size(160), y=scaled_size(380), width=scaled_size(60), height=scaled_size(20))
kd_color_button.bind("<Button-1>", kd_color_click)

dim_unused_keys_checkbox_var = IntVar()
dim_unused_keys_checkbox = Checkbutton(profiles_lf, text="Dim Unused Keys", variable=dim_unused_keys_checkbox_var, command=dim_unused_keys_click, state=DISABLED)
dim_unused_keys_checkbox.place(x=scaled_size(20), y=scaled_size(425))

halfstep_label = Label(master=profiles_lf, text="Increase RE Sensitivity:")
halfstep_label.place(x=scaled_size(40), y=scaled_size(405))

half_step_upper_checkbox_var = IntVar()
half_step_upper_checkbox = Checkbutton(profiles_lf, text="Upper", variable=half_step_upper_checkbox_var, command=halfstep_checkbox_click, state=DISABLED)
half_step_upper_checkbox.place(x=scaled_size(170), y=scaled_size(405))

half_step_lower_checkbox_var = IntVar()
half_step_lower_checkbox = Checkbutton(profiles_lf, text="Lower", variable=half_step_lower_checkbox_var, command=halfstep_checkbox_click, state=DISABLED)
half_step_lower_checkbox.place(x=scaled_size(170), y=scaled_size(425))

def kd_color_checkbox_click():
    global profile_list
    selection = profile_lstbox.curselection()
    if len(selection) <= 0:
        return
    if kd_color_var.get():
        profile_list[selection[0]].kd_color = last_rgb
    else:
        profile_list[selection[0]].kd_color = None
    update_profile_display()

kd_color_var = IntVar()
keydown_color_checkbox = Checkbutton(profiles_lf, text="Custom Key-down\nColor", variable=kd_color_var, command=kd_color_checkbox_click, state=DISABLED, anchor='w', justify='left')
keydown_color_checkbox.place(x=scaled_size(20), y=scaled_size(370))

# ------------- RE frame -----------------
re_lf = LabelFrame(root, text="Rotary Encoders", width=scaled_size(150), height=scaled_size(205))
re_tease_lf = LabelFrame(root, text="Rotary Encoders", width=scaled_size(150), height=scaled_size(205))
key_instruction_label = Label(master=re_tease_lf, text="None on this duckyPad :(")
key_instruction_label.place(x=scaled_size(2), y=scaled_size(60))

script_instruction = Label(master=re_tease_lf, text="Check out duckyPad Pro", fg=color_blue_both_light_and_dark_mode, cursor="hand2")
script_instruction.place(x=scaled_size(5), y=scaled_size(80))
script_instruction.bind("<Button-1>", open_dpp_page)

def hide_relf():
    re_tease_lf.place(x=scaled_size(590), y=scaled_size(50))
    re_lf.place_forget()

def show_relf():
    re_lf.place(x=scaled_size(590), y=scaled_size(50))
    re_tease_lf.place_forget()

show_relf()
root.update()
RE_BUTTON_WIDTH = scaled_size(80)
RE_BUTTON_HEIGHT = scaled_size(25)
# ------------- Keys frame -------------
selected_key = None

keys_lf = LabelFrame(root, text="Onboard Switches", width=scaled_size(300), height=scaled_size(330))
keys_lf.place(x=profiles_lf.winfo_x() + profiles_lf.winfo_width() + PADDING, y=profiles_lf.winfo_y())
root.update()

def rotate_keys_click():
    global profile_list
    selection = profile_lstbox.curselection()
    if len(selection) <= 0:
        return
    profile_list[selection[0]].is_landscape = bool(is_in_landscape_var.get())
    update_key_button_appearances(selection[0])
    if(is_key_selected()):
        key_button_click(key_button_list[selected_key])

is_in_landscape_var = IntVar()
rotate_keys_checkbox = Checkbutton(keys_lf, text="Rotate", variable=is_in_landscape_var, command=rotate_keys_click, state=DISABLED)
rotate_keys_checkbox.place(x=scaled_size(10), y=scaled_size(0))

key_instruction_label = Label(master=keys_lf, text="Click to edit, drag to rearrange")
key_instruction_label.place(x=scaled_size(100), y=scaled_size(0))
root.update()

def search_button(rootx, rooty):
    for index, item in enumerate(key_button_list):
        xstart = item.winfo_rootx()
        xend = item.winfo_rootx() + item.winfo_width()
        ystart = item.winfo_rooty()
        yend = item.winfo_rooty() + item.winfo_height()
        if xstart < rootx < xend and ystart < rooty < yend:
            return index
    return None

drag_source_button_index = None
drag_destination_button_index = None
def button_drag_start(event):
    global drag_source_button_index
    global drag_destination_button_index
    if len(profile_lstbox.curselection()) <= 0:
        return
    profile_index = profile_lstbox.curselection()[0]
    drag_source_button_index = key_button_list.index(event.widget)
    # if empty button
    if profile_list[profile_index].keylist[drag_source_button_index] is None:
        drag_source_button_index = None
        drag_destination_button_index = None
        return
    drag_destination_button_index = search_button(event.x_root, event.y_root)
    if drag_source_button_index == drag_destination_button_index:
        drag_source_button_index = None
        drag_destination_button_index = None
        return
    reset_key_button_relief()
    event.widget.config(borderwidth=7, relief='sunken')

    if drag_source_button_index is not None and drag_destination_button_index is not None and drag_destination_button_index != drag_source_button_index:
        move_here_text = "move\nhere"
        if is_rotary_encoder_button(drag_destination_button_index) or is_expansion_button(drag_destination_button_index):
            move_here_text = "move"
        key_button_list[drag_destination_button_index].config(text=move_here_text, background='white', foreground='black', borderwidth=4)
    else:
        update_key_button_appearances(profile_index)

def update_keylist_index():
    if len(profile_lstbox.curselection()) <= 0:
        return
    profile_index = profile_lstbox.curselection()[0]
    for index, item in enumerate(profile_list[profile_index].keylist):
        if item is not None:
            item.index = index + 1

def button_drag_release(event):
    global drag_source_button_index
    global drag_destination_button_index
    if len(profile_lstbox.curselection()) <= 0:
        return
    if drag_source_button_index == drag_destination_button_index:
        return
    # print('source:', drag_source_button_index)
    # print('destination:', drag_destination_button_index)
    # print('------')
    profile_index = profile_lstbox.curselection()[0]
    update_key_button_appearances(profile_index)
    reset_key_button_relief()
    if drag_source_button_index is not None and drag_destination_button_index is not None:
        profile_list[profile_index].keylist[drag_destination_button_index], profile_list[profile_index].keylist[drag_source_button_index] = profile_list[profile_index].keylist[drag_source_button_index], profile_list[profile_index].keylist[drag_destination_button_index]
        update_profile_display()
        update_keylist_index()
    if drag_source_button_index is not None and drag_destination_button_index is None:
        key_button_click(key_button_list[drag_source_button_index])
    if drag_destination_button_index is not None:
        key_button_click(key_button_list[drag_destination_button_index])
    drag_source_button_index = None
    drag_destination_button_index = None

KEY_BUTTON_HEADROOM = scaled_size(20)
KEY_BUTTON_WIDTH = scaled_size(60)
KEY_BUTTON_HEIGHT = scaled_size(50)
KEY_BUTTON_GAP = 12
COL_GAP = 6

key_button_xy_list = [
# ROW 0
(KEY_BUTTON_GAP,KEY_BUTTON_HEADROOM+COL_GAP),
(KEY_BUTTON_GAP*2+KEY_BUTTON_WIDTH,KEY_BUTTON_HEADROOM+COL_GAP),
(KEY_BUTTON_GAP*3+KEY_BUTTON_WIDTH*2,KEY_BUTTON_HEADROOM+COL_GAP),
(KEY_BUTTON_GAP*4+KEY_BUTTON_WIDTH*3,KEY_BUTTON_HEADROOM+COL_GAP),
# ROW 1
(KEY_BUTTON_GAP,KEY_BUTTON_HEADROOM+COL_GAP*2+KEY_BUTTON_HEIGHT),
(KEY_BUTTON_GAP*2+KEY_BUTTON_WIDTH,KEY_BUTTON_HEADROOM+COL_GAP*2+KEY_BUTTON_HEIGHT),
(KEY_BUTTON_GAP*3+KEY_BUTTON_WIDTH*2,KEY_BUTTON_HEADROOM+COL_GAP*2+KEY_BUTTON_HEIGHT),
(KEY_BUTTON_GAP*4+KEY_BUTTON_WIDTH*3,KEY_BUTTON_HEADROOM+COL_GAP*2+KEY_BUTTON_HEIGHT),
# ROW 2
(KEY_BUTTON_GAP,KEY_BUTTON_HEADROOM+COL_GAP*3+KEY_BUTTON_HEIGHT*2),
(KEY_BUTTON_GAP*2+KEY_BUTTON_WIDTH,KEY_BUTTON_HEADROOM+COL_GAP*3+KEY_BUTTON_HEIGHT*2),
(KEY_BUTTON_GAP*3+KEY_BUTTON_WIDTH*2,KEY_BUTTON_HEADROOM+COL_GAP*3+KEY_BUTTON_HEIGHT*2),
(KEY_BUTTON_GAP*4+KEY_BUTTON_WIDTH*3,KEY_BUTTON_HEADROOM+COL_GAP*3+KEY_BUTTON_HEIGHT*2),
# ROW 3
(KEY_BUTTON_GAP,KEY_BUTTON_HEADROOM+COL_GAP*4+KEY_BUTTON_HEIGHT*3),
(KEY_BUTTON_GAP*2+KEY_BUTTON_WIDTH,KEY_BUTTON_HEADROOM+COL_GAP*4+KEY_BUTTON_HEIGHT*3),
(KEY_BUTTON_GAP*3+KEY_BUTTON_WIDTH*2,KEY_BUTTON_HEADROOM+COL_GAP*4+KEY_BUTTON_HEIGHT*3),
(KEY_BUTTON_GAP*4+KEY_BUTTON_WIDTH*3,KEY_BUTTON_HEADROOM+COL_GAP*4+KEY_BUTTON_HEIGHT*3),
# ROW 4
(KEY_BUTTON_GAP,KEY_BUTTON_HEADROOM+COL_GAP*5+KEY_BUTTON_HEIGHT*4),
(KEY_BUTTON_GAP*2+KEY_BUTTON_WIDTH,KEY_BUTTON_HEADROOM+COL_GAP*5+KEY_BUTTON_HEIGHT*4),
(KEY_BUTTON_GAP*3+KEY_BUTTON_WIDTH*2,KEY_BUTTON_HEADROOM+COL_GAP*5+KEY_BUTTON_HEIGHT*4),
(KEY_BUTTON_GAP*4+KEY_BUTTON_WIDTH*3,KEY_BUTTON_HEADROOM+COL_GAP*5+KEY_BUTTON_HEIGHT*4)
]

key_button_list = []
for x in range(MECH_OBSW_COUNT):
    this_button = Label(master=keys_lf, borderwidth=1, relief="solid", background=default_button_color, font=(None, 13))
    this_button.bind("<Button-1>", key_button_click_event)
    this_button.bind("<B1-Motion>", button_drag_start)
    this_button.bind("<ButtonRelease-1>", button_drag_release)
    key_button_list.append(this_button)

def update_keyname_info_string(info_string):
    if THIS_DUCKYPAD.device_type == THIS_DUCKYPAD.dp20:
        key_char_limit_label.config(text=key_char_limit_dp20)
    else:
        key_char_limit_label.config(text=info_string)

def place_obsw_buttons_portrait():
    update_keyname_info_string(key_char_limit_portrait)
    for index in range(MECH_OBSW_COUNT):
        key_button_list[index].place(x=key_button_xy_list[index][0], y=key_button_xy_list[index][1], width=KEY_BUTTON_WIDTH, height=KEY_BUTTON_HEIGHT)

def place_obsw_buttons_landscape():
    ROTATED_BUTTON_WIDTH_HEIGHT = 53
    ROTATED_BUTTON_GAP = 5
    ROTATED_BUTTON_Y_START = 45

    update_keyname_info_string(key_char_limit_landscape)

    key_button_list[3].place(x=scaled_size(ROTATED_BUTTON_GAP), y=scaled_size(ROTATED_BUTTON_Y_START), width=ROTATED_BUTTON_WIDTH_HEIGHT, height=ROTATED_BUTTON_WIDTH_HEIGHT)
    key_button_list[7].place(x=scaled_size(ROTATED_BUTTON_GAP*2 + ROTATED_BUTTON_WIDTH_HEIGHT), y=scaled_size(ROTATED_BUTTON_Y_START), width=ROTATED_BUTTON_WIDTH_HEIGHT, height=ROTATED_BUTTON_WIDTH_HEIGHT)
    key_button_list[11].place(x=scaled_size(ROTATED_BUTTON_GAP*3 + ROTATED_BUTTON_WIDTH_HEIGHT*2), y=scaled_size(ROTATED_BUTTON_Y_START), width=ROTATED_BUTTON_WIDTH_HEIGHT, height=ROTATED_BUTTON_WIDTH_HEIGHT)
    key_button_list[15].place(x=scaled_size(ROTATED_BUTTON_GAP*4 + ROTATED_BUTTON_WIDTH_HEIGHT*3), y=scaled_size(ROTATED_BUTTON_Y_START), width=ROTATED_BUTTON_WIDTH_HEIGHT, height=ROTATED_BUTTON_WIDTH_HEIGHT)
    key_button_list[19].place(x=scaled_size(ROTATED_BUTTON_GAP*5 + ROTATED_BUTTON_WIDTH_HEIGHT*4), y=scaled_size(ROTATED_BUTTON_Y_START), width=ROTATED_BUTTON_WIDTH_HEIGHT, height=ROTATED_BUTTON_WIDTH_HEIGHT)

    key_button_list[2].place(x=scaled_size(ROTATED_BUTTON_GAP), y=scaled_size(ROTATED_BUTTON_Y_START+ROTATED_BUTTON_GAP + ROTATED_BUTTON_WIDTH_HEIGHT), width=ROTATED_BUTTON_WIDTH_HEIGHT, height=ROTATED_BUTTON_WIDTH_HEIGHT)
    key_button_list[6].place(x=scaled_size(ROTATED_BUTTON_GAP*2 + ROTATED_BUTTON_WIDTH_HEIGHT), y=scaled_size(ROTATED_BUTTON_Y_START+ROTATED_BUTTON_GAP + ROTATED_BUTTON_WIDTH_HEIGHT), width=ROTATED_BUTTON_WIDTH_HEIGHT, height=ROTATED_BUTTON_WIDTH_HEIGHT)
    key_button_list[10].place(x=scaled_size(ROTATED_BUTTON_GAP*3 + ROTATED_BUTTON_WIDTH_HEIGHT*2), y=scaled_size(ROTATED_BUTTON_Y_START+ROTATED_BUTTON_GAP + ROTATED_BUTTON_WIDTH_HEIGHT), width=ROTATED_BUTTON_WIDTH_HEIGHT, height=ROTATED_BUTTON_WIDTH_HEIGHT)
    key_button_list[14].place(x=scaled_size(ROTATED_BUTTON_GAP*4 + ROTATED_BUTTON_WIDTH_HEIGHT*3), y=scaled_size(ROTATED_BUTTON_Y_START+ROTATED_BUTTON_GAP + ROTATED_BUTTON_WIDTH_HEIGHT), width=ROTATED_BUTTON_WIDTH_HEIGHT, height=ROTATED_BUTTON_WIDTH_HEIGHT)
    key_button_list[18].place(x=scaled_size(ROTATED_BUTTON_GAP*5 + ROTATED_BUTTON_WIDTH_HEIGHT*4), y=scaled_size(ROTATED_BUTTON_Y_START+ROTATED_BUTTON_GAP + ROTATED_BUTTON_WIDTH_HEIGHT), width=ROTATED_BUTTON_WIDTH_HEIGHT, height=ROTATED_BUTTON_WIDTH_HEIGHT)

    key_button_list[1].place(x=scaled_size(ROTATED_BUTTON_GAP), y=scaled_size(ROTATED_BUTTON_Y_START+ROTATED_BUTTON_GAP*2 + ROTATED_BUTTON_WIDTH_HEIGHT*2), width=ROTATED_BUTTON_WIDTH_HEIGHT, height=ROTATED_BUTTON_WIDTH_HEIGHT)
    key_button_list[5].place(x=scaled_size(ROTATED_BUTTON_GAP*2 + ROTATED_BUTTON_WIDTH_HEIGHT), y=scaled_size(ROTATED_BUTTON_Y_START+ROTATED_BUTTON_GAP*2 + ROTATED_BUTTON_WIDTH_HEIGHT*2), width=ROTATED_BUTTON_WIDTH_HEIGHT, height=ROTATED_BUTTON_WIDTH_HEIGHT)
    key_button_list[9].place(x=scaled_size(ROTATED_BUTTON_GAP*3 + ROTATED_BUTTON_WIDTH_HEIGHT*2), y=scaled_size(ROTATED_BUTTON_Y_START+ROTATED_BUTTON_GAP*2 + ROTATED_BUTTON_WIDTH_HEIGHT*2), width=ROTATED_BUTTON_WIDTH_HEIGHT, height=ROTATED_BUTTON_WIDTH_HEIGHT)
    key_button_list[13].place(x=scaled_size(ROTATED_BUTTON_GAP*4 + ROTATED_BUTTON_WIDTH_HEIGHT*3), y=scaled_size(ROTATED_BUTTON_Y_START+ROTATED_BUTTON_GAP*2 + ROTATED_BUTTON_WIDTH_HEIGHT*2), width=ROTATED_BUTTON_WIDTH_HEIGHT, height=ROTATED_BUTTON_WIDTH_HEIGHT)
    key_button_list[17].place(x=scaled_size(ROTATED_BUTTON_GAP*5 + ROTATED_BUTTON_WIDTH_HEIGHT*4), y=scaled_size(ROTATED_BUTTON_Y_START+ROTATED_BUTTON_GAP*2 + ROTATED_BUTTON_WIDTH_HEIGHT*2), width=ROTATED_BUTTON_WIDTH_HEIGHT, height=ROTATED_BUTTON_WIDTH_HEIGHT)

    key_button_list[0].place(x=scaled_size(ROTATED_BUTTON_GAP), y=scaled_size(ROTATED_BUTTON_Y_START+ROTATED_BUTTON_GAP*3 + ROTATED_BUTTON_WIDTH_HEIGHT*3), width=ROTATED_BUTTON_WIDTH_HEIGHT, height=ROTATED_BUTTON_WIDTH_HEIGHT)
    key_button_list[4].place(x=scaled_size(ROTATED_BUTTON_GAP*2 + ROTATED_BUTTON_WIDTH_HEIGHT), y=scaled_size(ROTATED_BUTTON_Y_START+ROTATED_BUTTON_GAP*3 + ROTATED_BUTTON_WIDTH_HEIGHT*3), width=ROTATED_BUTTON_WIDTH_HEIGHT, height=ROTATED_BUTTON_WIDTH_HEIGHT)
    key_button_list[8].place(x=scaled_size(ROTATED_BUTTON_GAP*3 + ROTATED_BUTTON_WIDTH_HEIGHT*2), y=scaled_size(ROTATED_BUTTON_Y_START+ROTATED_BUTTON_GAP*3 + ROTATED_BUTTON_WIDTH_HEIGHT*3), width=ROTATED_BUTTON_WIDTH_HEIGHT, height=ROTATED_BUTTON_WIDTH_HEIGHT)
    key_button_list[12].place(x=scaled_size(ROTATED_BUTTON_GAP*4 + ROTATED_BUTTON_WIDTH_HEIGHT*3), y=scaled_size(ROTATED_BUTTON_Y_START+ROTATED_BUTTON_GAP*3 + ROTATED_BUTTON_WIDTH_HEIGHT*3), width=ROTATED_BUTTON_WIDTH_HEIGHT, height=ROTATED_BUTTON_WIDTH_HEIGHT)
    key_button_list[16].place(x=scaled_size(ROTATED_BUTTON_GAP*5 + ROTATED_BUTTON_WIDTH_HEIGHT*4), y=scaled_size(ROTATED_BUTTON_Y_START+ROTATED_BUTTON_GAP*3 + ROTATED_BUTTON_WIDTH_HEIGHT*3), width=ROTATED_BUTTON_WIDTH_HEIGHT, height=ROTATED_BUTTON_WIDTH_HEIGHT)

upper_re_cw = Label(master=re_lf, borderwidth=1, relief="solid", background=default_button_color, font=(None, 13))
upper_re_cw.place(x=scaled_size(60), y=scaled_size(5), width=RE_BUTTON_WIDTH, height=RE_BUTTON_HEIGHT)
upper_re_cw.bind("<Button-1>", key_button_click_event)
upper_re_cw.bind("<B1-Motion>", button_drag_start)
upper_re_cw.bind("<ButtonRelease-1>", button_drag_release)
key_button_list.append(upper_re_cw)
r1cw_label = Label(master=re_lf, text="RE1 -->")
r1cw_label.place(x=scaled_size(5), y=scaled_size(7))

upper_re_ccw = Label(master=re_lf, borderwidth=1, relief="solid", background=default_button_color, font=(None, 13))
upper_re_ccw.place(x=scaled_size(60), y=scaled_size(35), width=RE_BUTTON_WIDTH, height=RE_BUTTON_HEIGHT)
upper_re_ccw.bind("<Button-1>", key_button_click_event)
upper_re_ccw.bind("<B1-Motion>", button_drag_start)
upper_re_ccw.bind("<ButtonRelease-1>", button_drag_release)
key_button_list.append(upper_re_ccw)
r1ccw_label = Label(master=re_lf, text="RE1 <--")
r1ccw_label.place(x=scaled_size(5), y=scaled_size(37))

upper_re_sw = Label(master=re_lf, borderwidth=1, relief="solid", background=default_button_color, font=(None, 13))
upper_re_sw.place(x=scaled_size(60), y=scaled_size(65), width=RE_BUTTON_WIDTH, height=RE_BUTTON_HEIGHT)
upper_re_sw.bind("<Button-1>", key_button_click_event)
upper_re_sw.bind("<B1-Motion>", button_drag_start)
upper_re_sw.bind("<ButtonRelease-1>", button_drag_release)
key_button_list.append(upper_re_sw)
r1btn_label = Label(master=re_lf, text="RE1   ↓")
r1btn_label.place(x=scaled_size(5), y=scaled_size(67))

lower_re_cw = Label(master=re_lf, borderwidth=1, relief="solid", background=default_button_color, font=(None, 13))
lower_re_cw.place(x=scaled_size(60), y=scaled_size(95), width=RE_BUTTON_WIDTH, height=RE_BUTTON_HEIGHT)
lower_re_cw.bind("<Button-1>", key_button_click_event)
lower_re_cw.bind("<B1-Motion>", button_drag_start)
lower_re_cw.bind("<ButtonRelease-1>", button_drag_release)
key_button_list.append(lower_re_cw)
r2cw_label = Label(master=re_lf, text="RE2 -->")
r2cw_label.place(x=scaled_size(5), y=scaled_size(97))

lower_re_ccw = Label(master=re_lf, borderwidth=1, relief="solid", background=default_button_color, font=(None, 13))
lower_re_ccw.place(x=scaled_size(60), y=scaled_size(125), width=RE_BUTTON_WIDTH, height=RE_BUTTON_HEIGHT)
lower_re_ccw.bind("<Button-1>", key_button_click_event)
lower_re_ccw.bind("<B1-Motion>", button_drag_start)
lower_re_ccw.bind("<ButtonRelease-1>", button_drag_release)
key_button_list.append(lower_re_ccw)
r2ccw_label = Label(master=re_lf, text="RE2 <--")
r2ccw_label.place(x=scaled_size(5), y=scaled_size(127))

lower_re_sw = Label(master=re_lf, borderwidth=1, relief="solid", background=default_button_color, font=(None, 13))
lower_re_sw.place(x=scaled_size(60), y=scaled_size(155), width=RE_BUTTON_WIDTH, height=RE_BUTTON_HEIGHT)
lower_re_sw.bind("<Button-1>", key_button_click_event)
lower_re_sw.bind("<B1-Motion>", button_drag_start)
lower_re_sw.bind("<ButtonRelease-1>", button_drag_release)
key_button_list.append(lower_re_sw)
r2btn_label = Label(master=re_lf, text="RE2   ↓")
r2btn_label.place(x=scaled_size(5), y=scaled_size(157))

# unused, just to pad it out
for x in range(ONBOARD_SPARE_GPIO_COUNT):
    this_button = Label(master=keys_lf)
    key_button_list.append(this_button)

name_editor_lf = LabelFrame(root, text="Key Config", width=scaled_size(300), height=scaled_size(143))
name_editor_lf.place(x=profiles_lf.winfo_x() + profiles_lf.winfo_width() + PADDING, y=scaled_size(380))
root.update()

key_char_limit_portrait = "Key Name:\n5 Letters/2 Lines"
key_char_limit_landscape = "Key Name:\n4 Letters/2 Lines"
key_char_limit_dp20 = "Key Name:\n7 Letters/1 Line"

key_char_limit_label = Label(master=name_editor_lf)
key_char_limit_label.place(x=scaled_size(5), y=scaled_size(7))
root.update()

def keyname_textbox_modified_event(event):
    key_rename_click()
    key_name_textbox.tk.call(key_name_textbox._w, 'edit', 'modified', 0)

key_name_textbox = Text(name_editor_lf, state=DISABLED, wrap="word")
key_name_textbox.place(x=scaled_size(107), y=scaled_size(5), width=scaled_size(80), height=scaled_size(40))
key_name_textbox.bind("<<Modified>>", keyname_textbox_modified_event)

def get_clean_key_name_2lines(user_text):
    split_line = user_text.replace('\r', '').split('\n')[:2]
    line1_clean = ''
    line2_clean = ''
    try:
        line1_clean = clean_input(split_line[0], KEY_NAME_MAX_CHAR_PER_LINE, is_filename=False)
    except:
        pass
    try:
        line2_clean = clean_input(split_line[1], KEY_NAME_MAX_CHAR_PER_LINE, is_filename=False)
    except:
        pass
    return line1_clean, line2_clean

def key_rename_click():
    if is_key_selected() == False:
        return
    profile_index = profile_lstbox.curselection()[0]
    keyname_line1, keyname_line2 = get_clean_key_name_2lines(key_name_textbox.get("1.0", END))
    if len(keyname_line1) == 0:
        return
    if profile_list[profile_index].keylist[selected_key] is not None:
        profile_list[profile_index].keylist[selected_key].name = keyname_line1
        profile_list[profile_index].keylist[selected_key].name_line2 = keyname_line2
    else:
        new_key = duck_objs.dp_key()
        new_key.name = keyname_line1
        new_key.name_line2 = keyname_line2
        profile_list[profile_index].keylist[selected_key] = new_key
        update_keylist_index()
        key_button_click(key_button_list[selected_key])
    update_key_button_appearances(profile_index)
    
def key_remove_click():
    if is_key_selected() == False:
        return
    profile_index = profile_lstbox.curselection()[0]
    profile_list[profile_index].keylist[selected_key] = None
    update_key_button_appearances(profile_index)
    key_button_click(key_button_list[selected_key])

key_remove_button = Button(name_editor_lf, text="Remove\nKey", command=key_remove_click, state=DISABLED, fg="red")
key_remove_button.place(x=scaled_size(200), y=scaled_size(5), width=scaled_size(80), height=scaled_size(40))

def is_key_selected():
    if len(profile_lstbox.curselection()) <= 0:
        return False
    if selected_key is None:
        return False
    return True

def key_color_button_click(event):
    global last_rgb
    if is_key_selected() == False:
        return
    profile_index = profile_lstbox.curselection()[0]
    if profile_list[profile_index].keylist[selected_key] is not None:
        # Color picker should have an initial colour set in colour picker
        initial_color = profile_list[profile_index].keylist[selected_key].color if profile_list[profile_index].keylist[selected_key].color is not None else profile_list[profile_index].bg_color
        result = askcolor(color=initial_color, title="Key color for " + profile_list[profile_index].keylist[selected_key].name)[0]
        if result is None:
            return
        last_rgb = result
        profile_list[profile_index].keylist[selected_key].color = result
    update_key_button_appearances(profile_index)
    key_button_click(key_button_list[selected_key])

def custom_key_color_click():
    if is_key_selected() == False:
        return
    profile_index = profile_lstbox.curselection()[0]
    if profile_list[profile_index].keylist[selected_key] is None:
        return
    if key_color_type_var.get():
        profile_list[profile_index].keylist[selected_key].color = last_rgb
    else:
        profile_list[profile_index].keylist[selected_key].color = None
    update_key_button_appearances(profile_index)
    key_button_click(key_button_list[selected_key])

def allow_abort_click():
    if is_key_selected() == False:
        return
    profile_index = profile_lstbox.curselection()[0]
    if profile_list[profile_index].keylist[selected_key] is None:
        return
    profile_list[profile_index].keylist[selected_key].allow_abort = allow_abort_var.get()
    print(profile_list[profile_index].keylist[selected_key].allow_abort)

def dont_repeat_click():
    if is_key_selected() == False:
        return
    profile_index = profile_lstbox.curselection()[0]
    if profile_list[profile_index].keylist[selected_key] is None:
        return
    profile_list[profile_index].keylist[selected_key].dont_repeat = dont_repeat_var.get()
    print(profile_list[profile_index].keylist[selected_key].dont_repeat)

key_color_type_var = IntVar()
custom_key_color_checkbox = Checkbutton(name_editor_lf, text="Custom Key Color", variable=key_color_type_var, command=custom_key_color_click, state=DISABLED)
custom_key_color_checkbox.place(x=scaled_size(15), y=scaled_size(55))

allow_abort_var = IntVar()
allow_abort_checkbox = Checkbutton(name_editor_lf, text="Press Any Key to Abort", variable=allow_abort_var, command=allow_abort_click, state=DISABLED)
allow_abort_checkbox.place(x=scaled_size(15), y=scaled_size(75))

dont_repeat_var = IntVar()
dont_repeat_checkbox = Checkbutton(name_editor_lf, text="Disable Auto-Repeat", variable=dont_repeat_var, command=dont_repeat_click, state=DISABLED)
dont_repeat_checkbox.place(x=scaled_size(15), y=scaled_size(95))

key_color_button = Label(master=name_editor_lf, borderwidth=1, relief="solid")
key_color_button.place(x=scaled_size(150), y=scaled_size(57), width=scaled_size(60), height=scaled_size(20))
key_color_button.bind("<Button-1>", key_color_button_click)
root.update()
# ------------- Scripts frame -------------
scripts_lf = LabelFrame(root, text="Scripts", width=scaled_size(310), height=scaled_size(473))

script_instruction = Label(master=scripts_lf, text="duckyScript Instructions", fg=color_blue_both_light_and_dark_mode, cursor="hand2")
root.update()
script_instruction.place(x=scaled_size(85), y=0)
script_instruction.bind("<Button-1>", script_instruction_click)

last_textbox_edit = 0
def script_textbox_modified():
    global last_textbox_edit
    if is_key_selected() == False:
        return
    last_textbox_edit = time.time()
    profile_index = profile_lstbox.curselection()[0]
    thissss_key = profile_list[profile_index].keylist[selected_key]
    if thissss_key is None:
        return
    if len(thissss_key.script_on_release) > 1:
        on_release_rb.configure(fg=color_green_both_light_and_dark_mode)
    else:
        on_release_rb.configure(fg=text_color_both_light_and_dark_mode)
    current_text = script_textbox.get(1.0, END).lstrip(" \t")
    if on_press_release_rb_var.get():
        # B48: a blank release box (Tk always adds a "\n") stores "", not "\n".
        thissss_key.script_on_release = '' if is_blank_script(current_text) else current_text
    else:
        thissss_key.script = current_text
    
def script_textbox_event(event):
    script_textbox_modified()
    script_textbox.tk.call(script_textbox._w, 'edit', 'modified', 0)

script_box_font = get_monospace_font()
char_width = font.Font(font=script_box_font).measure("0")
script_textbox = Text(scripts_lf, relief='solid', font=script_box_font, borderwidth=1, padx=2, pady=2, spacing3=5, wrap="word", undo=True)
script_textbox.configure(font=script_box_font, tabs=(char_width * 2))
script_textbox.place(x=PADDING, y=scaled_size(50), width=scaled_size(285), height=scaled_size(360))
root.update()
script_textbox.bind("<<Modified>>", script_textbox_event)
script_textbox.tag_configure("error", background="#ffff00")

add_right_click_menu(script_textbox)

def on_press_rb_click():
    profile_index = profile_lstbox.curselection()[0]
    if profile_list[profile_index].keylist[selected_key] is None:
        return
    script_textbox.delete(1.0, 'end')
    # script_textbox.tag_remove("error", '1.0', 'end')
    script_textbox.insert(1.0, profile_list[profile_index].keylist[selected_key].script.lstrip(" \t").rstrip('\r\n'))

is_onrelease_warning_shown = 0

def on_release_rb_click():
    global is_onrelease_warning_shown
    profile_index = profile_lstbox.curselection()[0]
    if profile_list[profile_index].keylist[selected_key] is None:
        return
    if is_onrelease_warning_shown == 0:
        messagebox.showinfo("howdy!", "For advanced users only!\n\nLeave blank if unsure\n\nRead guide for more info")
        is_onrelease_warning_shown = 1
    script_textbox.delete(1.0, 'end')
    # script_textbox.tag_remove("error", '1.0', 'end')
    script_textbox.insert(1.0, profile_list[profile_index].keylist[selected_key].script_on_release.lstrip(" \t").rstrip('\r\n'))

on_press_rb = Radiobutton(scripts_lf, text="On Press", variable=on_press_release_rb_var, value=0, command=on_press_rb_click)
on_press_rb.place(x=scaled_size(50), y=scaled_size(20))
on_release_rb = Radiobutton(scripts_lf, text="On Release", variable=on_press_release_rb_var, value=1, command=on_release_rb_click)
on_release_rb.place(x=scaled_size(150), y=scaled_size(20))
root.update()

last_check_syntax_listing = []
def check_syntax(force=False):
    global last_check_syntax_listing
    if is_key_selected() == False:
        return
    profile_index = profile_lstbox.curselection()[0]
    if profile_list[profile_index].keylist[selected_key] is None:
        return
    program_listing = profile_list[profile_index].keylist[selected_key].script.split('\n')
    if on_press_release_rb_var.get() == 1:
        program_listing = profile_list[profile_index].keylist[selected_key].script_on_release.split('\n')
    if force is False and program_listing == last_check_syntax_listing:
        # print("check_syntax: same")
        return
    import_to_lineobj_dict = compile_service.build_import_dict(this_global_setting)
    last_check_syntax_listing = program_listing.copy()
    ds_line_obj_list = make_list_of_ds_line_obj_from_str_listing(program_listing)
    comp_result = dsvm_make_bytecode.make_dsb_no_exception(ds_line_obj_list, import_name_to_line_obj_dict=import_to_lineobj_dict)
    script_textbox.tag_remove("error", '1.0', 'end')
    if comp_result.is_success:
        check_syntax_label.config(text="Code seems OK...", fg=color_green_both_light_and_dark_mode)       
        return
    error_lnum = comp_result.error_line_number_starting_from_1
    error_text = comp_result.error_comment
    if error_lnum >= 0:
        script_textbox.tag_add("error", str(error_lnum)+".0", str(error_lnum)+".0 lineend")
    else:
        error_text = f"Errors in {user_header_source_tag_NO_SPACE}\nClick \"{edit_header_button_name}\" Button."
    check_syntax_label.config(text=error_text, fg='red')

check_syntax_label = Label(scripts_lf, text="")
check_syntax_label.place(x=scaled_size(10), y=scaled_size(417))
root.update()

resources_lf = LabelFrame(root, text="Resources", width=scaled_size(516+214), height=scaled_size(70))
resources_lf.place(x=scaled_size(10), y=scaled_size(525))

updates_lf = LabelFrame(root, text="Updates", width=scaled_size(310), height=scaled_size(70))
updates_lf.place(x=scaled_size(750), y=scaled_size(525))

pc_app_update_label = Label(master=updates_lf)
pc_app_update_label.place(x=scaled_size(5), y=scaled_size(0))
update_stats = check_update.get_pc_app_update_status(THIS_VERSION_NUMBER)

if update_stats == 0:
    pc_app_update_label.config(text='This app (' + str(THIS_VERSION_NUMBER) + '): Up to date', fg='black', bg=default_button_color)
    pc_app_update_label.unbind("<Button-1>")
elif update_stats == 1:
    pc_app_update_label.config(text='This app (' + str(THIS_VERSION_NUMBER) + '): Update available! Click me!', fg='black', bg='orange', cursor="hand2")
    pc_app_update_label.bind("<Button-1>", app_update_click)
else:
    pc_app_update_label.config(text='This app (' + str(THIS_VERSION_NUMBER) + '): Unknown', fg='black', bg=default_button_color)
    pc_app_update_label.unbind("<Button-1>")

dp_fw_update_label = Label(master=updates_lf, text="Firmware: Unknown")
dp_fw_update_label.place(x=scaled_size(5), y=scaled_size(25))

def import_profile_click():
    global profile_list
    messagebox.showinfo("Import", "Select a duckyPad_Profile.zip file")
    file_path = filedialog.askopenfilename(title="Select a file")
    if file_path == '':
        return
    try:
        this_profile = profile_transfer.import_profile_zip(file_path, temp_dir_path)
    except ProfileImportError as e:
        messagebox.showerror('Error', str(e))
        return
    profile_list.append(this_profile)
    update_profile_display()

def save_profile_to_temp_dir(dp_obj):
    shutil.rmtree(temp_dir_path, ignore_errors=True)
    if save_everything(temp_dir_path, dp_obj) is False:
        messagebox.showerror("Error", "Profile Export Failed")
        return False
    dp_root_folder_display.set("Done!")
    return True

def export_profile_click():
    pf_select_window = Toplevel(root)
    pf_select_window.title("Select-a-Profile")
    pf_select_window.geometry(f"{scaled_size(256)}x{scaled_size(390)}")
    pf_select_window.resizable(width=FALSE, height=FALSE)
    pf_select_window.grab_set()
    pf_select_window.focus_set()

    dp_select_text_label = Label(master=pf_select_window, text="Select the Profile(s) to Export:")
    dp_select_text_label.place(x=scaled_size(50), y=scaled_size(10))

    selected_profiles = []
    def pf_select_button_click(wtf=None):
        if len(dp_select_listbox.curselection()) == 0:
            return
        for item in dp_select_listbox.curselection():
            selected_profiles.append(item)

        zip_output_dir = filedialog.askdirectory(title="Export Location")
        if len(zip_output_dir) <= 0:
            return
        pf_select_window.destroy()

        temp_dp = dp_type()
        temp_dp.device_type = temp_dp.dp24
        if save_profile_to_temp_dir(temp_dp):
            profile_transfer.zip_profiles(profile_list, selected_profiles, zip_output_dir)
            if messagebox.askyesno("Info", "Export Complete!\n\nFeel Free to Share Them!\n\nSee the Files?"):
                open_directory_in_file_browser(zip_output_dir)
        
    dp_select_var = StringVar(value=[x.name for x in profile_list])
    dp_select_listbox = Listbox(pf_select_window, listvariable=dp_select_var, height=16, exportselection=1, selectmode='multiple')
    dp_select_listbox.place(x=scaled_size(20), y=scaled_size(40), width=scaled_size(210), height=scaled_size(300))

    pf_select_button = Button(pf_select_window, text="Select", command=pf_select_button_click)
    pf_select_button.place(x=scaled_size(20), y=scaled_size(350), width=scaled_size(210))

    root.wait_window(pf_select_window)

user_manual_button = Button(resources_lf, text="User\nManual", command=open_duckypad_user_manual_url)
user_manual_button.place(x=scaled_size(10), y=scaled_size(0), width=scaled_size(100))

autoswitch_button = Button(resources_lf, text="Profile\nAutoswitcher", command=open_profile_autoswitcher_url)
autoswitch_button.place(x=scaled_size(150), y=scaled_size(0), width=scaled_size(100))

discord_button = Button(resources_lf, text="Discord\nChatroom", command=open_discord_link)
discord_button.place(x=scaled_size(300), y=scaled_size(0), width=scaled_size(100))

troubleshoot_button = Button(resources_lf, text="Trouble-\nshooting", command=open_duckypad_troubleshooting_url)
troubleshoot_button.place(x=scaled_size(445), y=scaled_size(0), width=scaled_size(110))

tindie_button = Button(resources_lf, text="Accessories &\nUpgrades", command=open_tindie_store)
tindie_button.place(x=scaled_size(600), y=scaled_size(0), width=scaled_size(100))

profile_import_button = Button(profiles_lf, text="Import", command=import_profile_click, state=DISABLED)
profile_import_button.place(x=PADDING * 2, y=BUTTON_Y_POS + BUTTON_HEIGHT + int(PADDING/2), width=scaled_size(70), height=BUTTON_HEIGHT)

profile_export_button = Button(profiles_lf, text="Export", command=export_profile_click, state=DISABLED)
profile_export_button.place(x=PADDING * 2 + scaled_size(71), y=BUTTON_Y_POS + BUTTON_HEIGHT + int(PADDING/2), width=scaled_size(70), height=BUTTON_HEIGHT)

empty_script_label = Label(root, text="<-- Select a key")
empty_script_label.place(x=scaled_size(800), y=scaled_size(200))
root.update()

# ------------- Expansion frame ------------

current_selected_expansion_module = 0

def exp_page_update():
    current_module_label.config(text=f"Module {current_selected_expansion_module+1}")
    for index,item in enumerate(key_button_list):
        if is_expansion_button(index):
            item.place(x=scaled_size(999), y=scaled_size(999)) # place_forget doesnt seem to work
            item.config(relief="solid")
            item.config(borderwidth=1)
            root.update()

    this_module_start = EXP_BUTTON_START + current_selected_expansion_module * CHANNELS_PER_EXPANSION_MODULE
    key_button_list[this_module_start+0].place(x=scaled_size(ch_button_x), y=scaled_size(chy_start + chy_step * 0 - 2), width=CH_BUTTON_WIDTH, height=25)
    key_button_list[this_module_start+1].place(x=scaled_size(ch_button_x), y=scaled_size(chy_start + chy_step * 1 - 2), width=CH_BUTTON_WIDTH, height=25)
    key_button_list[this_module_start+2].place(x=scaled_size(ch_button_x), y=scaled_size(chy_start + chy_step * 2 - 2), width=CH_BUTTON_WIDTH, height=25)
    key_button_list[this_module_start+3].place(x=scaled_size(ch_button_x), y=scaled_size(chy_start + chy_step * 3 - 2), width=CH_BUTTON_WIDTH, height=25)
    key_button_list[this_module_start+4].place(x=scaled_size(ch_button_x), y=scaled_size(chy_start + chy_step * 4 - 2), width=CH_BUTTON_WIDTH, height=25)
    key_button_list[this_module_start+5].place(x=scaled_size(ch_button_x), y=scaled_size(chy_start + chy_step * 5 - 2), width=CH_BUTTON_WIDTH, height=25)
    key_button_list[this_module_start+6].place(x=scaled_size(ch_button_x), y=scaled_size(chy_start + chy_step * 6 - 2), width=CH_BUTTON_WIDTH, height=25)
    key_button_list[this_module_start+7].place(x=scaled_size(ch_button_x), y=scaled_size(chy_start + chy_step * 7 - 2), width=CH_BUTTON_WIDTH, height=25)
    scripts_lf.place_forget()
    empty_script_label.place(x=scaled_size(800), y=scaled_size(200))
    key_name_textbox.delete('1.0', 'end')
    key_name_textbox.config(state=DISABLED)
    custom_key_color_checkbox.deselect()
    custom_key_color_checkbox.config(state=DISABLED)
    allow_abort_checkbox.config(state=DISABLED)
    dont_repeat_checkbox.config(state=DISABLED)
    update_profile_display()
    root.update()

def exp_page_plus_button_click():
    global current_selected_expansion_module
    current_selected_expansion_module = (current_selected_expansion_module + 1) % MAX_EXPANSION_MODULE_COUNT
    exp_page_update()

def exp_page_minus_button_click():
    global current_selected_expansion_module
    current_selected_expansion_module = (current_selected_expansion_module - 1) % MAX_EXPANSION_MODULE_COUNT
    exp_page_update()

expansion_lf = LabelFrame(root, text="Expansion Modules", width=scaled_size(150), height=scaled_size(263))
expansion_lf.place(x=scaled_size(590), y=scaled_size(260))
root.update()

exp_page_minus_button = Button(expansion_lf, text="-", command=exp_page_minus_button_click, state=NORMAL)
exp_page_minus_button.place(x=scaled_size(10), y=scaled_size(0), width=scaled_size(25), height=scaled_size(22))

exp_page_plus_button = Button(expansion_lf, text="+", command=exp_page_plus_button_click, state=NORMAL)
exp_page_plus_button.place(x=scaled_size(110), y=scaled_size(0), width=scaled_size(25), height=scaled_size(22))

current_module_label = Label(master=expansion_lf)
current_module_label.place(x=scaled_size(45), y=scaled_size(0))

root.update()

ch_label_x = 5
chy_start = 30
chy_step = 27

EXPCH0_label = Label(master=expansion_lf, text="CH1")
EXPCH0_label.place(x=scaled_size(ch_label_x), y=scaled_size(chy_start + chy_step * 0))

EXPCH1_label = Label(master=expansion_lf, text="CH2")
EXPCH1_label.place(x=scaled_size(ch_label_x), y=scaled_size(chy_start + chy_step * 1))

EXPCH2_label = Label(master=expansion_lf, text="CH3")
EXPCH2_label.place(x=scaled_size(ch_label_x), y=scaled_size(chy_start + chy_step * 2))

EXPCH3_label = Label(master=expansion_lf, text="CH4")
EXPCH3_label.place(x=scaled_size(ch_label_x), y=scaled_size(chy_start + chy_step * 3))

EXPCH4_label = Label(master=expansion_lf, text="CH5")
EXPCH4_label.place(x=scaled_size(ch_label_x), y=scaled_size(chy_start + chy_step * 4))

EXPCH5_label = Label(master=expansion_lf, text="CH6")
EXPCH5_label.place(x=scaled_size(ch_label_x), y=scaled_size(chy_start + chy_step * 5))

EXPCH5_label = Label(master=expansion_lf, text="CH7")
EXPCH5_label.place(x=scaled_size(ch_label_x), y=scaled_size(chy_start + chy_step * 6))

EXPCH5_label = Label(master=expansion_lf, text="CH8")
EXPCH5_label.place(x=scaled_size(ch_label_x), y=scaled_size(chy_start + chy_step * 7))

ch_button_x = 45
CH_BUTTON_WIDTH = 85

# expansion module buttons
for mmm in range(MAX_EXPANSION_MODULE_COUNT):
    for ccc in range(CHANNELS_PER_EXPANSION_MODULE):
        this_ch_button = Label(expansion_lf, relief="solid")
        this_ch_button.bind("<Button-1>", key_button_click_event)
        this_ch_button.bind("<B1-Motion>", button_drag_start)
        this_ch_button.bind("<ButtonRelease-1>", button_drag_release)
        key_button_list.append(this_ch_button)

current_selected_expansion_module = 0
exp_page_update()
root.update()

# --------------------

def repeat_func():
    if time.time() - last_textbox_edit >= 0.75:
        check_syntax()
    update_header_button_color(edit_header_button, this_global_setting)
    root.after(500, repeat_func)

# Step 7.2: the timer and the event loop start only when run as a program
# (python duckypad_config.py and the PyInstaller builds), so the UI snapshot
# test can build the window without entering mainloop.
if __name__ == '__main__':
    root.after(500, repeat_func)

# THIS_DUCKYPAD.device_type = THIS_DUCKYPAD.dp24
# select_root_folder("sample_dp24", is_dir_for_dp24=True)
# edit_header_button_click(this_global_setting)
# connect_button_click()
# export_profile_click()
# import_profile_click()

if __name__ == '__main__':
    root.mainloop()
