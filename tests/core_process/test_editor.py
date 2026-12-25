"""F2 phase 3: the editor commands drive the four editor flows and the header check, through messages only.

A fake peer opens a copy of a profile folder (the real adapters: a local
folder reaches no device), then sends edits and reads the ``State`` after each.
The text rule: a script or key name as CodeMirror delivers it (no trailing line
break) leaves the model and the "unsaved" result exactly as a text box that adds
one trailing line break (``script_editor_fakes``) does through the flow run directly.
"""

import shutil
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from key_config_fakes import FakeKeyConfigView, make_key_config_run
from profile_support import TREES
from script_editor_fakes import make_script_editor_run

from core_process.core_support import Peer
from dpconfig.domain.duck_objs import dp_key
from dpconfig.entrypoints.core_process.core import build_core, start_settings
from dpconfig.entrypoints.core_process.editor import NOTHING_TO_EDIT_TEXT
from dpconfig.entrypoints.core_process.operations import Adapters
from dpconfig.entrypoints.core_process.protocol import AppSettings
from dpconfig.entrypoints.core_process.transport import LineWriter
from dpconfig.service_layer import key_config_flow, script_editor_flow
from dpconfig.service_layer.app_config import AppConfig, default_library_root
from dpconfig.service_layer.app_state import AppState


CODING_KEYS = (0, 1, 3, 4, 19, 20, 21, 22, 23, 24, 25, 36, 43, 67)  # pro_typical's profile_Coding


class Ui:
    """The peer as a UI: each command waits for its reply; questions are answered from ``answers``, in order."""

    def __init__(self, peer: Peer) -> None:
        self.peer = peer
        self.cid = 0
        self.asked: list[tuple[str, str | None]] = []
        self.messages: list[str | None] = []  # each question's text, in the order of ``asked``
        self.state: dict[str, Any] = {}

    def cmd(self, name: str, answers: tuple[object, ...] = (), /, **fields: object) -> dict[str, Any]:
        """Send command ``name``; returns its reply. ``self.state`` is the last state before it."""
        self.cid += 1
        self.peer.send({'type': 'cmd', 'id': self.cid, 'command': {'name': name, **fields}})
        pending = list(answers)
        while True:
            message = self.peer.recv()
            match message['type']:
                case 'state':
                    self.state = message
                case 'question':
                    self.asked.append((message['kind'], message['title']))
                    self.messages.append(message['message'])
                    self.peer.answer(message['id'], pending.pop(0))
                case 'reply' if message['id'] == self.cid:
                    assert not pending, f'unasked answers left: {pending}'
                    return message

    def ok(self, name: str, answers: tuple[object, ...] = (), /, **fields: object) -> dict[str, Any]:
        reply = self.cmd(name, answers, **fields)
        assert reply['ok'], reply
        return self.state

    def target(self, *, tab: bool = True) -> dict[str, object]:
        """The selection a text is typed for, from the last state."""
        target = {'profile': self.state['selected_profile'], 'slot': self.state['selected_key']}
        return {**target, 'tab': self.state['tab']} if tab else target

    def script(self, text: str) -> dict[str, Any]:
        return self.ok('store_script', text=text, **self.target())

    def name(self, text: str) -> dict[str, Any]:
        return self.ok('rename_key', text=text, **self.target(tab=False))

    @property
    def app(self) -> AppState:
        return self.peer.core.app

    def key(self, slot: int) -> dp_key:
        """The model's key in ``slot`` of the first profile."""
        key = self.app.session.profiles[0].keylist[slot]
        assert key is not None
        return key

    def slots(self) -> dict[int, dict[str, Any]]:
        return {key['slot']: key for key in self.state['profile']['keys']}


@pytest.fixture
def make_ui(tmp_path: Path) -> Iterator[Callable[..., Ui]]:
    peers: list[Peer] = []

    def make(tree: str | None = None, *, pro: bool = True) -> Ui:
        """A core with ``tree`` open, as the model it is for (dpc-7yv): a Pro tree, or with ``pro`` False a 2020's."""
        tree = tree or ('pro_typical' if pro else 'dp20_typical')
        target = tmp_path / f'{tree}_{len(peers)}'
        shutil.copytree(TREES / tree, target)

        def build(writer: LineWriter, app: AppState) -> Any:
            return build_core(writer, app, Adapters.real(AppConfig.from_env({})))

        peers.append(Peer(build=build))
        ui = Ui(peers[-1])
        ui.peer.hello()
        ui.ok('open_folder', (pro,), path=str(target))  # the "made from" answer
        return ui

    yield make
    for peer in peers:
        peer.close()


