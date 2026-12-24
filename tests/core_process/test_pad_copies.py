"""F8 S3 through the core: Connect opens the pad's copy, Save writes the copy, Deploy writes the pad.

The rig is ``test_flush_close_transfer``'s: the real ``build_core`` over the record fakes of ``tests/profile``,
a Pro whose drive is the side's ``target`` folder, and the side's own library folder. No test reaches a device.
"""

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import pytest

from core_process.core_support import Peer
from core_process.test_connect_device import DP20
from core_process.test_flush_close_transfer import Rig, _build
from core_process.test_operations import KEY, PRO, Scenario, Side, _side, _snapshot, _tree
from dpconfig.adapters import profile_reader
from dpconfig.entrypoints.common import device_wiring
from dpconfig.entrypoints.core_process.pad_copies import DIFF_TITLE, PICK_COPY_TITLE
from dpconfig.service_layer import save_flow
from dpconfig.service_layer.deploy_flow import DEPLOY_TITLE, NOT_LINKED_TEXT
from dpconfig.service_layer.pad_copy_flow import COPY_ERROR_TITLE
from dpconfig.service_layer.save_changes import DEPLOY_PREVIEW_TITLE
from dpconfig.service_layer.session import Session


PAD = f'pro-{PRO["serial"]}'
KEEP_COPY = 1  # case D's second answer
BAD_KEY = b'NOT_A_DUCKYSCRIPT_COMMAND 1\n'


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


def _last_open(rig: Rig) -> str:
    return json.loads((rig.side.library / 'last_open.json').read_text(encoding='utf-8'))['folder']


def _copy(rig: Rig, folder: str = PAD) -> Path:
    return rig.side.library / 'pads' / folder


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
    scan: list[Mapping[str, object]] = [PRO]
    rig = _rig(tmp_path, make_peer, scan)
    rig.ok({'name': 'connect'})
    scan[:] = [dict(PRO)]  # each real scan reads the pad again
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

    label = rig.state()['fw_update']
    assert label['text'] != 'Firmware: Unknown'
    rig.ok({'name': 'deploy'})
    assert b'STRING copy edit' in (rig.side.target / 'profile_Coding' / 'key1.txt').read_bytes()
    state = rig.state()
    assert state['fw_update'] == label  # owner issue 16: the pad Deploy wrote is still the connected one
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
    state = rig.state()
    assert state['deploy_line']['state'] == 'not_deployed'
    assert state['pad_connected'] is False  # owner issue 16: Connect is on again, to find the pad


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
    rig.ok({'name': 'connect'}, {PICK_COPY_TITLE: 0, DIFF_TITLE: KEEP_COPY})  # use the copy "Office" for this pad
    state = rig.state()
    assert (state['pad_copy']['folder'], state['pad_copy']['pad_name']) == (PAD, 'Office')
    assert state['root_path'] == str(rig.side.library / 'pads' / PAD)
    assert _record(rig)['serial'] == PRO['serial']
    assert _last_open(rig) == PAD  # launch reopens the renamed folder


def test_cancel_at_the_question_leaves_a_picked_copy_unlinked(tmp_path: Path, make_peer: Callable[..., Peer]) -> None:
    rig = _rig(tmp_path, make_peer)
    rig.ok({'name': 'new_pad_copy', 'model': 'pro', 'pad_name': 'Desk'})
    rig.ok({'name': 'connect'}, {PICK_COPY_TITLE: 0})  # no answer to the question: Cancel
    assert DIFF_TITLE in _titles(rig)
    state = rig.state()
    assert (state['pad_copy']['folder'], state['pad_copy']['serial']) == ('new-1', None)
    assert _record(rig, 'new-1')['serial'] is None
    assert not (rig.side.library / 'pads' / PAD).exists()
    assert _last_open(rig) == 'new-1'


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


def test_a_pad_that_does_not_compile_still_connects_and_opens_its_profiles(
    tmp_path: Path, make_peer: Callable[..., Peer]
) -> None:
    rig = _rig(tmp_path, make_peer)
    (rig.side.target / 'profile_Coding' / 'key2.txt').write_bytes(BAD_KEY)
    rig.ok({'name': 'connect'})
    state = rig.state()
    assert state['root_path'] == str(_copy(rig))
    assert state['profile_names'] == ['Coding', 'Media', 'Gaming']
    assert (_copy(rig) / 'profile_Coding' / 'key2.txt').read_bytes() == BAD_KEY
    assert not list(_copy(rig).rglob('*.dsb'))  # sources only: the next Save compiles
    assert _record(rig)['last_deploy']['state'] == 'deployed'

    rig.asked.clear()
    rig.ok({'name': 'save'})  # the copy keeps Save's checks: the bad key is reported there, to be fixed
    assert rig.asked[0][0:2] == ('showerror', 'Error')
    rig.asked.clear()
    rig.ok({'name': 'connect'})  # P is L: no question, the copy stays
    assert DIFF_TITLE not in _titles(rig)


