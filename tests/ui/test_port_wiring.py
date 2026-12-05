"""The GUI wires its real device, sync and widget callables into every port (step 7.7).

``connect_flow``, ``save_flow`` and ``fw_gate`` are tested over fakes, so only
``tk_gui.connect_ports`` / ``save_ports`` / ``fw_gate_ports`` decide
what a real Connect, Save or firmware check calls. ``port_wiring_runner.py``
builds the real GUI in a subprocess and reports, per field, whether it is the
real callable or path; a swapped field (for example a no-op eject, or the
backups folder as the export's temp dir, which export deletes) fails here.
"""

import dataclasses
import json
import subprocess
import sys
from pathlib import Path

import pytest

from dpconfig.entrypoints.tk.ui_dashboard import DashboardCallbacks
from dpconfig.entrypoints.tk.ui_header_editor import HeaderEditorDeps
from dpconfig.entrypoints.tk.ui_key_config import KeyConfigCallbacks, TkColorPicker, TkKeyConfigView
from dpconfig.entrypoints.tk.ui_key_grid import (
    KeyGridCallbacks,
    TkGridView,
    TkKeyGridView,
    TkKeyPanel,
    TkProfilePanel,
    TkScriptPanel,
    TkSession,
)
from dpconfig.entrypoints.tk.ui_profiles import ProfilesCallbacks, TkProfileDialogs, TransferCallbacks
from dpconfig.entrypoints.tk.ui_script_editor import ScriptEditorCallbacks, TkScriptEditorView
from dpconfig.service_layer.drive_wait import MscWait
from dpconfig.service_layer.ui_ports import (
    ConnectDeps,
    ConnectPorts,
    FwGatePorts,
    KeyConfigPorts,
    KeyGridPorts,
    ProfileListPorts,
    SaveDeps,
    SavePorts,
    ScriptEditorPorts,
)


pytestmark = pytest.mark.gui

RUNNER = Path(__file__).resolve().parent / 'port_wiring_runner.py'
RUN_TIMEOUT_S = 120

FIELDS = {
    'connect_ports': [
        'backup_path',
        'dialogs',
        'dump_sd',
        'enable',
        'fw_compatible',
        'grid',
        'grid_errors',
        'has_unsaved_changes',
        'hid_dump_path',
        'hide_encoders',
        'listbox',
        'load_tree',
        'msc_drive',
        'open_mac_linux_instruction',
        'pick',
        'platform',
        'progress',
        'refresh',
        'reset',
        'scan',
        'show_encoders',
        'sleep',
        'status',
        'sync_rtc',
        'wait_for_start',
    ],
    'save_ports': [
        'apply_sync',
        'back_up_tree',
        'backup_dir_name',
        'backup_path',
        'dialogs',
        'eject',
        'enable',
        'file_job',
        'free_backup_path',
        'grid',
        'hid_dump_path',
        'hide_encoders',
        'import_zip',
        'linked_files',
        'linked_profiles',
        'listbox',
        'msc_drive',
        'now',
        'paths_distinct',
        'plan_sync',
        'progress',
        'prune_backups',
        'pump',
        'refresh',
        'refresh_hid_mirror',
        'reset',
        'show_encoders',
        'show_profile',
        'status',
        'sw_reset',
        'temp_dir_path',
        'write_tree',
    ],
    'fw_gate_ports': [
        'app_update_click',
        'dialogs',
        'fw_status',
        'fw_status_on_worker',
        'label',
        'label_colors',
        'open_url',
    ],
    'msc_wait': ['clock', 'get_drive', 'mountpoint', 'pump', 'sleep', 'status', 'sw_reset', 'timeout_s'],
    'header_editor_deps': [
        'dialogs',
        'fetch_stdlib',
        'open_folder',
        'open_stdlib_docs',
        'recheck_script',
        'scale',
        'stdlib_path',
        'theme',
    ],
    'dashboard_callbacks': ['backups', 'connect', 'edit_header', 'save'],
    'profile_list_ports': [
        'ask_color',
        'ask_string',
        'ask_yesno_warning',
        'clear_keys',
        'dialogs',
        'parent',
        'refresh',
        'show_info',
        'view',
    ],
    'profiles_callbacks': [
        'add',
        'bg_color',
        'dim_unused',
        'duplicate',
        'halfstep',
        'kd_checkbox',
        'kd_color',
        'remove',
        'rename',
        'select',
        'shift_down',
        'shift_up',
    ],
    'transfer_callbacks': ['export_profiles', 'import_profiles'],
    'script_editor_ports': ['clock', 'editor', 'profiles', 'show_info', 'tab', 'theme', 'view'],
    'script_editor_callbacks': ['instructions', 'modified', 'press', 'release'],
    'key_config_ports': [
        'ask_color',
        'dialogs',
        'key_config',
        'profiles',
        'redraw_keys',
        'renumber_keys',
        'reselect_key',
        'view',
    ],
    'key_config_callbacks': ['allow_abort', 'color', 'custom_color', 'dont_repeat', 'name_modified', 'remove'],
    'key_grid_ports': [
        'check_syntax',
        'dashboard',
        'default_color',
        'grid',
        'hint',
        'key_config',
        'keys',
        'profiles',
        'pump',
        'rotate',
        'scale',
        'scripts',
        'session',
        'transfer',
        'view',
    ],
    'key_grid_callbacks': ['click', 'drag_release', 'drag_start', 'open_dpp', 'page_minus', 'page_plus', 'rotate'],
}