# --- the snapshot ----------------------------------------------------------------------------------


def test_after_a_load_the_first_profile_is_selected_and_its_keys_are_sent_without_scripts(
    make_ui: Callable[..., Ui],
) -> None:
    state = make_ui().state
    assert (state['editable'], state['max_profiles'], state['selected_profile']) == (True, 63, 0)
    assert state['profile']['name'] == 'Coding'
    assert tuple(key['slot'] for key in state['profile']['keys']) == CODING_KEYS
    assert (state['selected_key'], state['key_editor'], state['tab']) == (None, None, 'press')
    assert state['key_name_limit'] == 'landscape'  # profile_Coding is rotated
    assert 'script' not in str(state['profile']).replace('has_press_script', '').replace('has_release_script', '')
    copy = state['profile']['keys'][0]
    assert copy == {
        'slot': 0,
        'number': 1,
        'name': 'Copy',
        'name_line2': 'Text',
        'label': 'Copy\nText',
        'background': '#ee82ee',
        'foreground': 'black',
        'color': '#ee82ee',
        'allow_abort': True,
        'dont_repeat': False,
        'has_press_script': True,
        'has_release_script': True,
        'problems': 0,
    }
    assert state['profile']['bg_color'] == '#0a141e'
    assert state['user_header'].startswith('DEFINE HDR_DELAY 25')


def test_label_colour_is_the_grid_rule_and_an_encoder_shows_line_one_only(make_ui: Callable[..., Ui]) -> None:
    keys = make_ui().slots()
    assert (keys[1]['background'], keys[1]['foreground'], keys[1]['color']) == ('#0a141e', 'white', None)
    assert (keys[20]['label'], keys[20]['background'], keys[20]['foreground']) == ('VolUp', '#010203', 'white')


def test_on_a_2020_the_key_numbers_limits_and_slots_are_the_2020_ones(make_ui: Callable[..., Ui]) -> None:
    ui = make_ui(pro=False)
    state = ui.state
    assert (state['device_model'], state['max_profiles'], state['key_name_limit']) == ('dp20', 31, 'dp20')
    keys = ui.slots()
    assert (keys[0]['number'], keys[4]['number'], keys[18]['number']) == (1, 4, 15)
    assert 3 not in state['visible_slots']
    assert 20 not in state['visible_slots']
    reply = ui.cmd('select_key', slot=3)  # Pro column 4: not on a 2020's grid
    assert reply['error']['code'] == 'invalid'


def test_every_edit_is_invalid_until_a_load(make_peer_plain: Peer) -> None:
    ui = Ui(make_peer_plain)
    ui.peer.hello()
    reply = ui.cmd('store_header', text='x')
    assert reply['error'] == {'code': 'invalid', 'message': NOTHING_TO_EDIT_TEXT}
    assert ui.state['editable'] is False
    assert ui.app.session.settings.user_header_line_list == []


@pytest.fixture
def make_peer_plain() -> Iterator[Peer]:
    def build(writer: LineWriter, app: AppState) -> Any:
        return build_core(writer, app, Adapters.real(AppConfig.from_env({})))

    peer = Peer(build=build)
    yield peer
    peer.close()


def test_the_first_state_shows_the_start_settings_from_the_environment() -> None:
    """``DUCKYPAD_BACKUP_KEEP`` and ``DUCKYPAD_UI_SCALE`` reach ``State.settings``; unset, the defaults (F10, A4)."""
    config = AppConfig.from_env({'DUCKYPAD_BACKUP_KEEP': '3', 'DUCKYPAD_UI_SCALE': '1.5'})
    root = str(default_library_root())  # F8: the pad copies' folder, from the page's setting after start
    assert start_settings(config) == AppSettings(
        backup_keep=3, ui_scale=1.5, save_preview=True, deploy_preview=True, library_root=root
    )
    assert start_settings(AppConfig.from_env({})) == AppSettings(
        backup_keep=20, ui_scale=1.0, save_preview=True, deploy_preview=True, library_root=root
    )

    def build(writer: LineWriter, app: AppState) -> Any:
        return build_core(writer, app, Adapters.real(config), settings=start_settings(config))

    peer = Peer(build=build)
    try:
        peer.hello()
        peer.send({'type': 'cmd', 'id': 1, 'command': {'name': 'get_state'}})
        assert peer.recv_until_type('state')['settings'] == {
            'backup_keep': 3,
            'ui_scale': 1.5,
            'save_preview': True,
            'deploy_preview': True,
            'library_root': root,
        }
    finally:
        peer.close()


