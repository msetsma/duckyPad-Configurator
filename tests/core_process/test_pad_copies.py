"""F8 S3 through the core: Connect opens the pad's copy, Save writes the copy, Deploy writes the pad.

The rig is ``test_flush_close_transfer``'s: the real ``build_core`` over the record fakes of ``tests/profile``,
a Pro whose drive is the side's ``target`` folder, and the side's own library folder. No test reaches a device.
"""

import json
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from core_process.core_support import Peer
from core_process.test_flush_close_transfer import Rig, _build
from core_process.test_operations import KEY, PRO, Scenario, Side, _side, _snapshot, _tree
from dpconfig.entrypoints.core_process.pad_copies import DIFF_TITLE, PICK_COPY_TITLE
from dpconfig.service_layer import save_flow
from dpconfig.service_layer.deploy_flow import DEPLOY_TITLE, NOT_LINKED_TEXT


PAD = f'pro-{PRO["serial"]}'


def _rig(tmp_path: Path, make_peer: Callable[..., Peer], scan: list[Mapping[str, object]] | None = None) -> Rig:
    scenario = Scenario(tree=_tree('pro_typical'), steps=(), answers=(), order=(), scan=[PRO] if scan is None else scan)
    side: Side = _side(tmp_path, 'core', scenario)
    peer = make_peer(build=_build(side, []))
    peer.hello()
    rig = Rig(side, peer)
    rig.ok({'name': 'set_library_root', 'path': str(side.library)})
    return rig


def _record(rig: Rig, folder: str = PAD) -> dict[str, Any]:
    return json.loads((rig.side.library / 'pads' / folder / 'pad.json').read_text(encoding='utf-8'))


def _titles(rig: Rig) -> list[str | None]:
    return [title for _kind, title, _text in rig.asked]


def test_a_first_connect_makes_the_copy_from_the_pad_and_opens_it(
    tmp_path: Path, make_peer: Callable[..., Peer]
) -> None:
    rig = _rig(tmp_path, make_peer)
    pad_before = _snapshot(rig.side.target)
    rig.ok({'name': 'connect'})
    state = rig.state()
    assert state['root_path'] == str(rig.side.library / 'pads' / PAD)
    assert state['pad_copy']['serial'] == PRO['serial']
    assert state['pad_connected'] is True
    assert state['deploy_line'] == {'state': 'on_pad', 'profiles': 0}
    assert state['marks']['count'] == 0
    assert _record(rig)['last_deploy']['state'] == 'deployed'
    assert json.loads((rig.side.library / 'last_open.json').read_text(encoding='utf-8'))['folder'] == PAD
    assert _snapshot(rig.side.target) == pad_before  # Connect never writes the pad


def test_save_writes_the_copy_not_the_pad_and_deploy_writes_the_pad(
    tmp_path: Path, make_peer: Callable[..., Peer]
) -> None:
    rig = _rig(tmp_path, make_peer)
    rig.ok({'name': 'connect'})
    pad_before = _snapshot(rig.side.target)
    rig.edit_first_key('STRING copy edit')
    marks = rig.state()['marks']
    assert (marks['count'], marks['profiles'][0]) == (1, {'changed': True, 'slots': [0]})

    rig.ok({'name': 'save'})
    state = rig.state()
    assert state['unsaved'] is False
    assert state['deploy_line'] == {'state': 'not_deployed', 'profiles': 1}
    assert _snapshot(rig.side.target) == pad_before
    assert b'STRING copy edit' in (rig.side.library / 'pads' / PAD / 'profile_Coding' / 'key1.txt').read_bytes()

    rig.ok({'name': 'deploy'})
    assert b'STRING copy edit' in (rig.side.target / 'profile_Coding' / 'key1.txt').read_bytes()
    state = rig.state()
    assert state['deploy_line'] == {'state': 'on_pad', 'profiles': 0}
    assert state['root_path'] == str(rig.side.library / 'pads' / PAD)  # the editor stays on the copy
    assert _record(rig)['last_deploy']['backup'] is not None


def test_deploy_saves_unsaved_edits_first(tmp_path: Path, make_peer: Callable[..., Peer]) -> None:
    rig = _rig(tmp_path, make_peer)
    rig.ok({'name': 'connect'})
    rig.edit_first_key('STRING one click')
    rig.ok({'name': 'deploy'})
    assert b'STRING one click' in (rig.side.library / 'pads' / PAD / 'profile_Coding' / 'key1.txt').read_bytes()
    assert b'STRING one click' in (rig.side.target / 'profile_Coding' / 'key1.txt').read_bytes()
    assert rig.state()['deploy_line']['state'] == 'on_pad'


