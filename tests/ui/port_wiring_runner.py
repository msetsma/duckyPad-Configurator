"""Build the real GUI and write, per port field, whether it carries the GUI's real callable or path.

Run as a script by ``test_port_wiring.py``, in one subprocess:

    python port_wiring_runner.py <output json>

``handler_runner.build_gui`` builds the GUI with the network and dark-mode
detection stubbed; nothing here replaces the device layer, so the ports read
the real ``hid_op``, ``file_sync``, ``dp20_dumpsd`` and ``check_update``. No
port is called: the runner only compares what ``connect_ports``,
``save_ports`` and ``fw_gate_ports`` put in each field, so no step can reach a
device. Since step 7.7 these builders are the only place the real callables
are wired in (the flow tests use fakes), so a swapped or stubbed field fails
here.
"""

import json
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from handler_runner import build_gui


__all__ = ['main', 'wiring']

Checks = dict[str, bool]


def _connect(g: dict[str, Any]) -> Checks:
    ports = g['connect_ports']()
    deps = ports.deps
    return {
        'dialogs': type(ports.dialogs) is g['TkDialogs'],
        'status': type(ports.status) is g['TkStatusLine'],
        'grid': type(ports.grid) is g['TkGridView'],
        'platform': deps.platform == sys.platform,
        'scan': deps.scan is sys.modules['hid_op'].scan_duckypads,
        'pick': deps.pick is g['ask_user_to_select_a_duckypad'],
        'fw_compatible': deps.fw_compatible is g['dpp_is_fw_compatible'],
        'sync_rtc': deps.sync_rtc is g['duckypad_sync_rtc'],
        'sleep': deps.sleep is time.sleep,
        'msc_drive': deps.msc_drive is g['put_duckypad_in_msc_mode_and_get_drive_path'],
        'dump_sd': deps.dump_sd is sys.modules['dp20_dumpsd'].dump_sd,
        'progress': deps.progress is g['show_device_progress'],
        'hid_dump_path': deps.hid_dump_path == g['hid_dump_path'],
        'backup_path': deps.backup_path == g['backup_path'],
        'open_mac_linux_instruction': deps.open_mac_linux_instruction is g['open_mac_linux_instruction'],
        'grid_errors': ports.grid_errors == g['CONNECT_GRID_ERRORS'],
    }


def _save(g: dict[str, Any]) -> Checks:
    ports = g['save_ports']()
    deps = ports.deps
    file_sync = sys.modules['file_sync']
    hid_op = sys.modules['hid_op']
    return {
        'dialogs': type(ports.dialogs) is g['TkDialogs'],
        'status': type(ports.status) is g['TkStatusLine'],
        'grid': type(ports.grid) is g['TkGridView'],
        'backup_path': deps.backup_path == g['backup_path'],
        'hid_dump_path': deps.hid_dump_path == g['hid_dump_path'],
        'temp_dir_path': deps.temp_dir_path == g['temp_dir_path'],
        'paths_distinct': len({deps.backup_path, deps.hid_dump_path, deps.temp_dir_path}) == 3,
        'msc_drive': deps.msc_drive is g['put_duckypad_in_msc_mode_and_get_drive_path'],
        'eject': deps.eject is hid_op.eject_drive,
        'sw_reset': deps.sw_reset is hid_op.duckypad_hid_sw_reset,
        'plan_sync': deps.plan_sync is file_sync.plan_sync,
        'apply_sync': deps.apply_sync is file_sync.apply_sync,
        'refresh_hid_mirror': deps.refresh_hid_mirror is file_sync.refresh_hid_mirror,
        'progress': deps.progress is g['show_device_progress'],
        'sleep': deps.sleep is time.sleep,
        'now': deps.now == datetime.now,
    }


def _fw_gate(g: dict[str, Any]) -> Checks:
    ports = g['fw_gate_ports']()
    return {
        'dialogs': type(ports.dialogs) is g['TkDialogs'],
        'label': ports.label.widget is g['dp_fw_update_label'],
        'open_url': ports.open_url is g['open_url_safe'],
        'app_update_click': ports.app_update_click is g['app_update_click'],
        'fw_status': ports.fw_status is sys.modules['check_update'].get_firmware_update_status,
        'default_button_color': ports.default_button_color == g['default_button_color'],
    }


def wiring(g: dict[str, Any]) -> dict[str, Checks]:
    """Per builder, per field: does the port carry the GUI's real callable or path."""
    return {'connect_ports': _connect(g), 'save_ports': _save(g), 'fw_gate_ports': _fw_gate(g)}


def main(argv: list[str]) -> int:
    g = build_gui()
    try:
        result = wiring(g)
    finally:
        g['root'].destroy()
    Path(argv[1]).write_text(json.dumps(result, indent=1, sort_keys=True), encoding='utf-8', newline='\n')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