def test_a_pad_with_a_non_ascii_profile_name_still_connects(tmp_path: Path, make_peer: Callable[..., Peer]) -> None:
    rig = _rig(tmp_path, make_peer)
    (rig.side.target / 'profile_Media').rename(rig.side.target / 'profile_Médiá')
    (rig.side.target / 'profile_info.txt').write_text('1 Coding\n2 Médiá\n3 Gaming\n', encoding='utf-8')
    rig.ok({'name': 'connect'})
    state = rig.state()
    assert state['root_path'] == str(_copy(rig))
    assert 'Médiá' in state['profile_names']
    assert (_copy(rig) / 'profile_Médiá' / 'config.txt').is_file()


def test_a_copy_case_a_could_not_fill_is_removed(tmp_path: Path, make_peer: Callable[..., Peer]) -> None:
    rig = _rig(tmp_path, make_peer)
    (rig.side.root / 'backups').write_bytes(b'')  # a file where the new backup folder goes: the write fails
    rig.ok({'name': 'connect'})
    assert rig.asked[-1][0:2] == ('showerror', 'Pad copy')
    assert not _copy(rig).exists()
    assert rig.state()['pad_copy'] is None


def _damage_listing(copy: Path) -> None:
    (copy / 'profile_info.txt').write_bytes(b'\x00\xff\xfe\x81')


def _damage_config(copy: Path) -> None:
    (copy / 'profile_Coding' / 'config.txt').unlink()
    (copy / 'profile_Coding' / 'config.txt').mkdir()


def _damage_record(copy: Path) -> None:
    (copy / 'pad.json').write_text('not a record', encoding='utf-8')


def _remove_record(copy: Path) -> None:
    (copy / 'pad.json').unlink()


@pytest.mark.parametrize(
    ('damage', 'named'),
    [
        (_damage_listing, 'profile_info.txt'),
        (_damage_config, 'config.txt'),
        (_damage_record, 'pad.json'),
        (_remove_record, 'pad.json'),
    ],
)
def test_connect_with_a_broken_closed_copy_says_why_and_moving_it_away_makes_a_new_one(
    tmp_path: Path, make_peer: Callable[..., Peer], damage: Callable[[Path], None], named: str
) -> None:
    rig = _rig(tmp_path, make_peer)
    rig.ok({'name': 'connect'})
    rig.open()
    damage(_copy(rig))
    before = (_snapshot(rig.side.target), _snapshot(_copy(rig)), rig.state()['root_path'])
    rig.ok({'name': 'connect'})
    ((kind, title, text),) = rig.asked
    assert (kind, title) == ('showerror', COPY_ERROR_TITLE)
    assert named in str(text)
    assert str(_copy(rig)) in str(text)
    assert 'try Save first' not in str(text)  # the copy is not open
    assert (_snapshot(rig.side.target), _snapshot(_copy(rig)), rig.state()['root_path']) == before

    kept = _copy(rig).rename(tmp_path / 'kept')  # as the message says
    rig.asked.clear()
    rig.ok({'name': 'connect'})
    assert rig.asked == []
    assert rig.state()['root_path'] == str(_copy(rig))
    assert _snapshot(kept) == before[1]


def test_a_copy_without_its_profile_list_says_so_and_keeps_its_folders(
    tmp_path: Path, make_peer: Callable[..., Peer]
) -> None:
    """dpc-3tz: it opened empty, and a new profile named like a folder on disk then saved over that folder."""
    rig = _rig(tmp_path, make_peer)
    rig.ok({'name': 'connect'})
    (_copy(rig) / 'profile_info.txt').unlink()
    before = (_snapshot(_copy(rig)), _snapshot(rig.side.target))
    later = make_peer(build=_build(rig.side, []))
    later.hello()
    again = Rig(rig.side, later)
    again.ok({'name': 'set_library_root', 'path': str(rig.side.library)})
    ((kind, title, text),) = again.asked
    assert (kind, title) == ('showerror', 'Cannot load profiles')
    assert str(_copy(rig) / 'profile_info.txt') in str(text)
    assert '1 Coding' in str(text)  # how to write the list by hand

    again.run({'name': 'new_profile', 'new_name': 'Coding'})
    for name in ('save', 'deploy', 'connect'):
        again.run({'name': name})
    assert (_snapshot(_copy(rig)), _snapshot(rig.side.target)) == before

    (_copy(rig) / 'profile_info.txt').write_text('1 Coding\n2 Media\n3 Gaming\n', encoding='utf-8')
    again.ok({'name': 'connect'})
    assert again.state()['profile_names'] == ['Coding', 'Media', 'Gaming']