def test_deploy_without_the_pad_writes_nothing(tmp_path: Path, make_peer: Callable[..., Peer]) -> None:
    scan: list[Mapping[str, object]] = [PRO]
    rig = _rig(tmp_path, make_peer, scan)
    rig.ok({'name': 'connect'})
    rig.edit_first_key()
    rig.ok({'name': 'save'})
    pad_before = _snapshot(rig.side.target)
    scan[:] = []
    rig.asked.clear()
    rig.ok({'name': 'deploy'})
    assert rig.asked[-1][0:2] == ('showerror', 'Connect failed')
    assert f'Connect {"duckyPad Pro"} to deploy.' in str(rig.asked[-1][2])
    assert _snapshot(rig.side.target) == pad_before
    assert rig.state()['deploy_line']['state'] == 'not_deployed'


def test_a_pad_changed_since_the_last_deploy_asks_and_keep_my_copy_marks_it(
    tmp_path: Path, make_peer: Callable[..., Peer]
) -> None:
    rig = _rig(tmp_path, make_peer)
    rig.ok({'name': 'connect'})
    rig.edit_first_key('STRING in the copy')
    rig.ok({'name': 'save'})
    (rig.side.target / 'profile_Coding' / 'key2.txt').write_bytes(b'STRING on the pad\n')  # changed elsewhere

    rig.asked.clear()
    rig.ok({'name': 'connect'})  # no answer: Cancel
    assert _titles(rig) == [DIFF_TITLE]
    assert rig.state()['deploy_line']['state'] == 'not_deployed'

    rig.ok({'name': 'connect'}, {DIFF_TITLE: 1})  # Keep my copy
    state = rig.state()
    assert state['deploy_line']['state'] == 'pad_changed'
    assert b'STRING in the copy' in (rig.side.library / 'pads' / PAD / 'profile_Coding' / 'key1.txt').read_bytes()


def test_use_the_pads_profiles_saves_them_into_the_copy(tmp_path: Path, make_peer: Callable[..., Peer]) -> None:
    rig = _rig(tmp_path, make_peer)
    rig.ok({'name': 'connect'})
    rig.edit_first_key('STRING in the copy')
    rig.ok({'name': 'save'})
    (rig.side.target / 'profile_Coding' / 'key1.txt').write_bytes(KEY)
    rig.ok({'name': 'connect'}, {DIFF_TITLE: 0})
    copy_key = (rig.side.library / 'pads' / PAD / 'profile_Coding' / 'key1.txt').read_bytes()
    assert b'STRING in the copy' not in copy_key
    assert rig.state()['deploy_line']['state'] == 'on_pad'


def test_a_new_copy_links_at_its_first_connect(tmp_path: Path, make_peer: Callable[..., Peer]) -> None:
    rig = _rig(tmp_path, make_peer)
    rig.ok({'name': 'new_pad_copy', 'model': 'pro', 'pad_name': 'Desk'})
    state = rig.state()
    assert (state['pad_copy']['folder'], state['pad_copy']['serial']) == ('new-1', None)
    assert state['deploy_line'] == {'state': 'never_deployed', 'profiles': 0}
    rig.ok({'name': 'deploy'})
    assert rig.asked[-1] == ('showerror', DEPLOY_TITLE, NOT_LINKED_TEXT)

    rig.ok({'name': 'rename_pad_copy', 'pad_name': 'Office'})
    assert rig.state()['pad_copy']['pad_name'] == 'Office'
    rig.ok({'name': 'connect'}, {PICK_COPY_TITLE: 0})  # use the copy "Office" for this pad
    state = rig.state()
    assert (state['pad_copy']['folder'], state['pad_copy']['pad_name']) == (PAD, 'Office')
    assert _record(rig)['serial'] == PRO['serial']


def test_the_library_root_reopens_the_copy_edited_last(tmp_path: Path, make_peer: Callable[..., Peer]) -> None:
    rig = _rig(tmp_path, make_peer)
    rig.ok({'name': 'connect'})
    later = make_peer(build=_build(rig.side, []))
    later.hello()
    again = Rig(rig.side, later)
    again.ok({'name': 'set_library_root', 'path': str(rig.side.library)})
    state = again.state()
    assert state['pad_copy']['folder'] == PAD
    assert (state['editable'], state['pad_connected']) == (True, False)  # offline until Connect


def test_an_opened_folder_has_no_copy_and_save_writes_it_in_place(
    tmp_path: Path, make_peer: Callable[..., Peer]
) -> None:
    rig = _rig(tmp_path, make_peer)
    rig.ok({'name': 'connect'})
    rig.open()
    state = rig.state()
    assert (state['pad_copy'], state['deploy_line'], state['pad_connected']) == (None, None, False)
    rig.edit_first_key('STRING folder edit')
    rig.ok({'name': 'save'})
    assert save_flow.BACKUP_STATUS in rig.statuses
    assert b'STRING folder edit' in (rig.side.target / 'profile_Coding' / 'key1.txt').read_bytes()
    rig.ok({'name': 'deploy'})
    assert rig.asked[-1][0:2] == ('showerror', DEPLOY_TITLE)
