"""F22b: ``copy_key`` and ``paste_key`` through messages only, over a copy of a profile folder.

The clipboard is in-app (owner decision 5): ``State.clipboard`` shows the copied key and the
core keeps it in ``Session.clipboard``. A paste over a key replaces it and ``undo_key_edit``
brings the old key back (owner decision 4).
"""

from collections.abc import Callable

from core_process.core_support import Peer
from core_process.test_editor import Ui, make_ui
from dpconfig.entrypoints.core_process.core import build_core
from dpconfig.entrypoints.core_process.editor import NO_PROFILE_TEXT, NOTHING_TO_EDIT_TEXT
from dpconfig.entrypoints.core_process.key_clipboard import EMPTY_CLIPBOARD_TEXT
from dpconfig.entrypoints.core_process.operations import Adapters
from dpconfig.entrypoints.core_process.protocol import CommandKind, CopyKey, PasteKey
from dpconfig.service_layer.app_config import AppConfig


__all__ = ['make_ui']  # the fixture, imported for pytest

COPY_CLIP = {'name': 'Copy', 'name_line2': 'Text', 'color': '#ee82ee'}  # pro_typical's profile_Coding, key 1


def _empty_slot(ui: Ui) -> int:
    """A shown slot of the selected profile that holds no key."""
    return next(slot for slot in ui.state['visible_slots'] if slot not in ui.slots())


def _model_key(ui: Ui, profile: int, slot: int) -> object:
    return ui.app.session.profiles[profile].keylist[slot]


def test_copy_then_paste_into_another_profile_selects_the_key_and_marks_unsaved(make_ui: Callable[..., Ui]) -> None:
    ui = make_ui()
    copied = ui.slots()[0]
    state = ui.ok('copy_key', slot=0)
    assert (state['clipboard'], state['unsaved'], state['key_undo']) == (COPY_CLIP, False, None)
    ui.ok('select_profile', index=1)
    slot = _empty_slot(ui)
    state = ui.ok('paste_key', slot=slot)
    pasted = ui.slots()[slot]
    assert {k: pasted[k] for k in ('name', 'color', 'has_press_script', 'has_release_script')} == {
        k: copied[k] for k in ('name', 'color', 'has_press_script', 'has_release_script')
    }
    assert (state['selected_key'], state['unsaved'], state['key_undo']) == (slot, True, {'kind': 'paste', 'slot': slot})
    key = ui.app.session.profiles[1].keylist[slot]
    assert key is not None
    assert (key.script, key.script_on_release, key.index) == ('CONTROL c\n', 'STRING released\n', slot + 1)
    assert state['clipboard'] == COPY_CLIP  # a paste keeps the clipboard


def test_the_clipboard_holds_the_key_as_copied(make_ui: Callable[..., Ui]) -> None:
    ui = make_ui()
    ui.ok('copy_key', slot=0)
    ui.ok('select_key', slot=0)
    ui.name('Edited')
    ui.script('STRING after the copy')
    slot = _empty_slot(ui)
    ui.ok('paste_key', slot=slot)
    assert (ui.slots()[slot]['name'], ui.slots()[0]['name']) == ('Copy', 'Edited')
    assert ui.key(slot).script == 'CONTROL c\n'
    assert ui.key(slot) is not ui.key(0)


def test_a_paste_over_a_key_replaces_it_and_undo_brings_it_back(make_ui: Callable[..., Ui]) -> None:
    ui = make_ui()
    loaded = ui.slots()[1]
    replaced = ui.key(1)
    ui.ok('copy_key', slot=0)
    state = ui.ok('paste_key', slot=1)
    assert (ui.slots()[1]['name'], state['key_undo'], state['unsaved']) == ('Copy', {'kind': 'paste', 'slot': 1}, True)
    state = ui.ok('undo_key_edit')
    assert ui.slots()[1] == loaded
    assert ui.key(1) is replaced
    assert (state['selected_key'], state['key_undo'], state['unsaved']) == (1, None, False)
    assert ui.cmd('undo_key_edit')['error']['code'] == 'invalid'  # one step, no redo


def test_undo_of_a_paste_into_an_empty_slot_empties_it(make_ui: Callable[..., Ui]) -> None:
    ui = make_ui()
    ui.ok('copy_key', slot=0)
    slot = _empty_slot(ui)
    ui.ok('paste_key', slot=slot)
    state = ui.ok('undo_key_edit')
    assert (slot in ui.slots(), state['key_undo'], state['unsaved']) == (False, None, False)