# --- profiles --------------------------------------------------------------------------------------


def test_profile_list_commands(make_ui: Callable[..., Ui]) -> None:
    ui = make_ui()
    assert ui.ok('select_profile', index=1)['profile']['name'] == 'Media'
    assert ui.ok('new_profile', new_name='New One')['profile_names'] == ['Coding', 'Media', 'New One', 'Gaming']
    assert ui.state['selected_profile'] == 2
    assert ui.state['unsaved'] is True
    assert ui.ok('rename_profile', new_name='media')['profile_names'][2] == 'New One'  # clash: nothing changes
    assert ui.ok('rename_profile', new_name='Fresh')['profile_names'][2] == 'Fresh'
    assert ui.ok('duplicate_profile', new_name='Copy')['profile_names'] == [
        'Coding',
        'Media',
        'Fresh',
        'Copy',
        'Gaming',
    ]
    assert ui.ok('move_profile', direction='up')['profile_names'] == ['Coding', 'Media', 'Copy', 'Fresh', 'Gaming']
    assert ui.state['selected_profile'] == 2
    ui.ok('remove_profile', (False,))
    assert ui.state['profile_names'] == ['Coding', 'Media', 'Copy', 'Fresh', 'Gaming']
    ui.ok('remove_profile', (True,))
    assert ui.asked[-2:] == [('askyesno_warning', 'Remove profile')] * 2
    assert (ui.state['profile_names'], ui.state['selected_profile']) == (['Coding', 'Media', 'Fresh', 'Gaming'], 2)
    assert ui.cmd('select_profile', index=4)['error']['code'] == 'invalid'


def test_removing_the_last_row_selects_the_previous_row(make_ui: Callable[..., Ui]) -> None:
    ui = make_ui()
    ui.ok('select_profile', index=2)
    ui.ok('select_key', slot=6)
    state = ui.ok('remove_profile', (True,))
    assert (state['profile_names'], state['selected_profile'], state['profile']['name']) == (
        ['Coding', 'Media'],
        1,
        'Media',
    )
    assert (state['selected_key'], state['key_editor']) == (None, None)


def test_removing_the_only_profile_selects_nothing(make_ui: Callable[..., Ui]) -> None:
    ui = make_ui()
    ui.ok('remove_profile', (True,))
    ui.ok('remove_profile', (True,))
    state = ui.ok('remove_profile', (True,))
    assert (state['profile_names'], state['selected_profile'], state['profile']) == ([], None, None)
    assert (state['selected_key'], state['key_editor'], state['key_name_limit']) == (None, None, None)


def test_move_profile_to_selects_the_source_and_shifts_it(make_ui: Callable[..., Ui]) -> None:
    ui = make_ui()
    ui.ok('select_key', slot=6)
    state = ui.ok('move_profile_to', source=2, target=0)
    assert (state['profile_names'], state['selected_profile']) == (['Gaming', 'Coding', 'Media'], 0)
    assert (state['selected_key'], state['unsaved']) == (None, True)
    state = ui.ok('move_profile_to', source=0, target=2)
    assert (state['profile_names'], state['selected_profile']) == (['Coding', 'Media', 'Gaming'], 2)
    assert ui.ok('move_profile_to', source=1, target=1)['selected_profile'] == 1
    assert ui.cmd('move_profile_to', source=0, target=3)['error']['code'] == 'invalid'
    assert ui.cmd('move_profile_to', source=-1, target=0)['error']['code'] == 'invalid'
    assert (ui.state['profile_names'], ui.state['selected_profile']) == (['Coding', 'Media', 'Gaming'], 1)


