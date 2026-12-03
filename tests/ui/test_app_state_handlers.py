"""Every GUI handler that reads or writes ``APP_STATE`` runs in the real GUI (step 7.5a).

``handler_runner.py`` builds the GUI (``tk_gui``) once in a subprocess,
drives each handler through the GUI's own globals with dialogs and the device
layer stubbed, and writes what each step read back through ``APP_STATE``.
These tests check those outcomes; they hold no widget-tree goldens, so they
are the same on every platform. A ``NameError`` or ``AttributeError`` from a
missed rename stops the runner and fails ``test_runner_finished``.

``test_every_app_state_handler_ran`` scans the GUI source for functions that
use ``APP_STATE`` and checks that each one ran, so a new handler needs a step.
"""

import ast
import json
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path

import pytest
from handler_runner import GUI_SOURCE, STEPS

from dpconfig.entrypoints.tk import key_config_flow, key_grid_flow, profile_list_flow, script_editor_flow


pytestmark = pytest.mark.gui

RUNNER = Path(__file__).resolve().parent / 'handler_runner.py'
RUN_TIMEOUT_S = 180

_STARTUP = {
    'device_type': 'unknown',
    'connection_type': 'unknown',
    'profiles': [],
    'root_folder': '',
    'skipped_paths': 0,
    'display': '<---- Press to connect',
}
_UPDATE_TEXTS = ['This app (1.2.3): Checking...', 'This app (1.2.3): Up to date']
_UI_START = {
    'selected_key': None,
    'last_rgb': [238, 130, 238],
    'drag': [None, None],
    'expansion_page': 0,
    'notices': [False, False],
    'editor': [0.0, []],
}
_PRO = ['Coding', 'Media', 'Gaming']
_DP20 = ['Default', 'Photoshop']
_NOT_FOUND = {
    'title': 'Info',
    'message': (
        'duckyPad not found!\n\n* Use Upper USB Port\n\n* Ensure not in Bluetooth Mode\n\n'
        '* Try Another Cable\n\n* Try an USB Hub\n\nClick OK to Select a Local Folder'
    ),
}
_MADE_FROM = (
    'Which duckyPad model was this backup made from?\n\n'
    'Press YES for duckyPad Pro (2024)\n\nPress NO for OG duckyPad (2020)'
)
_USE_ON = (
    'Which duckyPad are you planning to use this backup on?\n\n'
    'Press YES for duckyPad Pro (2024)\n\nPress NO for OG duckyPad (2020)'
)
_CARD = {'device_type': 'dp24', 'connection_type': 'local_dir', 'root_folder': 'card', 'skipped_paths': 10}
# Step 8.1 (B11): one attack, under the lock's grab; nothing ran, asked or raised.
_ATTACK_REFUSED = {'attacks': ['.input_lock'], 'attack_errors': [], 'free': True, 'dialogs': []}