def test_deploy_completes_a_pad_without_its_profile_list(tmp_path: Path, make_peer: Callable[..., Peer]) -> None:
    """dpc-3tz: a first Deploy that stopped leaves such a pad, and only another Deploy completes it."""
    rig = _rig(tmp_path, make_peer)
    rig.ok({'name': 'connect'})
    listing = rig.side.target / 'profile_info.txt'
    before = listing.read_bytes()
    listing.unlink()
    rig.ok({'name': 'connect'}, {DIFF_TITLE: KEEP_COPY})
    rig.ok({'name': 'deploy'})
    assert listing.read_bytes() == before


def test_open_folder_without_its_profile_list_says_so_and_keeps_its_folders(
    tmp_path: Path, make_peer: Callable[..., Peer]
) -> None:
    """dpc-3tz: an SD card or a backup has the same risk as a pad copy."""
    rig = _rig(tmp_path, make_peer)
    (rig.side.target / 'profile_info.txt').unlink()
    before = _snapshot(rig.side.target)
    rig.ok({'name': 'open_folder', 'path': str(rig.side.target)})
    kind, title, text = rig.asked[-1]
    assert (kind, title) == ('showerror', 'Cannot load profiles')
    assert str(rig.side.target / 'profile_info.txt') in str(text)
    rig.run({'name': 'new_profile', 'new_name': 'Coding'})
    rig.run({'name': 'save'})
    assert _snapshot(rig.side.target) == before


def test_moving_a_broken_unlinked_copy_away_lets_connect_make_a_new_one(
    tmp_path: Path, make_peer: Callable[..., Peer]
) -> None:
    rig = _rig(tmp_path, make_peer)
    rig.ok({'name': 'new_pad_copy', 'model': 'pro', 'pad_name': 'Desk'})
    _damage_record(_copy(rig, 'new-1'))
    rig.ok({'name': 'connect'})
    assert _titles(rig) == [COPY_ERROR_TITLE]
    _copy(rig, 'new-1').rename(tmp_path / 'kept')
    rig.ok({'name': 'connect'})
    assert rig.state()['pad_copy']['folder'] == PAD


@pytest.mark.parametrize(('model', 'has_own_copy'), [('pro', True), ('2020', False)])
def test_a_broken_unlinked_open_copy_does_not_stop_a_pad_it_cannot_be_for(
    tmp_path: Path, make_peer: Callable[..., Peer], model: str, *, has_own_copy: bool
) -> None:
    rig = _rig(tmp_path, make_peer)
    if has_own_copy:
        rig.ok({'name': 'connect'})
    rig.ok({'name': 'new_pad_copy', 'model': model, 'pad_name': 'Desk'})
    _damage_record(_copy(rig, 'new-1'))
    before = _snapshot(_copy(rig, 'new-1'))
    rig.ok({'name': 'connect'})
    assert COPY_ERROR_TITLE not in _titles(rig)
    assert rig.state()['pad_copy']['folder'] == PAD
    assert _snapshot(_copy(rig, 'new-1')) == before


def test_a_broken_open_copy_of_one_pad_does_not_stop_another_pad(
    tmp_path: Path, make_peer: Callable[..., Peer]
) -> None:
    scan: list[Mapping[str, object]] = [PRO]
    rig = _rig(tmp_path, make_peer, scan)
    rig.ok({'name': 'connect'})
    _damage_record(_copy(rig))
    before = _snapshot(_copy(rig))
    scan[:] = [{**PRO, 'serial': '000000B2'}]
    rig.ok({'name': 'connect'})
    assert COPY_ERROR_TITLE not in _titles(rig)
    assert rig.state()['pad_copy']['folder'] == 'pro-000000B2'
    assert _snapshot(_copy(rig)) == before


def test_connect_with_a_copy_it_may_not_read_says_why(
    tmp_path: Path, make_peer: Callable[..., Peer], monkeypatch: pytest.MonkeyPatch
) -> None:
    rig = _rig(tmp_path, make_peer)
    rig.ok({'name': 'connect'})
    rig.open()
    build_profile = profile_reader.build_profile

    def refused(root: str) -> object:
        if root == str(_copy(rig)):
            raise PermissionError('access denied')
        return build_profile(root)

    monkeypatch.setattr(profile_reader, 'build_profile', refused)
    rig.ok({'name': 'connect'})
    ((kind, title, text),) = rig.asked
    assert (kind, title) == ('showerror', COPY_ERROR_TITLE)
    assert 'access denied' in str(text)


