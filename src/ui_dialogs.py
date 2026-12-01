"""The GUI's own modal windows and the wait for the duckyPad Pro's USB drive (step 7.8).

Moved from ``duckypad_config.py`` with their behaviour unchanged. Each window
takes a ``parent`` (the app's root), grabs the input and blocks in
``parent.wait_window`` until it closes, as before. The MSC wait keeps its
order (status text, ``pump`` (``root.update``), sleep) with every outside call
injected through ``MscWait``, which ``duckypad_config`` builds per call. The
firmware prompts, the model question and the other message boxes are not here:
they are plain ``messagebox`` calls (in ``fw_gate``, ``connect_flow`` and the
GUI's handlers), not windows of their own.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from tkinter import Button, IntVar, Label, Listbox, Misc, StringVar, Toplevel, Variable

from app_config import scale_px
from console_log import console
from ui_ports import DeviceInfo


__all__ = ['MSC_POLL_S', 'MscWait', 'msc_disk_label', 'msc_drive_path', 'pick_duckypad', 'pick_profiles_to_export']

MSC_POLL_S = 0.5
_FIXED_FONT = 'TkFixedFont'


def _modal_window(parent: Misc, title: str, size: tuple[int, int], scale: float) -> Toplevel:
    """A fixed-size window over ``parent`` that takes the input grab and the focus."""
    window = Toplevel(parent)
    window.title(title)
    window.geometry(f'{scale_px(size[0], scale)}x{scale_px(size[1], scale)}')
    window.resizable(width=False, height=False)
    window.grab_set()
    window.focus_set()
    return window


def pick_duckypad(parent: Misc, rows: Sequence[str], scale: float) -> int:
    """Ask which of several duckyPads to use; the picked row's index, -1 when the window is closed."""
    window = _modal_window(parent, 'Select-a-duckyPad', (360, 320), scale)
    heading = Label(master=window, text='Multiple duckyPads detected!\nDouble click to select one')
    heading.place(x=scale_px(90, scale), y=scale_px(10, scale))
    columns = Label(master=window, text=f'{"Model":<16}{"Serial":<10}Firmware', font=_FIXED_FONT)
    columns.place(x=scale_px(50, scale), y=scale_px(50, scale))
    selected = IntVar(master=parent)
    selected.set(-1)

    def on_select(event: object = None) -> None:
        del event
        this_selection = listbox.curselection()
        if len(this_selection) == 0:
            return
        selected.set(this_selection[0])
        window.destroy()

    rows_var = StringVar(master=parent)
    Variable.set(rows_var, list(rows))  # a Tcl list, as StringVar(value=list) did
    listbox = Listbox(
        window, listvariable=rows_var, height=16, exportselection=0, font=_FIXED_FONT, selectmode='single'
    )
    listbox.place(x=scale_px(20, scale), y=scale_px(70, scale), width=scale_px(320, scale), height=scale_px(200, scale))
    listbox.bind('<Double-Button>', on_select)
    select_button = Button(window, text='Select', command=on_select)
    select_button.place(x=scale_px(20, scale), y=scale_px(280, scale), width=scale_px(320, scale))
    parent.wait_window(window)
    return selected.get()


def pick_profiles_to_export(
    parent: Misc,
    names: Sequence[str],
    scale: float,
    ask_dir: Callable[[], str],
    export: Callable[[Sequence[int], str], object],
) -> None:
    """Ask which profiles to export and where, then call ``export(rows, folder)`` once the window is closed."""
    window = _modal_window(parent, 'Select-a-Profile', (256, 390), scale)
    heading = Label(master=window, text='Select the Profile(s) to Export:')
    heading.place(x=scale_px(50, scale), y=scale_px(10, scale))
    selected_profiles: list[int] = []

    def on_select() -> None:
        if len(listbox.curselection()) == 0:
            return
        # B43: the rows are added before the folder dialog and kept when it is cancelled,
        # so pressing Select again exports them twice.
        selected_profiles.extend(listbox.curselection())
        zip_output_dir = ask_dir()
        if len(zip_output_dir) <= 0:
            return
        window.destroy()
        export(selected_profiles, zip_output_dir)

    names_var = StringVar(master=parent)
    Variable.set(names_var, list(names))  # a Tcl list, as StringVar(value=list) did
    listbox = Listbox(window, listvariable=names_var, height=16, exportselection=1, selectmode='multiple')
    listbox.place(x=scale_px(20, scale), y=scale_px(40, scale), width=scale_px(210, scale), height=scale_px(300, scale))
    select_button = Button(window, text='Select', command=on_select)
    select_button.place(x=scale_px(20, scale), y=scale_px(350, scale), width=scale_px(210, scale))
    parent.wait_window(window)


@dataclass(frozen=True)
class MscWait:
    """What the wait for the duckyPad's USB drive calls; ``duckypad_config.msc_wait`` builds it per call.

    ``mountpoint``: the drive label to look for instead of the device's own (``DUCKYPAD_MS_MOUNTPOINT``);
    ``status``: shows a line in the status bar; ``pump``: lets Tk redraw (``root.update``).
    """

    mountpoint: str | None
    timeout_s: float
    get_drive: Callable[[str], str | None]
    sw_reset: Callable[..., object]
    status: Callable[[str], object]
    pump: Callable[[], object]
    sleep: Callable[[float], object]
    clock: Callable[[], float]


def msc_disk_label(dp_info_dict: DeviceInfo, mountpoint: str | None) -> str:
    """The drive label the duckyPad Pro mounts as, ``DP<model>_<serial>``, unless a mount point is set."""
    if mountpoint:
        return mountpoint
    hid_msg = dp_info_dict['hid_msg']
    return f'DP{hid_msg[6]}_{hid_msg[9]:02X}{hid_msg[10]:02X}'


def msc_drive_path(dp_info_dict: DeviceInfo, wait: MscWait) -> str | None:
    """The duckyPad's drive path; reboots it into USB storage mode first unless it is already mounted.

    None when the drive did not show up within ``wait.timeout_s``.
    """
    disk_label = msc_disk_label(dp_info_dict, wait.mountpoint)
    console.info('disk label should be %s', disk_label)
    duckypad_drive_path = wait.get_drive(disk_label)
    # already mounted
    if duckypad_drive_path is not None:
        return duckypad_drive_path
    wait.sw_reset(dp_info_dict, reboot_into_usb_msc_mode=1)
    return _wait_for_drive(disk_label, wait)


def _wait_for_drive(disk_label: str, wait: MscWait) -> str | None:
    entry_time = wait.clock()
    while True:
        duckypad_drive_path = wait.get_drive(disk_label)
        if duckypad_drive_path is not None:
            break
        time_elapsed = wait.clock() - entry_time
        if time_elapsed > wait.timeout_s:
            break
        wait.status(f'duckyPad detected! Waiting for storage... {int(wait.timeout_s - time_elapsed)}')
        wait.pump()
        wait.sleep(MSC_POLL_S)
    wait.status('')
    return duckypad_drive_path