EXPECTED: Mapping[str, Mapping[str, object]] = {
    'startup': {**_STARTUP, 'stdlib_loaded': True, 'ui': _UI_START, 'dialogs': [], 'update_texts': _UPDATE_TEXTS},
    'connect_not_found_cancel': {
        **_STARTUP,
        'dialogs': ['askokcancel'],
        'dialog_args': [['askokcancel', [], _NOT_FOUND]],
    },
    'connect_device_error': {
        **_STARTUP,
        'dialogs': ['showerror'],
        'dialog_args': [['showerror', [], {'title': 'Connect failed', 'message': 'no answer'}]],
    },
    'connect_local_folder': {
        'device_type': 'dp20',
        'connection_type': 'local_dir',
        'profiles': _DP20,
        'root_folder': 'dp20_typical',
        'dp20_key_name_limit': True,
        'hidden_keys': [3, 7, 11, 15, 19],
        'encoders_shown': False,
        'expansion_shown': False,
        'expansion_tease_shown': True,
        'dialogs': ['askokcancel', 'askdirectory', 'askyesno', 'askyesno'],
        'dialog_args': [
            ['askokcancel', [], _NOT_FOUND],
            ['askdirectory', [], {}],
            ['askyesno', [], {'title': None, 'message': _MADE_FROM}],
            ['askyesno', [], {'title': None, 'message': _USE_ON}],
        ],
        'selected_rows': [0],
    },
    'connect_dp20': {
        'device_type': 'dp20',
        'connection_type': 'hidmsg',
        'profiles': _DP20,
        'root_is_hid_dump': True,
        'selected_rows': [0],
        'hidden_keys': [3, 7, 11, 15, 19],
        'encoders_shown': False,
        'expansion_shown': False,
        'expansion_tease_shown': True,
        'dialogs': [],
    },
    'connect_pro_storage_timeout': {
        'device_type': 'dp20',
        'connection_type': 'hidmsg',
        'profiles': _DP20,
        'dp20_key_name_limit': True,
        'hidden_keys': [3, 7, 11, 15, 19],
        'encoders_shown': False,
        'expansion_shown': False,
        'expansion_tease_shown': True,
        'dialogs': ['showinfo'],
    },
    'connect_pro': {
        'device_type': 'dp24',
        'connection_type': 'usbmsc',
        'profiles': _PRO,
        'root_folder': 'pro_typical',
        'on_worker': [True, True],
        'selected_rows': [0],
        'hidden_keys': [],
        'encoders_shown': True,
        'expansion_shown': True,
        'expansion_tease_shown': False,
        'dialogs': [],
    },
    'connect_dp20_dump_fails': {
        'device_type': 'dp24',
        'connection_type': 'usbmsc',
        'profiles': _PRO,
        'hidden_keys': [],
        'encoders_shown': True,
        'expansion_shown': True,
        'expansion_tease_shown': False,
        'dialogs': ['showerror'],
    },
    'profile_list_edits': {
        'add': ['Coding', 'New', 'Media', 'Gaming'],
        'add_selected': 1,
        'dupe': ['Coding', 'New', 'Dup', 'Media', 'Gaming'],
        'dupe_selected': 2,
        'rename': ['Coding', 'New', 'Ren', 'Media', 'Gaming'],
        'rename_selected': 2,
        'up': ['Coding', 'Ren', 'New', 'Media', 'Gaming'],
        'up_selected': 1,
        'down': ['Coding', 'New', 'Ren', 'Media', 'Gaming'],
        'down_selected': 2,
        'remove': ['Coding', 'New', 'Media', 'Gaming'],
        'remove_selected': 2,
        'remove_declined': ['Coding', 'New', 'Media', 'Gaming'],
        'remove_new': _PRO,
        'rename_case_clash': _PRO,
        'rename_dot_clash': _PRO,
        'rename_own_case': ['cODING', 'Media', 'Gaming'],
        'rename_restored': _PRO,
        'dialogs': [*['askstring'] * 3, *['askyesno'] * 3, *['askstring'] * 4],
    },
    'profile_settings': {
        'bg_color': [1, 2, 3],
        'kd_color_before': [255, 255, 255],
        'kd_color_unchecked': None,
        'kd_color_rechecked': [1, 2, 3],
        'kd_color_picked': [4, 5, 6],
        'last_rgb_after_bg': [1, 2, 3],
        'last_rgb_after_kd': [1, 2, 3],
        'dialogs': ['askcolor', 'askcolor'],
    },
    'profile_toggles': {
        'dim_unused': [False, True],
        'upper_halfstep': [True, False],
        'lower_halfstep': [True, False],
        'landscape': [True, False],
        'halfstep_notice_before': False,
        'halfstep_notice_after': True,
        'dialogs': ['showinfo'],
    },
    'key_edits': {
        'name_before': 'Copy',
        'selected_key': 0,
        'name_after': 'Hello',
        'color_picked': [7, 8, 9],
        'last_rgb_after_pick': [7, 8, 9],
        'color_unchecked': None,
        'color_rechecked': [7, 8, 9],
        'last_rgb_after_click': [7, 8, 9],
        'allow_abort_before': True,
        'allow_abort_after': False,
        'dont_repeat_before': False,
        'dont_repeat_after': True,
        'dialogs': ['askcolor'],
    },
    'key_scripts': {
        'script': 'STRING hi\n',
        'script_on_release': 'STRING bye\n',
        'release_box_before': 'STRING released',
        'press_box_after': 'STRING hi',
        'syntax_checked': True,
        'edit_time_set': True,
        'onrelease_notice': [False, True],
        'checked_listing': ['STRING bye', ''],
        'skipped_same_listing': True,
        'dialogs': ['showinfo'],
    },
    'script_box_events': {'stored': ['STRING one\n', 'STRING two\n'], 'modified_flags': [False, False], 'dialogs': []},
    'key_name_events': {'names': [['One', ''], ['Two', 'Line']], 'modified_flags': [False, False], 'dialogs': []},
    'key_add_remove': {
        'empty_before': True,
        'added_name': 'NewKey',
        'added_index': 3,
        'empty_after': True,
        'dialogs': [],
    },
    'drag_key': {
        'slot5_empty_before': True,
        'slot0_empty': True,
        'slot5_name': 'Hello',
        'slot5_index': 6,
        'drag_started': [0, 5],
        'drag_released': [None, None],
        'selected_after': 5,
        'dialogs': [],
    },
    'key_slot_events': {
        'clicked': 5,
        'moves': [[[5, 6], 'Hello', True, 6], [[6, 5], 'Hello', True, 5]],
        'drag_after': [None, None],
        'dialogs': [],
    },
    'expansion_paging': {
        'selected_before': 5,
        'pages': [3, 0, 1],
        'labels': ['Module 4', 'Module 1', 'Module 2'],
        'selected_after': None,
        'page_after_select': 0,
        'dialogs': [],
    },
    'expansion_drag': {
        'moves': [
            [[5, 43], 43],
            [[43, 5], 5],
            [[5, 51], 51],
            [[51, 5], 5],
            [[5, 59], 59],
            [[59, 5], 5],
            [[5, 67], 67],
            [[67, 5], 5],
        ],
        'shown': [[36, 43, 8], [44, 51, 8], [52, 59, 8], [60, 67, 8]],
        'key5': 'Hello',
        'page': 0,
        'dialogs': [],
    },
    'stdlib_fetch': {
        'stdlib_reloaded': True,
        'header_kept': True,
        'rechecks': [{'force': True}],
        'dialogs': ['askyesno'],
    },
    'header_editor': {
        'opened_with_header': True,
        'saved': ['  ', ''],
        'save_rechecks': [{'force': True}],
        'marked_after_save': False,
        'header_restored': True,
        'escape_rechecks': [{'force': True}],
        'marked_after_escape': True,
        'dialogs': [],
    },
    'export': {
        'zips': ['duckyPad_Profile_Coding.zip', 'duckyPad_Profile_Gaming.zip', 'duckyPad_Profile_Media.zip'],
        'display': 'Done!',
        'dialogs': ['askdirectory', 'askyesno'],
    },
    'import': {
        'refused_added': 0,
        'added': 1,
        'name': 'Coding',
        'renamed_key_kept': 'Hello',
        'dialogs': ['showinfo', 'askopenfilename', 'showerror', 'askstring', 'showinfo', 'askopenfilename'],
    },
    'save_local': {
        **_CARD,
        'profiles': ['Main', 'Copy2'],
        'display': 'Done!',
        'card_has_main': True,
        'card_has_copy2': True,
        'skipped_kept': True,
        'dialogs': ['askyesno', 'askstring', 'showwarning'],
    },
    'save_declined_delete': {
        **_CARD,
        'profiles': ['Main'],
        'display': 'Save cancelled',
        'card_has_main': True,
        'card_has_copy2': True,
        'skipped_kept': True,
        'dialogs': ['askyesno', 'askyesno'],
        'dialog_options': [{'icon': 'warning', 'default': 'no'}],
    },
    'save_confirmed_delete': {
        **_CARD,
        'profiles': ['Main'],
        'display': 'Done!',
        'card_has_main': True,
        'card_has_copy2': False,
        'skipped_kept': True,
        'dialogs': ['askyesno'],
    },
    'busy_save': {
        **_ATTACK_REFUSED,
        'operations': ['Save'],
        'bells': 1,
        'scans': 0,
        'display': 'Done!',
        'root_folder': 'busy_save',
        'same_profiles': True,
        'profiles': _PRO,
        'same_model': True,
        'same_text': True,
        'card_is_model': True,
        'window_exists': True,
        'edits_reach_model': [True, True],
    },
    'busy_compile': {
        **_ATTACK_REFUSED,
        'operation_and_compiled': [['Save', 1]],
        'bells': 1,
        'scans': 0,
        'display': 'Done!',
        'same_profiles': True,
        'same_model': True,
        'card_is_model': True,
        'edits_reach_model': [True, True],
    },
    'busy_connect': {
        **_ATTACK_REFUSED,
        'dialogs': ['askyesno'],
        'bells': 0,
        'on_worker': [True],
        'close_question': [
            {
                'title': 'Still working',
                'message': 'Closing now can leave the duckyPad or a file half written. Changes that are not saved are lost.\n\nClose anyway?',
                'icon': 'warning',
                'default': 'no',
            }
        ],
        'ends_process': True,
        'scans': 1,
        'profiles': _DP20,
        'root_is_hid_dump': True,
        'is_hid_dp20': True,
        'old_card_kept': True,
    },
    'busy_back_up': {
        **_ATTACK_REFUSED,
        'scans': 0,
        'edits_before': [True, True],
        'on_worker': [True],
        'display': 'Done!',
        'root_folder': 'busy_back_up',
        'card_is_model': True,
    },
    'busy_error': {
        'raised': 'TreeWriteError',
        'free_after_error': True,
        'edits_before': [True, True],
        'display': 'Done!',
        'card_is_model': True,
        'free': True,
        'dialogs': [],
    },
    'busy_export': {
        **_ATTACK_REFUSED,
        'operations': ['Export'],
        'bells': 1,
        'scans': 0,
        'display': 'Done!',
        'same_profiles': True,
        'same_model': True,
        'zips': ['duckyPad_Profile_Coding.zip', 'duckyPad_Profile_Media.zip'],
        'zipped_on_worker': [True, True],
        'dialogs': ['askyesno'],
    },
    'busy_import': {
        **_ATTACK_REFUSED,
        'bells': 0,
        'scans': 0,
        'on_worker': [True],
        'others_kept': True,
        'added': 'Coding',
        'dialogs': ['showinfo', 'askopenfilename'],
    },
    'busy_pick': {'picked_then_grab': [-1, '.input_lock'], 'free': True, 'dialogs': []},
    'busy_queued_click': {
        'selection': [0],
        'selected_key': 0,
        'edits_reach_model': [True, True],
        'others_kept': True,
        'display': 'Done!',
        'dialogs': [],
    },
    'stdlib_wait': {
        'pumped_in': ['Save', 'Export'],
        'display': 'Done!',
        'card_is_model': True,
        'zips': 1,
        'free': True,
        'dialogs': ['askyesno'],
    },
    'unsaved_close': {
        'asked_after_looking': [],
        'name_stored': 'Typed',
        'script_stored': True,
        'header_stored': 'VAR typed = 1',
        'questions': [
            *[['Unsaved changes', 'Some changes are not saved.\n\nClose without saving?', 'no']] * 3,
            [None, None, None],  # the export's "See the Files?", with positional arguments
            ['Unsaved changes', 'Some changes are not saved.\n\nClose without saving?', 'no'],
        ],
        'closed': [False, True, True, False, False, True, False],
        'dialogs': ['askyesno'] * 6,
    },
    'unsaved_connect': {
        'scans_then_model_and_status_kept': [0, True, True],
        'scanned_in': ['Connect'],
        'grabs': ['.input_lock'] * 3,
        'script_stored': True,
        'question': [
            'Unsaved changes',
            'Some changes are not saved. Connecting replaces them.\n\nConnect without saving?',
        ],
        'dialogs': ['askyesno'] * 3 + ['askokcancel'],
    },
    'dp20_key_name': {
        'box': 'One',
        'after_click': ['One', 'ProLineTwo'],
        'after_edit': ['New', 'ProLineTwo'],
        'dialogs': [],
    },
    'repeat_func': {
        'applied': [None, None],
        'applied_later': ['Save'],
        'checked': [False, True, False],
        'rearmed': [[500, 'repeat_func']] * 3,
        'dialogs': [],
    },
    'backups': {
        'opened': [['open', True], ['xdg-open', True], ['open_url_safe', True]],
        'dialogs': ['showinfo', 'showinfo', 'showinfo'],
    },
}