def test_profile_settings(make_ui: Callable[..., Ui]) -> None:
    ui = make_ui()
    profile = ui.ok('set_profile_color', color='#102030')['profile']
    assert profile['bg_color'] == '#102030'
    assert ui.ok('set_keydown_color_enabled', enabled=False)['profile']['kd_color'] is None
    assert ui.ok('set_keydown_color', color='#ABCDEF')['profile']['kd_color'] is None  # the box is off
    assert ui.ok('set_keydown_color_enabled', enabled=True)['profile']['kd_color'] == '#102030'  # the last colour
    assert ui.ok('set_keydown_color', color='#ABCDEF')['profile']['kd_color'] == '#abcdef'
    assert ui.ok('set_dim_unused', value=True)['profile']['dim_unused'] is True
    profile = ui.ok('set_halfstep', upper=False, lower=True)['profile']
    assert (profile['upper_halfstep'], profile['lower_halfstep']) == (False, True)
    ui.ok('set_halfstep', upper=True, lower=True)
    assert ui.asked == [('askyesno', None)]  # the model question only: no half-step notice
    state = ui.ok('set_landscape', value=False)
    assert (state['profile']['landscape'], state['key_name_limit']) == (False, 'portrait')
    assert ui.cmd('set_profile_color', color='#12345')['error']['code'] == 'bad_message'


# Each profile edit that redraws the profile (``key_grid_flow.refresh_profile``), with its fields and answers.
PROFILE_EDITS: dict[str, tuple[dict[str, object], tuple[object, ...]]] = {
    'new_profile': ({'new_name': 'Fresh'}, ()),
    'duplicate_profile': ({'new_name': 'Twin'}, ()),
    'rename_profile': ({'new_name': 'Fresh'}, ()),
    'move_profile': ({'direction': 'down'}, ()),
    'move_profile_to': ({'source': 0, 'target': 2}, ()),
    'remove_profile': ({}, (True,)),
    'set_profile_color': ({'color': '#102030'}, ()),
    'set_keydown_color_enabled': ({'enabled': False}, ()),
    'set_keydown_color': ({'color': '#102030'}, ()),
    'set_dim_unused': ({'value': False}, ()),
}


@pytest.mark.parametrize('name', PROFILE_EDITS)
def test_a_profile_edit_clears_the_key_selection_so_the_script_panel_hides(
    make_ui: Callable[..., Ui], name: str
) -> None:
    """P15 (B67): no key stays selected, so ``key_editor`` is None and the UI shows no key settings or script."""
    ui = make_ui()
    ui.ok('set_keydown_color_enabled', enabled=True)  # the key-down colour is live for ``set_keydown_color``
    assert ui.ok('select_key', slot=0)['key_editor']['exists'] is True
    fields, answers = PROFILE_EDITS[name]
    state = ui.ok(name, answers, **fields)
    assert (state['selected_key'], state['key_editor']) == (None, None)
    assert state['profile'] is not None  # a profile is shown, with no key of it selected


def test_the_encoder_boxes_and_a_refused_edit_keep_the_key_selection(make_ui: Callable[..., Ui]) -> None:
    """The flows redraw nothing for these (``profile_list_flow.set_halfstep``, a clashing name, No to Remove)."""
    ui = make_ui()
    ui.ok('select_key', slot=0)
    for name, answers, fields in (
        ('set_halfstep', (), {'upper': True, 'lower': False}),
        ('rename_profile', (), {'new_name': 'media'}),
        ('remove_profile', (False,), {}),
    ):
        state = ui.ok(name, answers, **fields)
        assert (state['selected_key'], state['key_editor']['exists']) == (0, True), name


def test_remove_profile_asks_a_warning_and_no_keeps_the_profile(make_ui: Callable[..., Ui]) -> None:
    """D15, P8 (B40): the question names the profile; a warning has No as its default (the UI focuses No)."""
    ui = make_ui()
    state = ui.ok('remove_profile', (False,))
    assert ui.asked[-1] == ('askyesno_warning', 'Remove profile')
    assert ui.messages[-1] == 'Remove profile "Coding" and all its keys?\n\nUndo (Ctrl+Z) brings it back.'
    assert (state['profile_names'], state['selected_profile'], state['unsaved']) == (
        ['Coding', 'Media', 'Gaming'],
        0,
        False,
    )
    state = ui.ok('remove_profile', (True,))
    assert (state['profile_names'], state['selected_profile'], state['unsaved']) == (['Media', 'Gaming'], 0, True)


