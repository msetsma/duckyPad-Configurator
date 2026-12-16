"""F2 slice 4.9: what the page needs from a device Connect: the firmware label, the picker's columns, DV-9.

The core runs in this process behind a fake peer, over the rig of ``test_flush_close_transfer``: the
scan, the drive, the SD dump and the firmware check are the record fakes of ``tests/profile``, and the
browser is a recorder, so no test reaches a device or the network. The dialog order of Connect stays
pinned by ``test_operations`` against the flows run directly.
"""

from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import pytest

from core_process.core_support import Peer
from core_process.test_flush_close_transfer import Rig, _build
from core_process.test_operations import PRO, Scenario, Side, _side, _tree
from dpconfig.adapters.check_update import UpdateStatus
from dpconfig.adapters.shared import backup_path
from dpconfig.domain import fw_window
from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD
from dpconfig.entrypoints.core_process.fw_label import UNKNOWN_MODEL_TEXT, UNKNOWN_MODEL_TITLE
from dpconfig.service_layer import connect_prompts
from dpconfig.service_layer.ui_text import dp_info_str


UNKNOWN = {'text': 'Firmware: Unknown', 'update_available': False}
DP20 = {'dp_model': DP_MODEL_OG_DUCKYPAD, 'serial': '000000D7', 'hid_path': b'd7', 'fw_version': '3.1.0'}
PRO_URL = fw_window.FW_UPDATE_URLS[DP_MODEL_DUCKYPAD_PRO]
DP20_URL = fw_window.FW_UPDATE_URLS[DP_MODEL_OG_DUCKYPAD]


def _rig(
    tmp_path: Path,
    make_peer: Callable[..., Peer],
    scan: list[Mapping[str, object]] | None,
    fw_status: UpdateStatus = UpdateStatus.NO_UPDATE,
    platform: str = 'win32',
) -> Rig:
    scenario = Scenario(
        tree=_tree('pro_typical'), steps=(), answers=(), order=(), scan=scan, fw_status=fw_status, platform=platform
    )
    side: Side = _side(tmp_path, 'core', scenario)
    peer = make_peer(build=_build(side, []))
    peer.hello()
    return Rig(side, peer)


def _connect(rig: Rig, answers: dict[str, object] | None = None) -> dict[str, Any]:
    rig.ok({'name': 'connect'}, answers)
    return rig.state()


def test_the_firmware_label_names_the_connected_pro_and_its_click_opens_the_update_page(
    tmp_path: Path, make_peer: Callable[..., Peer]
) -> None:
    rig = _rig(tmp_path, make_peer, [PRO], UpdateStatus.UPDATE_AVAILABLE)
    assert rig.state()['fw_update'] == UNKNOWN
    rig.ok({'name': 'open_link', 'link': 'firmware_update'})
    assert rig.side.opened_urls == []  # nothing to update before a Connect

    state = _connect(rig)
    # F8: Connect opens the pad's copy, a local folder; the label names the copy's pad
    assert (state['connection'], state['pad_connected']) == ('local_dir', True)
    assert state['fw_update'] == {'text': 'Firmware (3.0.0): Update available! Click me!', 'update_available': True}
    rig.ok({'name': 'open_link', 'link': 'firmware_update'})
    assert rig.side.opened_urls == [PRO_URL]

    # A local folder has no firmware (DV-19); the label's click then opens nothing.
    rig.ok({'name': 'open_folder', 'path': str(rig.side.target)})
    assert rig.state()['fw_update'] == UNKNOWN
    rig.ok({'name': 'open_link', 'link': 'firmware_update'})
    assert rig.side.opened_urls == [PRO_URL]


def test_an_up_to_date_label_offers_no_page(tmp_path: Path, make_peer: Callable[..., Peer]) -> None:
    rig = _rig(tmp_path, make_peer, [PRO])
    assert _connect(rig)['fw_update'] == {'text': 'Firmware (3.0.0): Up to date', 'update_available': False}
    rig.ok({'name': 'open_link', 'link': 'firmware_update'})
    assert rig.side.opened_urls == []


def test_a_2020_connects_over_hid_with_its_own_label_and_page(tmp_path: Path, make_peer: Callable[..., Peer]) -> None:
    rig = _rig(tmp_path, make_peer, [DP20], UpdateStatus.UPDATE_AVAILABLE)
    state = _connect(rig)
    assert (state['connection'], state['device_model'], state['pad_connected']) == ('local_dir', 'dp20', True)
    assert state['pad_copy']['serial'] == '000000D7'  # F8: the pad's copy, made from its card
    assert state['fw_update']['text'] == 'Firmware (3.1.0): Update available! Click me!'
    rig.ok({'name': 'open_link', 'link': 'firmware_update'})
    assert rig.side.opened_urls == [DP20_URL]