def test_a_save_into_a_copy_writes_its_header_so_deploy_writes_it_too(
    tmp_path: Path, make_peer: Callable[..., Peer]
) -> None:
    rig = _rig(tmp_path, make_peer)
    for key in rig.side.target.rglob('key*.txt'):  # a pad with no header, and no key that uses one
        if b'USE_UH' in key.read_bytes():
            key.write_bytes(KEY)
    (rig.side.target / 'user_header.txt').unlink()
    rig.ok({'name': 'connect'})
    assert (_copy(rig) / 'user_header.txt').read_bytes() == b''  # the copy made from the pad has one
    (_copy(rig) / 'user_header.txt').unlink()  # a copy saved before it always had one
    rig.edit_first_key('STRING saved')
    rig.ok({'name': 'save'})
    assert (_copy(rig) / 'user_header.txt').read_bytes() == b''  # the copy says: no header

    (rig.side.target / 'user_header.txt').write_bytes(b'DEFINE ELSEWHERE 1\n')  # changed on the pad
    rig.ok({'name': 'connect'}, {DIFF_TITLE: KEEP_COPY})
    rig.ok({'name': 'deploy'})
    assert not (rig.side.target / 'user_header.txt').exists()  # Deploy wrote the copy's header: none
    rig.asked.clear()
    rig.ok({'name': 'connect'})
    assert DIFF_TITLE not in _titles(rig)
    assert rig.state()['deploy_line']['state'] == 'on_pad'


@dataclass(frozen=True)
class _Dp20Side(Side):
    """A 2020 whose HID mirror is the side's ``target``: Connect loads it, Deploy syncs to it."""

    def connect_deps(self, session: Session, ui: device_wiring.ConnectUi) -> Any:
        return replace(super().connect_deps(session, ui), hid_dump_path=str(self.target))

    def save_deps(self, session: Session, ui: device_wiring.SaveUi, keep: int) -> Any:
        return replace(super().save_deps(session, ui, keep), hid_dump_path=str(self.target))


def test_deploy_writes_a_2020_over_its_hid_mirror(tmp_path: Path, make_peer: Callable[..., Peer]) -> None:
    scenario = Scenario(tree=_tree('dp20_typical'), steps=(), answers=(), order=(), scan=[DP20])
    plain = _side(tmp_path, 'core', scenario)
    side = _Dp20Side(plain.root, scenario)
    peer = make_peer(build=_build(side, []))
    peer.hello()
    rig = Rig(side, peer)
    rig.ok({'name': 'set_library_root', 'path': str(side.library)})
    pad = f'2020-{DP20["serial"]}'

    rig.ok({'name': 'connect'})
    state = rig.state()
    assert (state['pad_copy']['folder'], state['device_model']) == (pad, 'dp20')
    rig.edit_first_key('STRING on the 2020')
    rig.ok({'name': 'save'})
    first = next(side.target.glob('profile_*'))
    assert b'STRING on the 2020' not in (first / 'key1.txt').read_bytes()  # Save writes the copy only

    rig.ok({'name': 'deploy'})
    assert b'STRING on the 2020' in (first / 'key1.txt').read_bytes()
    assert (first / 'key1.dsb').is_file()
    assert rig.state()['deploy_line'] == {'state': 'on_pad', 'profiles': 0}
    assert _record(rig, pad)['last_deploy']['backup'] is not None
    rig.asked.clear()
    rig.ok({'name': 'connect'})
    assert DIFF_TITLE not in _titles(rig)


def test_deploy_to_a_2020_whose_card_holds_a_pros_key_says_what_to_remove(
    tmp_path: Path, make_peer: Callable[..., Peer]
) -> None:
    """dpc-7yv: Connect and Deploy refuse that card, and the text names the line to remove with a card reader."""
    scenario = Scenario(tree=_tree('dp20_typical'), steps=(), answers=(), order=(), scan=[DP20])
    side = _Dp20Side(_side(tmp_path, 'core', scenario).root, scenario)
    peer = make_peer(build=_build(side, []))
    peer.hello()
    rig = Rig(side, peer)
    rig.ok({'name': 'set_library_root', 'path': str(side.library)})
    rig.ok({'name': 'connect'})
    config = side.target / 'profile_Default' / 'config.txt'
    config.write_text(config.read_text(encoding='utf-8') + 'z16 Extra\n', encoding='utf-8')
    (side.target / 'profile_Default' / 'key16.txt').write_text('STRING extra\n', encoding='utf-8')

    for command in ('deploy', 'connect'):
        rig.asked.clear()
        rig.ok({'name': command})
        texts = [str(text) for _, _, text in rig.asked]
        assert any('z16' in text and 'card reader' in text for text in texts), (command, texts)
        assert not any('Open them as a duckyPad Pro' in text for text in texts)