# --- keys ------------------------------------------------------------------------------------------


def test_selecting_a_key_sends_its_name_and_the_shown_script_and_checks_it(make_ui: Callable[..., Ui]) -> None:
    ui = make_ui()
    state = ui.ok('select_key', slot=0)
    assert state['selected_key'] == 0
    assert state['key_editor'] == {
        'slot': 0,
        'exists': True,
        'name_text': 'Copy\nText',
        'script': 'CONTROL c',
        'check': {'ok': True, 'text': 'Valid', 'line': None},
    }
    state = ui.ok('select_tab', tab='release')
    assert ('showinfo', 'howdy!') not in ui.asked
    assert (state['tab'], state['key_editor']['script']) == ('release', 'STRING released')
    ui.ok('select_tab', tab='release')
    assert ui.ok('select_key', slot=1)['tab'] == 'press'
    state = ui.ok('select_key', slot=2)
    assert state['key_editor'] == {'slot': 2, 'exists': False, 'name_text': '', 'script': '', 'check': None}


def test_a_syntax_error_is_marked_on_its_line(make_ui: Callable[..., Ui]) -> None:
    ui = make_ui()
    ui.ok('select_key', slot=0)
    ui.script('STRING ok\nNOT_A_COMMAND')
    check = ui.ok('check_script')['key_editor']['check']
    assert (check['ok'], check['line']) == (False, 2)
    assert ui.ok('check_script')['key_editor']['check'] == check  # the same listing is not checked again


def test_the_problem_counts_follow_the_scripts_and_the_header(make_ui: Callable[..., Ui]) -> None:
    ui = make_ui()

    def counts() -> tuple[int, int, int]:
        """Slot 0's problems, the profile's summed over its keys, and the profile's row."""
        keys = ui.slots()
        return (
            keys[0]['problems'],
            sum(key['problems'] for key in keys.values()),
            ui.state['profile_summaries'][0]['problems'],
        )

    summaries = ui.state['profile_summaries']
    assert len(summaries) == len(ui.state['profile_names'])
    assert (summaries[0]['bg_color'], summaries[0]['keys']) == ('#0a141e', len(CODING_KEYS))
    _, start, row = counts()  # Coding's key 68 uses the stdlib, which this core may not have
    assert row == start
    ui.ok('select_key', slot=0)
    ui.script('STRING ok\nNOT_A_COMMAND')
    ui.ok('select_tab', tab='release')
    ui.script('USE_UH')  # the loaded header compiles
    assert counts() == (1, start + 1, start + 1)
    ui.ok('store_header', text='BAD_LINE')  # key 5 uses the header too
    assert counts() == (2, start + 3, start + 3)
    ui.ok('store_header', text='FUN GREET()\nEND_FUN\nDEFINE HDR_DELAY 25')
    ui.script('')
    assert counts() == (1, start + 1, start + 1)
    assert ui.slots()[0]['has_release_script'] is False


def test_key_config_commands(make_ui: Callable[..., Ui]) -> None:
    ui = make_ui()
    ui.ok('select_key', slot=2)
    state = ui.name('New\nKey!\nthird')
    key = ui.slots()[2]
    assert (key['name'], key['name_line2'], key['number']) == ('New', 'Key!', 3)
    assert state['key_editor']['exists'] is True
    assert ui.name('')['profile'] == state['profile']  # an empty line 1 changes nothing
    ui.ok('set_key_color', color='#010101')
    assert (ui.slots()[2]['color'], ui.slots()[2]['foreground']) == ('#010101', 'white')
    ui.ok('set_key_custom_color', enabled=False)
    assert ui.slots()[2]['color'] is None
    ui.ok('set_key_custom_color', enabled=True)
    assert ui.slots()[2]['color'] == '#010101'  # the last picked colour
    ui.ok('set_allow_abort', value=True)
    ui.ok('set_dont_repeat', value=True)
    assert (ui.slots()[2]['allow_abort'], ui.slots()[2]['dont_repeat']) == (True, True)
    ui.ok('remove_key')
    assert 2 not in ui.slots()
    assert ui.state['key_editor']['exists'] is False