def test_a_refused_duckypad_never_shows_its_label_and_the_one_before_comes_back(
    tmp_path: Path, make_peer: Callable[..., Peer]
) -> None:
    scan: list[Mapping[str, object]] = [PRO]
    rig = _rig(tmp_path, make_peer, scan, UpdateStatus.UPDATE_AVAILABLE)
    before = _connect(rig)
    scan[:] = [{**PRO, 'serial': '000000F9', 'fw_version': '99.0.0'}]  # too new: the gate refuses it (D7)

    after = _connect(rig, {'Info': False})
    assert rig.asked[-1][0:2] == ('askokcancel', 'Info')
    assert 'duckyPad firmware too new!' in str(rig.asked[-1][2])
    assert (after['connection'], after['root_path']) == (before['connection'], before['root_path'])
    assert after['fw_update'] == before['fw_update']
    rig.ok({'name': 'open_link', 'link': 'firmware_update'})
    assert rig.side.opened_urls == [PRO_URL]


def test_the_device_picker_sends_its_rows_as_columns_and_cancel_loads_nothing(
    tmp_path: Path, make_peer: Callable[..., Peer]
) -> None:
    devices: list[Mapping[str, object]] = [{**PRO, 'serial': 'P0'}, DP20]
    rig = _rig(tmp_path, make_peer, devices)
    rig.peer.send({'type': 'cmd', 'id': 1, 'command': {'name': 'connect'}})
    question = rig.peer.recv_until_type('question')
    assert (question['kind'], question['title'], question['message']) == ('pick_device', 'Select a duckyPad', None)
    assert question['choices'] == [dp_info_str(info) for info in devices]
    assert question['devices'] == [
        {'model': 'duckyPad Pro', 'serial': 'P0', 'firmware': '3.0.0'},
        {'model': 'duckyPad(2020)', 'serial': '000000D7', 'firmware': '3.1.0'},
    ]
    rig.peer.answer(question['id'], -1)
    reply = rig.peer.recv_until_type('reply')
    assert reply['ok'] is True
    state = rig.state()
    assert (state['connection'], state['editable'], state['fw_update']) == ('none', False, UNKNOWN)


@pytest.mark.parametrize('model', [7, None])
def test_an_unknown_model_says_so_and_loads_nothing(
    tmp_path: Path, make_peer: Callable[..., Peer], model: int | None
) -> None:
    rig = _rig(tmp_path, make_peer, [{**PRO, 'dp_model': model, 'fw_version': '3.2.0'}])
    state = _connect(rig)
    assert rig.asked == [('showerror', UNKNOWN_MODEL_TITLE, UNKNOWN_MODEL_TEXT.format(firmware='3.2.0'))]
    assert (state['connection'], state['editable'], state['fw_update']) == ('none', False, UNKNOWN)


def test_a_scan_that_finds_nothing_keeps_its_hint_until_one_finds_a_duckypad(
    tmp_path: Path, make_peer: Callable[..., Peer]
) -> None:
    """F18 R8: the empty state shows why the last Connect loaded nothing, after its question is gone."""
    scan: list[Mapping[str, object]] = []
    rig = _rig(tmp_path, make_peer, scan)
    first = rig.state()
    assert (first['connect_hint'], first['backups_dir']) == (None, backup_path)

    state = _connect(rig, {'Info': False})
    assert state['connection'] == 'none'
    assert state['connect_hint'] == {
        'title': 'duckyPad not found!',
        'text': '* Use Upper USB Port\n\n* Ensure not in Bluetooth Mode\n\n* Try Another Cable\n\n* Try an USB Hub',
    }

    scan[:] = [PRO]
    state = _connect(rig)
    assert (state['pad_connected'], state['connect_hint']) == (True, None)


@pytest.mark.parametrize(
    ('platform', 'title', 'text'),
    [
        ('darwin', "duckyPad detected, but I couldn't open it.", connect_prompts.INPUT_MONITORING_HINT),
        ('linux', "duckyPad detected, but I couldn't open it.", connect_prompts.UDEV_RULE_HINT),
        (
            'win32',
            "duckyPad detected, but I couldn't talk to it!",
            '* Close other apps using duckyPad\n\n* Unplug and replug it\n\n* Try another USB port',
        ),
    ],
)
def test_a_duckypad_that_cannot_be_opened_leaves_the_platforms_hint(
    tmp_path: Path, make_peer: Callable[..., Peer], platform: str, title: str, text: str
) -> None:
    rig = _rig(tmp_path, make_peer, None, platform=platform)
    assert _connect(rig, {'Info': False})['connect_hint'] == {'title': title, 'text': text}