def test_the_pad_list_follows_the_library(tmp_path: Path, make_peer: Callable[..., Peer]) -> None:
    """F8 S4: ``State.pad_copies`` lists every copy after each F8 command, an unreadable one by its folder only."""
    rig = _rig(tmp_path, make_peer)
    assert rig.state()['pad_copies'] == []
    rig.ok({'name': 'connect'})
    rig.ok({'name': 'new_pad_copy', 'model': '2020', 'pad_name': 'Spare'})
    broken = rig.side.library / 'pads' / 'new-9'
    broken.mkdir()
    (broken / 'pad.json').write_text('{', encoding='utf-8')
    rig.ok({'name': 'rename_pad_copy', 'pad_name': 'Old spare'})
    rows = {row['folder']: row for row in rig.state()['pad_copies']}
    assert (rows[PAD]['model'], rows[PAD]['serial']) == ('pro', PRO['serial'])
    assert rows[PAD]['last_deploy'] is not None
    assert (rows['new-1']['pad_name'], rows['new-1']['serial']) == ('Old spare', None)
    assert rows['new-9'] == {'folder': 'new-9', 'pad_name': None, 'model': None, 'serial': None, 'last_deploy': None}


def test_deploy_preview_follows_its_own_setting(tmp_path: Path, make_peer: Callable[..., Peer]) -> None:
    """F8 S4: "Show Deploy preview" off, Deploy asks no preview; the Save preview setting does not turn it on."""
    rig = _rig(tmp_path, make_peer)
    rig.ok({'name': 'set_deploy_preview', 'on': False})
    rig.ok({'name': 'set_save_preview', 'on': True})
    assert rig.state()['settings']['deploy_preview'] is False
    rig.ok({'name': 'connect'})
    rig.edit_first_key('STRING no preview')
    rig.ok({'name': 'save'})
    rig.asked.clear()
    rig.ok({'name': 'deploy'})
    assert 'save_preview' not in [kind for kind, _title, _text in rig.asked]
    assert b'STRING no preview' in (rig.side.target / 'profile_Coding' / 'key1.txt').read_bytes()

    rig.ok({'name': 'set_deploy_preview', 'on': True})
    rig.edit_first_key('STRING with preview')
    rig.asked.clear()
    rig.ok({'name': 'deploy'})
    assert ('save_preview', DEPLOY_PREVIEW_TITLE) in [(kind, title) for kind, title, _text in rig.asked]


def _landscape_lines(tree: Path) -> dict[str, bool]:
    return {
        folder.name: 'IS_LANDSCAPE 1' in (folder / 'config.txt').read_text(encoding='utf-8').splitlines()
        for folder in sorted(tree.glob('profile_*'))
        if folder.is_dir()
    }


def test_a_rotation_deploys_and_a_reconnect_keeps_it(tmp_path: Path, make_peer: Callable[..., Peer]) -> None:
    """Owner issue 8: a profile turned in the editor is turned on the pad after Deploy, and after a Connect."""
    rig = _rig(tmp_path, make_peer)
    rig.ok({'name': 'connect'})
    for index, name in enumerate(rig.state()['profile_names']):
        rig.ok({'name': 'select_profile', 'index': index})
        turned = not rig.state()['profile']['landscape']
        rig.ok({'name': 'set_landscape', 'value': turned})
        state = rig.state()
        assert state['profile']['landscape'] is turned, name
        assert state['unsaved'] is True, name
    want = {name: not was for name, was in _landscape_lines(rig.side.target).items()}

    rig.ok({'name': 'deploy'})
    assert _landscape_lines(_copy(rig)) == want
    assert _landscape_lines(rig.side.target) == want
    for step in ('deploy', 'connect'):
        if step == 'connect':
            rig.ok({'name': 'connect'})
        for index, name in enumerate(rig.state()['profile_names']):
            rig.ok({'name': 'select_profile', 'index': index})
            assert rig.state()['profile']['landscape'] is want[f'profile_{name}'], (step, name)