def test_on_a_2020_the_name_box_takes_line_one_and_the_key_keeps_its_line_two(make_ui: Callable[..., Ui]) -> None:
    """K3 (B50): the box shows line 1 only; a second typed line is dropped, the key's own line 2 stays."""
    ui = make_ui(pro=False)
    state = ui.ok('select_key', slot=1)  # 2020 key 2: "K2", line 2 "Second"
    assert (state['key_name_limit'], state['key_editor']['name_text']) == ('dp20', 'K2')
    ui.name('Mute\nLoud')
    assert (ui.key(1).name, ui.key(1).name_line2) == ('Mute', 'Second')
    ui.ok('select_profile', index=1)  # Photoshop: keys 1 and 15 only
    ui.ok('select_key', slot=1)
    ui.name('New\nTwo')
    new = ui.app.session.profiles[1].keylist[1]
    assert new is not None
    assert (new.name, new.name_line2) == ('New', '')  # a new key has no line 2


def test_a_drag_swaps_two_slots_and_selects_the_destination(make_ui: Callable[..., Ui]) -> None:
    ui = make_ui()
    copy, paste = ui.slots()[0]['name'], ui.slots()[1]['name']
    state = ui.ok('move_key', source=0, destination=1)
    assert (ui.slots()[0]['name'], ui.slots()[1]['name'], state['selected_key']) == (paste, copy, 1)
    ui.ok('move_key', source=1, destination=2)  # onto an empty slot
    assert (0 in ui.slots(), 1 in ui.slots(), ui.slots()[2]['name']) == (True, False, copy)
    assert ui.cmd('move_key', source=2, destination=44)['error']['code'] == 'invalid'  # module 2 is not shown


@pytest.mark.parametrize('hidden', [3, 20, 36], ids=['column-4', 'encoder', 'expansion'])
def test_b13_a_drag_on_a_2020_does_not_drop_on_a_slot_it_lacks(make_ui: Callable[..., Ui], hidden: int) -> None:
    """B13 (fixed in step 7.11): before, a key dragged there was lost on Save."""
    ui = make_ui(pro=False)
    before = ui.slots()
    assert ui.cmd('move_key', source=min(before), destination=hidden)['error']['code'] == 'invalid'
    assert ui.slots() == before


def test_pages_turn_and_wrap(make_ui: Callable[..., Ui]) -> None:
    ui = make_ui()
    assert set(range(36, 44)) <= set(ui.state['visible_slots'])
    assert ui.ok('turn_page', direction='previous')['expansion_page'] == 3
    assert set(range(60, 68)) <= set(ui.state['visible_slots'])
    assert 36 not in ui.state['visible_slots']
    assert ui.ok('turn_page', direction='next')['expansion_page'] == 0
    assert ui.ok('select_key', slot=36)['selected_key'] == 36


def test_the_header_is_stored_and_checked(make_ui: Callable[..., Ui]) -> None:
    ui = make_ui()
    state = ui.ok('store_header', text='DEFINE X 1\nBAD_LINE')
    assert state['user_header'] == 'DEFINE X 1\nBAD_LINE'
    assert (state['header_check']['ok'], state['header_check']['line']) == (False, 2)
    assert state['unsaved'] is True
    assert ui.ok('store_header', text='DEFINE X 1')['header_check']['ok'] is True


# --- the text rule ---------------------------------------------------------------------------------

# What a text box shows; CodeMirror delivers it as it is, the fakes' box adds one line break.
BOX_TEXTS = ('CONTROL v', 'CONTROL v\n', 'CONTROL v\n\n', '  \tCONTROL v', 'STRING a\nSTRING b', '', ' \n ')


def test_b86_a_blank_release_script_does_not_count_as_one(make_ui: Callable[..., Ui]) -> None:
    """B86: a loaded release script of only spaces and line breaks is no script."""
    ui = make_ui()
    ui.key(0).script_on_release = ' \n\n '
    ui.ok('select_key', slot=0)
    assert ui.slots()[0]['has_release_script'] is False