PORTS = {
    'connect_ports': ConnectPorts,
    'save_ports': SavePorts,
    'fw_gate_ports': FwGatePorts,
    'msc_wait': MscWait,
    'header_editor_deps': HeaderEditorDeps,
    'dashboard_callbacks': DashboardCallbacks,
    'profile_list_ports': ProfileListPorts,
    'profiles_callbacks': ProfilesCallbacks,
    'transfer_callbacks': TransferCallbacks,
    'script_editor_ports': ScriptEditorPorts,
    'script_editor_callbacks': ScriptEditorCallbacks,
    'key_config_ports': KeyConfigPorts,
    'key_config_callbacks': KeyConfigCallbacks,
    'key_grid_ports': KeyGridPorts,
    'key_grid_callbacks': KeyGridCallbacks,
}


DEPS = {'connect_ports': ConnectDeps, 'save_ports': SaveDeps}
SUBRECORDS = {
    'connect_ports': (TkGridView,),
    'save_ports': (TkGridView,),
    'profile_list_ports': (TkProfileDialogs,),
    'script_editor_ports': (TkScriptEditorView,),
    'key_config_ports': (TkKeyConfigView, TkColorPicker),
    'key_grid_ports': (TkKeyGridView, TkProfilePanel, TkKeyPanel, TkScriptPanel, TkSession),
}


def _leaf_fields(builder: str) -> set[str]:
    """A ports record's field names, with its ``deps`` record's fields in place of ``deps``.

    For a builder in ``SUBRECORDS`` the fields of its records are added as well.
    """
    names: set[str] = set()
    for item in dataclasses.fields(PORTS[builder]):
        if item.name == 'deps':
            names |= {dep.name for dep in dataclasses.fields(DEPS[builder])}
        else:
            names.add(item.name)
    for record in SUBRECORDS.get(builder, ()):
        names |= {sub.name for sub in dataclasses.fields(record)}
    return names


@pytest.mark.parametrize('builder', list(FIELDS))
def test_the_runner_checks_every_port_field(builder: str) -> None:
    """A field added to a ports or deps record needs a wiring check."""
    assert _leaf_fields(builder) <= set(FIELDS[builder])


@pytest.fixture(scope='module')
def wiring(tmp_path_factory: pytest.TempPathFactory) -> dict[str, dict[str, bool]]:
    out = tmp_path_factory.mktemp('wiring') / 'wiring.json'
    result = subprocess.run(
        [sys.executable, str(RUNNER), str(out)], capture_output=True, text=True, timeout=RUN_TIMEOUT_S, check=False
    )
    assert result.returncode == 0, result.stderr
    return json.loads(out.read_text(encoding='utf-8'))


@pytest.mark.parametrize('builder', list(FIELDS))
def test_every_field_is_checked(builder: str, wiring: dict[str, dict[str, bool]]) -> None:
    assert sorted(wiring[builder]) == FIELDS[builder]


@pytest.mark.parametrize('builder', list(FIELDS))
def test_every_field_carries_the_real_callable(builder: str, wiring: dict[str, dict[str, bool]]) -> None:
    assert [name for name, ok in wiring[builder].items() if not ok] == []