@pytest.fixture(scope='module')
def run_result(tmp_path_factory: pytest.TempPathFactory) -> tuple[subprocess.CompletedProcess[str], dict[str, object]]:
    """Run every step once; the runner and the steps' JSON."""
    base = tmp_path_factory.mktemp('handlers')
    out = base / 'result.json'
    work = base / 'work'
    work.mkdir()
    result = subprocess.run(
        [sys.executable, str(RUNNER), str(out), str(work)],
        capture_output=True,
        text=True,
        timeout=RUN_TIMEOUT_S,
        check=False,
    )
    payload = json.loads(out.read_text(encoding='utf-8')) if out.exists() else {}
    return result, payload


def _steps(run_result: tuple[subprocess.CompletedProcess[str], dict[str, object]]) -> dict[str, dict[str, object]]:
    steps = run_result[1].get('steps', {})
    assert isinstance(steps, dict)
    return steps


def test_runner_finished(run_result: tuple[subprocess.CompletedProcess[str], dict[str, object]]) -> None:
    result, _ = run_result
    assert result.returncode == 0, f'handler runner failed:\n{result.stderr[-6000:]}'


def test_every_step_has_expectations() -> None:
    assert [name for name, _ in STEPS] == list(EXPECTED)


@pytest.mark.parametrize('name', list(EXPECTED))
def test_step_outcome(name: str, run_result: tuple[subprocess.CompletedProcess[str], dict[str, object]]) -> None:
    steps = _steps(run_result)
    assert name in steps, f'step {name} did not run:\n{run_result[0].stderr[-6000:]}'
    observed = steps[name]
    assert observed['unused_answers'] == [], f'{name} scripted answers no dialog asked for'
    actual = {key: observed.get(key) for key in EXPECTED[name]}
    assert actual == dict(EXPECTED[name])