@pytest.mark.parametrize('release', [False, True], ids=['press', 'release'])
@pytest.mark.parametrize('box', BOX_TEXTS)
def test_a_script_from_codemirror_leaves_the_model_and_unsaved_as_the_flow_does(
    make_ui: Callable[..., Ui], box: str, *, release: bool
) -> None:
    core_ui = make_ui()
    flow_ui = make_ui()
    for ui in (core_ui, flow_ui):
        ui.ok('select_key', slot=1)
        if release:
            ui.ok('select_tab', tab='release')
    core_ui.script(box)
    run = make_script_editor_run(text=box, release_tab=release)
    script_editor_flow.store_edit(flow_ui.app, run.ports)  # the direct run: flow thread idle between commands
    core_key, flow_key = core_ui.key(1), flow_ui.key(1)
    assert (core_key.script, core_key.script_on_release) == (flow_key.script, flow_key.script_on_release)
    assert core_ui.app.session.has_unsaved_changes() == flow_ui.app.session.has_unsaved_changes()


def test_the_shown_script_sent_back_unchanged_is_not_unsaved(make_ui: Callable[..., Ui]) -> None:
    ui = make_ui()
    shown = ui.ok('select_key', slot=4)['key_editor']['script']
    assert ui.script(shown)['unsaved'] is False
    assert ui.script(shown + '\n')['unsaved'] is False  # CodeMirror's last empty line
    assert ui.script(shown + ' x')['unsaved'] is True


@pytest.mark.parametrize('box', ['Ab\ncd', 'Ab\ncd\n', 'Ab', 'Abcdefghij\nklmnopqrs\nthird', ' Ab \n'])
def test_a_key_name_from_the_ui_leaves_the_model_as_the_flow_does(make_ui: Callable[..., Ui], box: str) -> None:
    core_ui = make_ui()
    flow_ui = make_ui()
    for ui in (core_ui, flow_ui):
        ui.ok('select_key', slot=2)
    core_ui.name(box)
    run = make_key_config_run(FakeKeyConfigView(name=box), selected=(0,))  # the fake box adds the line break
    key_config_flow.rename_key(flow_ui.app, run.ports)
    core_key, flow_key = core_ui.key(2), flow_ui.key(2)
    assert (core_key.name, core_key.name_line2) == (flow_key.name, flow_key.name_line2)
    assert core_ui.app.session.has_unsaved_changes() == flow_ui.app.session.has_unsaved_changes()


def test_a_late_text_never_lands_on_another_tab_or_key(make_ui: Callable[..., Ui]) -> None:
    """A debounced text typed in On Release arrives after a key command showed On Press again: refused."""
    ui = make_ui()
    ui.ok('select_key', slot=0)
    typed_for = ui.ok('select_tab', tab='release') and ui.target()
    ui.ok('set_key_color', color='#010101')  # clicks the key again: On Press
    reply = ui.cmd('store_script', text='STRING late', **typed_for)
    assert reply['error']['code'] == 'invalid'
    assert (ui.key(0).script, ui.key(0).script_on_release) == ('CONTROL c\n', 'STRING released\n')  # as loaded
    reply = ui.cmd('rename_key', text='Late', profile=0, slot=1)
    assert reply['error']['code'] == 'invalid'
    assert ui.key(1).name == 'Paste'


# --- undo and redo of the model edits (owner round 2, items 20 and 35) ---------------------------------


def test_undo_puts_a_removed_key_back_with_its_scripts_and_selects_it(make_ui: Callable[..., Ui]) -> None:
    ui = make_ui()
    loaded = ui.slots()[0]
    ui.ok('select_key', slot=0)
    state = ui.ok('remove_key')
    assert (0 in ui.slots(), state['unsaved'], state['history']) == (False, True, {'undo': 'remove key', 'redo': None})
    state = ui.ok('undo')
    assert ui.slots()[0] == loaded
    assert (ui.key(0).script, ui.key(0).script_on_release) == ('CONTROL c\n', 'STRING released\n')
    assert (state['selected_key'], state['key_editor']['exists'], state['unsaved']) == (0, True, False)
    assert state['history'] == {'undo': None, 'redo': 'remove key'}
    assert ui.cmd('undo')['error']['code'] == 'invalid'
    state = ui.ok('redo')
    assert (0 in ui.slots(), state['history']) == (False, {'undo': 'remove key', 'redo': None})
    assert ui.cmd('redo')['error']['code'] == 'invalid'