def test_an_edit_of_the_pasted_key_ends_the_paste_undo(make_ui: Callable[..., Ui]) -> None:
    """An undo would throw away what was typed since: it ends instead (the name, the script, an option)."""
    ui = make_ui()
    ui.ok('copy_key', slot=0)
    for edit in (
        lambda: ui.name('Mine'),
        lambda: ui.script('STRING my own work'),
        lambda: ui.ok('set_allow_abort', value=False),
    ):
        ui.ok('paste_key', slot=1)
        assert ui.state['key_undo'] == {'kind': 'paste', 'slot': 1}
        assert edit()['key_undo'] is None
        assert ui.cmd('undo_key_edit')['error']['code'] == 'invalid'


def test_a_script_check_keeps_the_paste_undo(make_ui: Callable[..., Ui]) -> None:
    ui = make_ui()
    ui.ok('copy_key', slot=0)
    ui.ok('paste_key', slot=1)
    assert ui.ok('check_script', force=True)['key_undo'] == {'kind': 'paste', 'slot': 1}


def test_an_edit_of_the_pasted_slot_ends_the_paste_undo(make_ui: Callable[..., Ui]) -> None:
    ui = make_ui()
    ui.ok('copy_key', slot=0)
    ui.ok('paste_key', slot=1)
    assert ui.ok('remove_key')['key_undo'] == {'kind': 'remove', 'slot': 1}  # a newer edit replaces it
    ui.ok('paste_key', slot=1)
    assert ui.ok('select_profile', index=1)['key_undo'] is None


def test_a_paste_with_an_empty_clipboard_is_invalid_and_changes_nothing(make_ui: Callable[..., Ui]) -> None:
    ui = make_ui()
    reply = ui.cmd('paste_key', slot=_empty_slot(ui))
    assert reply['error'] == {'code': 'invalid', 'message': EMPTY_CLIPBOARD_TEXT}
    assert (ui.state['clipboard'], ui.state['unsaved'], ui.state['key_undo']) == (None, False, None)


def test_a_copy_of_an_empty_slot_is_invalid_and_keeps_the_clipboard(make_ui: Callable[..., Ui]) -> None:
    ui = make_ui()
    ui.ok('copy_key', slot=0)
    assert ui.cmd('copy_key', slot=_empty_slot(ui))['error']['code'] == 'invalid'
    assert ui.state['clipboard'] == COPY_CLIP


def test_a_paste_into_a_slot_the_model_does_not_have_is_invalid(make_ui: Callable[..., Ui]) -> None:
    ui = make_ui(pro=False)  # a 2020: no column 4, no encoders, no expansion channels
    ui.ok('copy_key', slot=0)
    hidden = next(slot for slot in range(68) if slot not in ui.state['visible_slots'])
    before = _model_key(ui, 0, hidden)
    assert ui.cmd('paste_key', slot=hidden)['error']['code'] == 'invalid'
    assert _model_key(ui, 0, hidden) is before
    assert (ui.state['unsaved'], ui.state['key_undo']) == (False, None)


def test_copy_and_paste_need_a_selected_profile(make_ui: Callable[..., Ui]) -> None:
    ui = make_ui()
    ui.ok('copy_key', slot=0)
    while ui.state['profile_names']:
        ui.ok('remove_profile', (True,))
    assert ui.cmd('paste_key', slot=0)['error'] == {'code': 'invalid', 'message': NO_PROFILE_TEXT}


def test_the_clipboard_outlasts_a_load_into_another_model(make_ui: Callable[..., Ui]) -> None:
    ui = make_ui()
    ui.ok('copy_key', slot=0)
    other = make_ui(pro=False)
    assert other.state['clipboard'] is None  # each core has its own clipboard
    target = ui.state['root_path']
    state = ui.ok('open_folder', (True, False), path=target)  # the same folder again, for a 2020
    assert state['clipboard'] == COPY_CLIP
    slot = _empty_slot(ui)
    ui.ok('paste_key', slot=slot)
    assert ui.slots()[slot]['name'] == 'Copy'


def test_copy_and_paste_are_refused_before_a_load() -> None:
    peer = Peer(build=lambda writer, app: build_core(writer, app, Adapters.real(AppConfig.from_env({}))))
    try:
        peer.hello()
        ui = Ui(peer)
        for name in ('copy_key', 'paste_key'):
            assert ui.cmd(name, slot=0)['error'] == {'code': 'invalid', 'message': NOTHING_TO_EDIT_TEXT}
    finally:
        peer.close()


def test_copy_and_paste_are_edits_so_a_running_operation_refuses_them() -> None:
    """The core refuses every ``EDIT`` while an operation runs (``test_operations``); these two are edits."""
    assert (CopyKey.kind, PasteKey.kind) == (CommandKind.EDIT, CommandKind.EDIT)