def app_state_handlers(source: Path) -> set[str]:
    """Names of the functions in ``source`` whose body mentions ``APP_STATE``."""
    tree = ast.parse(source.read_text(encoding='utf-8'))
    return {
        node.name
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
        and any(isinstance(inner, ast.Name) and inner.id == 'APP_STATE' for inner in ast.walk(node))
    }


def test_every_app_state_handler_ran(run_result: tuple[subprocess.CompletedProcess[str], dict[str, object]]) -> None:
    handlers = app_state_handlers(GUI_SOURCE)
    assert len(handlers) >= 25, 'the APP_STATE scan found too few handlers; did the source move?'
    called_names = run_result[1].get('called', [])
    assert isinstance(called_names, list)
    called = {str(name) for name in called_names}
    assert sorted(handlers - called) == []


def test_every_profile_list_flow_function_ran(
    run_result: tuple[subprocess.CompletedProcess[str], dict[str, object]],
) -> None:
    """Step 7.9b: the profile-list wrappers reach every ``profile_list_flow`` function in the real GUI."""
    called_names = run_result[1].get('called', [])
    assert isinstance(called_names, list)
    called = {str(name) for name in called_names}
    expected = {'profile_list_flow.' + name for name in profile_list_flow.__all__}
    assert sorted(expected - called) == []