def test_undo_swaps_the_last_swap_back(make_ui: Callable[..., Ui]) -> None:
    ui = make_ui()
    copy, paste = ui.slots()[0]['name'], ui.slots()[1]['name']
    assert ui.state['history'] == {'undo': None, 'redo': None}
    assert ui.ok('move_key', source=0, destination=1)['history']['undo'] == 'move key'
    state = ui.ok('undo')
    assert (ui.slots()[0]['name'], ui.slots()[1]['name'], state['selected_key']) == (copy, paste, 0)
    assert state['unsaved'] is False


def test_undo_goes_back_step_by_step_and_a_new_edit_clears_the_redo(make_ui: Callable[..., Ui]) -> None:
    ui = make_ui()
    ui.ok('select_key', slot=1)
    ui.ok('set_key_color', color='#010101')
    ui.ok('set_allow_abort', value=True)
    ui.ok('rename_profile', new_name='Renamed')
    assert ui.state['history']['undo'] == 'rename profile'
    ui.ok('undo')
    assert ui.state['profile_names'][0] == 'Coding'
    assert ui.ok('undo')['history'] == {'undo': 'key color', 'redo': 'allow abort'}
    assert ui.ok('undo')['unsaved'] is False
    ui.ok('redo')
    assert ui.ok('rename_key', text='Other', profile=0, slot=1)['history'] == {'undo': 'rename key', 'redo': None}


def test_a_key_made_on_an_empty_slot_goes_away_in_one_undo(make_ui: Callable[..., Ui]) -> None:
    """The draft name and every script typed into the new key are one step: the slot is empty again."""
    ui = make_ui()
    slot = next(slot for slot in ui.state['visible_slots'] if slot not in ui.slots())
    ui.ok('select_key', slot=slot)
    ui.ok('rename_key', text='Draft', profile=0, slot=slot)
    ui.ok('store_script', text='STRING h', profile=0, slot=slot, tab='press')
    state = ui.ok('store_script', text='STRING hi', profile=0, slot=slot, tab='press')
    assert (slot in ui.slots(), state['history']['undo']) == (True, 'new key')
    state = ui.ok('undo')
    assert (slot in ui.slots(), state['unsaved'], state['selected_key']) == (False, False, slot)
    ui.ok('redo')
    assert ui.key(slot).script == 'STRING hi\n'


@pytest.mark.parametrize(
    ('step', 'fields', 'label'),
    [
        ('new_profile', {'new_name': 'Fresh'}, 'new profile'),
        ('duplicate_profile', {'new_name': 'Twin'}, 'duplicate profile'),
        ('move_profile', {'direction': 'down'}, 'move profile'),
        ('set_landscape', {}, 'rotate'),
        ('set_profile_color', {'color': '#123456'}, 'profile color'),
    ],
)
def test_profile_edits_undo(make_ui: Callable[..., Ui], step: str, fields: dict[str, object], label: str) -> None:
    ui = make_ui()
    names = ui.state['profile_names']
    if step == 'set_landscape':
        fields = {'value': not ui.state['profile']['landscape']}
    assert ui.ok(step, **fields)['history']['undo'] == label
    state = ui.ok('undo')
    assert (state['profile_names'], state['unsaved']) == (names, False)


def test_undo_of_a_removed_profile_brings_it_back(make_ui: Callable[..., Ui]) -> None:
    ui = make_ui()
    names = ui.state['profile_names']
    assert ui.ok('remove_profile', (True,))['history']['undo'] == 'remove profile'
    state = ui.ok('undo')
    assert (state['profile_names'], state['selected_profile'], state['unsaved']) == (names, 0, False)


def test_selection_and_checks_are_not_undo_steps(make_ui: Callable[..., Ui]) -> None:
    ui = make_ui()
    ui.ok('select_key', slot=1)
    ui.ok('check_script', force=True)
    ui.ok('turn_page', direction='next')
    ui.ok('move_key', source=2, destination=3)  # two empty slots: nothing moves
    assert ui.state['history'] == {'undo': None, 'redo': None}