def test_every_script_editor_flow_function_ran(
    run_result: tuple[subprocess.CompletedProcess[str], dict[str, object]],
) -> None:
    """Step 7.9c: the script editor's wrappers reach every ``script_editor_flow`` function in the real GUI."""
    called_names = run_result[1].get('called', [])
    assert isinstance(called_names, list)
    called = {str(name) for name in called_names}
    expected = {'script_editor_flow.' + name for name in script_editor_flow.__all__}
    assert sorted(expected - called) == []


def test_every_key_config_flow_function_ran(
    run_result: tuple[subprocess.CompletedProcess[str], dict[str, object]],
) -> None:
    """Step 7.9d: the Key Config wrappers reach every ``key_config_flow`` function in the real GUI."""
    called_names = run_result[1].get('called', [])
    assert isinstance(called_names, list)
    called = {str(name) for name in called_names}
    expected = {'key_config_flow.' + name for name in key_config_flow.__all__}
    assert sorted(expected - called) == []


def test_every_key_grid_flow_function_ran(
    run_result: tuple[subprocess.CompletedProcess[str], dict[str, object]],
) -> None:
    """Step 7.9e: the key grid wrappers reach every ``key_grid_flow`` function in the real GUI."""
    called_names = run_result[1].get('called', [])
    assert isinstance(called_names, list)
    called = {str(name) for name in called_names}
    expected = {'key_grid_flow.' + name for name in key_grid_flow.__all__}
    assert sorted(expected - called) == []
