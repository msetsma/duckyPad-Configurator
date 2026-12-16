"""F17's button through the core (``flash_firmware``): the CLI's ``flash`` with the dialog bridge as its UI.

The core runs in this process behind a fake peer, over the rig of ``test_flush_close_transfer``; the pad,
its card, the listing and the download are ``cli.flash_fakes.FakeFlashPad``, so no test reaches a device
or the network. The peer answers each question by title. A flash that changed the connected duckyPad
turns Save off until the next Connect; one that wrote nothing leaves the session as it was.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, fields, replace
from pathlib import Path
from typing import Any

import pytest
from cli.firmware_files import dfuse_file, pro_image, pro_name
from cli.flash_fakes import FakeFlashPad, network_down, official
from cli.push_fakes import pad_info

from core_process.core_support import Peer, Slow
from core_process.test_flush_close_transfer import _build
from core_process.test_operations import SCENARIOS, Side, _side, set_key
from dpconfig.domain.device_model import DP_MODEL_OG_DUCKYPAD, DuckyPadDevice
from dpconfig.domain.domain_errors import HidRequestError
from dpconfig.entrypoints.core_process import firmware, fw_label
from dpconfig.entrypoints.core_process.operations import NOT_SAVABLE_TEXT, NOT_TRANSFERABLE_TEXT, Adapters
from dpconfig.entrypoints.core_process.protocol import CommandKind, FirmwareUpdate, FlashFirmware
from dpconfig.service_layer.app_config import AppConfig
from dpconfig.service_layer.flash import CONFIRM_TITLE, FlashAdapters, HeldByCaller
from dpconfig.service_layer.session import Session
from dpconfig.service_layer.ui_ports import DeviceInfo


Asked = tuple[str, str | None, str | None]


DRIVE_WAIT = 'Waiting for the duckyPad drive...'


@dataclass(frozen=True)
class _AnnouncingWriter:
    """``pad``'s write port whose ``open_card`` first shows ``DRIVE_WAIT`` on ``status``, as the drive wait does."""

    pad: FakeFlashPad
    status: Callable[[str], object]

    def open_card(self, info: DeviceInfo) -> str | None:
        self.status(DRIVE_WAIT)
        return self.pad.open_card(info)

    def __getattr__(self, name: str) -> Any:
        return getattr(self.pad, name)


@dataclass(frozen=True)
class _FlashSide(Side):
    """A side whose flash adapters are ``pad``'s, with the status line the core gives the drive wait."""

    pad: FakeFlashPad | None = None

    def adapters(self, session: Session) -> Adapters:
        def flash(status: Callable[[str], object]) -> FlashAdapters:
            assert self.pad is not None
            return replace(self.pad.adapters(), writer=_AnnouncingWriter(self.pad, status))

        return replace(super().adapters(session), flash=flash)


@dataclass(frozen=True)
class Run:
    """What one command did: its reply, the questions in order and the progress lines."""

    reply: dict[str, Any]
    asked: list[Asked]
    progress: list[str]
    statuses: list[str]


@dataclass(frozen=True)
class FlashRig:
    peer: Peer
    pad: FakeFlashPad
    side: Side

    def run(self, command: Mapping[str, Any], answers: Mapping[str, object] | None = None, cid: int = 1) -> Run:
        """Send ``command``; answer each question by title (Yes, OK or closed by default)."""
        self.peer.send({'type': 'cmd', 'id': cid, 'command': dict(command)})
        asked: list[Asked] = []
        progress: list[str] = []
        statuses: list[str] = []
        while True:
            message = self.peer.recv()
            if message['type'] == 'question':
                asked.append((message['kind'], message['title'], message['message']))
                default = True if message['kind'].startswith('ask') else None
                self.peer.answer(message['id'], (answers or {}).get(message['title'] or '', default))
            elif message['type'] == 'progress':
                progress.append(message['text'])
            elif message['type'] == 'status':
                statuses.append(message['text'])
            elif message['type'] == 'reply' and message['id'] == cid:
                return Run(message, asked, progress, statuses)

    def state(self) -> dict[str, Any]:
        self.peer.send({'type': 'cmd', 'id': 0, 'command': {'name': 'get_state'}})
        return self.peer.recv_until_reply(0)[-2]


def _rig(tmp_path: Path, make_peer: Callable[..., Peer], **pad: Any) -> FlashRig:
    flash_pad = FakeFlashPad(tmp_path, **pad)
    plain = _side(tmp_path, 'core', SCENARIOS['open_with_unsaved_edits'])
    side = _FlashSide(**{f.name: getattr(plain, f.name) for f in fields(plain)}, pad=flash_pad)
    peer = make_peer(build=_build(side, []))
    peer.hello()
    return FlashRig(peer, flash_pad, side)


LATEST = {'name': 'flash_firmware'}


def _titles(run: Run) -> list[tuple[str, str | None]]:
    return [(kind, title) for kind, title, _ in run.asked]


# --- a Pro ------------------------------------------------------------------------------------


def test_a_pro_asks_the_confirm_writes_shows_each_step_and_says_done(
    tmp_path: Path, make_peer: Callable[..., Peer]
) -> None:
    rig = _rig(tmp_path, make_peer)
    release, data = rig.pad.release

    run = rig.run(LATEST)

    assert run.reply['ok'] is True
    assert _titles(run) == [('askyesno_warning', CONFIRM_TITLE), ('showinfo', firmware.FLASH_TITLE)]
    confirm, done = run.asked[0][2] or '', run.asked[1][2] or ''
    assert 'AB12' in confirm
    assert '3.3.6' in confirm
    assert 'press any key' in confirm
    assert done.startswith('Done: the duckyPad runs 3.3.6.')
    assert rig.pad.card_tree() == {release.name: data}
    assert rig.pad.writes() == ['open_card:AB12', f'copy:{release.name}', 'eject', 'reboot:AB12', 'wait:AB12']
    assert any('Firmware Found' in line for line in run.progress)
    # The core holds the one-core lock itself: the flash's lock is the fake's and never refused.
    assert rig.pad.calls[0] == 'lock'


def test_no_to_the_confirm_writes_nothing_and_shows_no_message(tmp_path: Path, make_peer: Callable[..., Peer]) -> None:
    rig = _rig(tmp_path, make_peer)

    run = rig.run(LATEST, {CONFIRM_TITLE: False})

    assert run.reply['ok'] is True
    assert _titles(run) == [('askyesno_warning', CONFIRM_TITLE)]
    assert rig.pad.writes() == []
    assert rig.pad.card_tree() == {}


def test_the_same_version_asks_first_and_no_stops_before_the_confirm(
    tmp_path: Path, make_peer: Callable[..., Peer]
) -> None:
    rig = _rig(tmp_path, make_peer, release=official(version='3.3.5'))  # the pad runs 3.3.5

    run = rig.run(LATEST, {'Same firmware': False})

    assert _titles(run) == [('askyesno_warning', 'Same firmware')]
    assert rig.pad.writes() == []


def test_a_question_no_ui_answers_is_no(tmp_path: Path, make_peer: Callable[..., Peer]) -> None:
    rig = _rig(tmp_path, make_peer)
    rig.peer.send({'type': 'cmd', 'id': 1, 'command': LATEST})
    assert rig.peer.recv_until_type('question')['title'] == CONFIRM_TITLE

    rig.peer.hello()  # a new page: the open question gets no answer, which is No

    reply = rig.peer.recv_until_type('reply')
    assert reply['id'] == 1
    assert reply['ok'] is True
    assert rig.pad.writes() == []


@pytest.mark.parametrize(
    ('pad', 'text'),
    [
        ({'scan_result': []}, 'No duckyPad found. Plug in the duckyPad to update, or Connect it first.'),
        ({'scan_result': [pad_info(serial='AB12'), pad_info(serial='CD34')]}, f'CD34 (model 24){firmware.MANY_HINT}.'),
        ({'scan_result': None}, 'The scan for duckyPads failed.'),
        ({'release': official(version='3.11.0')}, 'outside the window 3.0.0 to 3.10.0'),
        ({'download_error': network_down()}, 'offline'),
    ],
)
def test_a_check_that_refuses_shows_an_error_and_writes_nothing(
    tmp_path: Path, make_peer: Callable[..., Peer], pad: dict[str, Any], text: str
) -> None:
    rig = _rig(tmp_path, make_peer, **pad)

    run = rig.run(LATEST)

    assert run.reply['ok'] is True
    assert _titles(run) == [('showerror', firmware.FLASH_TITLE)]
    message = run.asked[0][2] or ''
    assert text in message
    assert message.endswith('Nothing was written.')
    assert rig.pad.writes() == []


def test_a_copy_that_fails_midway_shows_the_way_back(tmp_path: Path, make_peer: Callable[..., Peer]) -> None:
    rig = _rig(tmp_path, make_peer, copy_error=OSError(28, 'No space left on device'))
    release, _data = rig.pad.release

    run = rig.run(LATEST)

    assert _titles(run) == [('askyesno_warning', CONFIRM_TITLE), ('showerror', firmware.FLASH_TITLE)]
    message = run.asked[1][2] or ''
    assert f'{release.name}.part' in message
    assert 'No space left on device' in message
    assert 'eject' not in rig.pad.writes()


def test_a_restart_that_fails_after_the_copy_says_the_file_is_on_the_card(
    tmp_path: Path, make_peer: Callable[..., Peer]
) -> None:
    rig = _rig(tmp_path, make_peer, reboot_error=HidRequestError('the pad went away'))
    release, _data = rig.pad.release

    run = rig.run(LATEST)

    assert _titles(run)[-1] == ('showerror', firmware.FLASH_TITLE)
    assert f'{release.name} is on its card' in (run.asked[-1][2] or '')


def test_a_pad_that_does_not_come_back_shows_an_error(tmp_path: Path, make_peer: Callable[..., Peer]) -> None:
    rig = _rig(tmp_path, make_peer, comes_back=False)

    run = rig.run(LATEST)

    assert _titles(run)[-1] == ('showerror', firmware.FLASH_TITLE)
    assert 'did not answer within 300 s' in (run.asked[-1][2] or '')


# --- a local file -----------------------------------------------------------------------------


def test_a_file_with_no_path_asks_for_one_and_cancel_does_nothing(
    tmp_path: Path, make_peer: Callable[..., Peer]
) -> None:
    rig = _rig(tmp_path, make_peer)

    run = rig.run({'name': 'flash_firmware', 'source': 'file'}, {firmware.FILE_TITLE: ''})

    assert run.reply['ok'] is True
    assert _titles(run) == [('askopenfilename', firmware.FILE_TITLE)]
    assert rig.pad.calls == []


def test_a_picked_file_asks_the_local_file_question_then_the_confirm(
    tmp_path: Path, make_peer: Callable[..., Peer]
) -> None:
    rig = _rig(tmp_path, make_peer)
    data = pro_image(8192)
    name = pro_name('3.3.6', data)
    path = rig.pad.local_file(name, data)

    run = rig.run({'name': 'flash_firmware', 'source': 'file'}, {firmware.FILE_TITLE: path})

    assert _titles(run) == [
        ('askopenfilename', firmware.FILE_TITLE),
        ('askyesno_warning', 'Local firmware file'),
        ('askyesno_warning', CONFIRM_TITLE),
        ('showinfo', firmware.FLASH_TITLE),
    ]
    assert rig.pad.card_tree() == {name: data}
    assert not [call for call in rig.pad.calls if call.startswith(('newest', 'download'))]


def test_a_given_path_is_flashed_without_the_picker(tmp_path: Path, make_peer: Callable[..., Peer]) -> None:
    rig = _rig(tmp_path, make_peer)
    data = pro_image(8192)
    path = rig.pad.local_file(pro_name('3.3.6', data), data)

    run = rig.run({'name': 'flash_firmware', 'source': 'file', 'path': path}, {'Local firmware file': False})

    assert _titles(run) == [('askyesno_warning', 'Local firmware file')]
    assert rig.pad.writes() == []


# --- a 2020 -----------------------------------------------------------------------------------


def test_a_2020_gets_its_file_checked_and_the_manual_steps_and_nothing_written(
    tmp_path: Path, make_peer: Callable[..., Peer]
) -> None:
    rig = _rig(
        tmp_path,
        make_peer,
        scan_result=[pad_info(DP_MODEL_OG_DUCKYPAD, fw='3.0.0')],
        release=official(DP_MODEL_OG_DUCKYPAD, '3.0.4'),
    )

    run = rig.run(LATEST)

    assert run.reply['ok'] is True
    assert _titles(run) == [('showinfo', firmware.FLASH_TITLE)]
    message = run.asked[0][2] or ''
    assert 'DFU button' in message
    assert 'dfu-util --device ,0483:df11' in message
    assert 'duckypad_v3.0.4.dfu' in message
    assert rig.pad.writes() == []


def test_a_bad_2020_file_is_refused(tmp_path: Path, make_peer: Callable[..., Peer]) -> None:
    rig = _rig(tmp_path, make_peer, scan_result=[pad_info(DP_MODEL_OG_DUCKYPAD, fw='3.0.0')])
    path = rig.pad.local_file('duckypad_v3.0.4.dfu', dfuse_file(bad_crc=True))

    run = rig.run({'name': 'flash_firmware', 'source': 'file', 'path': path})

    assert _titles(run) == [('showerror', firmware.FLASH_TITLE)]
    assert 'CRC' in (run.asked[0][2] or '')


# --- the connected duckyPad, the label and the gate ---------------------------------------------


def test_the_connected_pad_is_the_target_and_its_old_label_goes(tmp_path: Path, make_peer: Callable[..., Peer]) -> None:
    rig = _rig(tmp_path, make_peer, scan_result=[pad_info(serial='AB12'), pad_info(serial='CD34')])
    connected = pad_info(serial='CD34')
    app = rig.peer.core.app
    device = app.session.device
    device.connection_type, device.info_dict = device.usbmsc, connected  # as a Connect to CD34 leaves it
    label = FirmwareUpdate(text='Firmware (3.3.5): Update available! Click me!', update_available=True)
    rig.peer.core.view.fw_label = fw_label.DeviceLabel(connected, label)
    assert fw_label.fw_update_view(rig.peer.core.view.fw_label, device) == label

    run = rig.run(LATEST)

    assert run.reply['ok'] is True
    assert 'CD34' in (run.asked[0][2] or '')
    assert rig.pad.writes()[0] == 'open_card:CD34'
    assert rig.peer.core.view.fw_label is None
    assert rig.state()['fw_update'] == fw_label.FW_UNKNOWN.model_dump()


def test_request_for_names_the_connected_pad_only() -> None:
    command = FlashFirmware()
    device = DuckyPadDevice()
    assert firmware.request_for(command, device, None).serial is None
    device.connection_type, device.info_dict = device.local_dir, pad_info(serial='AB12')
    assert firmware.request_for(command, device, None).serial is None  # a local folder is no pad
    device.connection_type = device.hidmsg
    request = firmware.request_for(command, device, None)
    assert (request.latest, request.model, request.serial) == (True, 'pro', 'AB12')
    device.info_dict = pad_info(DP_MODEL_OG_DUCKYPAD, serial='AB12')
    assert firmware.request_for(FlashFirmware(source='file'), device, '/f.dfu').model == '2020'
    assert firmware.request_for(FlashFirmware(source='file'), device, '/f.dfu').file == '/f.dfu'


def test_flash_firmware_is_an_operation_refused_while_another_runs(make_peer: Callable[..., Peer]) -> None:
    assert FlashFirmware.kind is CommandKind.OPERATION
    peer = make_peer()
    peer.hello()
    peer.submit(1, Slow())
    peer.send({'type': 'cmd', 'id': 2, 'command': LATEST})
    reply = peer.recv_until_type('reply')
    assert (reply['id'], reply['error']['code']) == (2, 'refused')
    peer.release.set()


def test_the_real_adapters_never_open_a_second_core_lock() -> None:
    """The core holds the lock for its whole life; a second open of the file would refuse the flash."""
    adapters = Adapters.real(AppConfig.from_env({})).flash(lambda text: None)
    assert isinstance(adapters.lock(), HeldByCaller)


# --- after a flash: Save needs a new Connect ----------------------------------------------------


def _connect(rig: FlashRig, info: DeviceInfo) -> None:
    """Load the rig's folder, then mark it the drive of the connected ``info``, as a Connect leaves it."""
    run = rig.run({'name': 'open_folder', 'path': str(rig.side.target)}, cid=9)
    assert run.reply['ok'] is True
    device = rig.peer.core.app.session.device
    device.connection_type = device.hidmsg if info['dp_model'] == DP_MODEL_OG_DUCKYPAD else device.usbmsc
    device.info_dict = info
    assert rig.peer.core.view.editable


def _session_of(rig: FlashRig) -> tuple[object, ...]:
    """What a flash that wrote nothing must leave as it was."""
    session, view = rig.peer.core.app.session, rig.peer.core.view
    device = session.device
    return (
        view.editable,
        view.fw_label,
        device.connection_type,
        device.info_dict,
        session.root_path,
        session.profiles,
        session.has_unsaved_changes(),
    )


def _save_is_refused(rig: FlashRig) -> None:
    """A Save now asks for a Connect and writes nothing: no backup, no pad call."""
    calls = list(rig.pad.calls)
    run = rig.run({'name': 'save'}, cid=7)
    assert run.reply['ok'] is True
    assert run.asked == [('showerror', 'Error', NOT_SAVABLE_TEXT)]
    assert not (rig.side.root / 'backups').exists()
    assert rig.pad.calls == calls


def test_import_and_export_after_a_flash_of_the_connected_pro_ask_for_connect(
    tmp_path: Path, make_peer: Callable[..., Peer]
) -> None:
    rig = _rig(tmp_path, make_peer)
    _connect(rig, pad_info(serial='AB12'))
    rig.run(LATEST)
    calls = list(rig.pad.calls)

    for cid, command in enumerate(({'name': 'import_profile'}, {'name': 'export_profiles', 'profiles': [0]}), start=7):
        run = rig.run(command, cid=cid)
        assert run.asked == [('showerror', 'Error', NOT_TRANSFERABLE_TEXT)]

    assert rig.pad.calls == calls


def test_save_after_a_good_flash_of_the_connected_pro_asks_for_connect(
    tmp_path: Path, make_peer: Callable[..., Peer]
) -> None:
    rig = _rig(tmp_path, make_peer)
    _connect(rig, pad_info(serial='AB12'))

    run = rig.run(LATEST)

    assert run.asked[-1][0] == 'showinfo'
    assert (run.asked[-1][2] or '').endswith(firmware.RECONNECT_TEXT)
    assert rig.pad.writes()[0] == 'open_card:AB12'
    assert rig.peer.core.view.editable is False
    assert rig.state()['editable'] is False
    _save_is_refused(rig)


@pytest.mark.parametrize(
    'pad',
    [
        {'copy_error': OSError(28, 'No space left on device')},
        {'reboot_error': HidRequestError('the pad went away')},
        {'comes_back': False},
        {'back_version': '3.3.4'},
    ],
)
def test_save_after_a_flash_that_failed_after_the_copy_asks_for_connect(
    tmp_path: Path, make_peer: Callable[..., Peer], pad: dict[str, Any]
) -> None:
    rig = _rig(tmp_path, make_peer, **pad)
    connected = pad_info(serial='AB12')
    _connect(rig, connected)
    old = FirmwareUpdate(text='Firmware (3.3.5): Update available! Click me!', update_available=True)
    rig.peer.core.view.fw_label = fw_label.DeviceLabel(connected, old)

    run = rig.run(LATEST)

    assert run.asked[-1][0] == 'showerror'
    assert (run.asked[-1][2] or '').endswith(firmware.RECONNECT_TEXT)
    assert rig.peer.core.view.editable is False
    # The label no longer names 3.3.5 as the pad's firmware.
    assert rig.state()['fw_update'] == fw_label.FW_UNKNOWN.model_dump()
    _save_is_refused(rig)


def _other_firmware_on_card(pad: FakeFlashPad) -> None:
    (pad.card / 'DPP_FW_3.3.0_deadbeef.bin').write_bytes(b'old')


@pytest.mark.parametrize(
    ('pad', 'answers', 'prepare'),
    [
        ({'scan_result': []}, {}, None),  # a refusal before any write
        ({}, {CONFIRM_TITLE: False}, None),  # No to the confirm
        ({'release': official(version='3.3.4')}, {'Older firmware': False}, None),  # No to a guarding question
        ({}, {}, _other_firmware_on_card),  # a failure after the reboot into a drive, before the copy
    ],
)
def test_a_flash_of_the_connected_pro_that_wrote_nothing_leaves_the_session(
    tmp_path: Path,
    make_peer: Callable[..., Peer],
    pad: dict[str, Any],
    answers: dict[str, object],
    prepare: Callable[[FakeFlashPad], None] | None,
) -> None:
    rig = _rig(tmp_path, make_peer, **pad)
    if prepare is not None:
        prepare(rig.pad)
    _connect(rig, pad_info(serial='AB12'))
    before = _session_of(rig)

    rig.run(LATEST, answers)

    assert not [call for call in rig.pad.writes() if call.startswith('copy')]
    assert _session_of(rig) == before


def test_a_2020_connected_and_a_pro_plugged_in_never_writes_to_the_pro(
    tmp_path: Path, make_peer: Callable[..., Peer]
) -> None:
    rig = _rig(
        tmp_path, make_peer, scan_result=[pad_info(serial='AB12')], release=official(DP_MODEL_OG_DUCKYPAD, '3.0.4')
    )
    _connect(rig, pad_info(DP_MODEL_OG_DUCKYPAD, serial='CD34', fw='3.0.0'))
    before = _session_of(rig)

    run = rig.run(LATEST)

    assert _titles(run) == [('showinfo', firmware.FLASH_TITLE)]
    assert 'DFU button' in (run.asked[0][2] or '')
    assert rig.pad.writes() == []
    assert _session_of(rig) == before


def test_the_connected_pad_gone_with_another_plugged_in_is_refused_by_name(
    tmp_path: Path, make_peer: Callable[..., Peer]
) -> None:
    rig = _rig(tmp_path, make_peer, scan_result=[pad_info(serial='CD34')])
    _connect(rig, pad_info(serial='AB12'))
    before = _session_of(rig)

    run = rig.run(LATEST)

    refusal = (
        'The connected duckyPad Pro AB12 was not found. Plug it in, or press Connect to pick another '
        'duckyPad.\n\nNothing was written.'
    )
    assert run.asked == [('showerror', firmware.FLASH_TITLE, refusal)]
    assert rig.pad.writes() == []
    assert _session_of(rig) == before


def test_a_flash_with_no_pad_connected_leaves_the_session(tmp_path: Path, make_peer: Callable[..., Peer]) -> None:
    rig = _rig(tmp_path, make_peer)
    rig.run({'name': 'open_folder', 'path': str(rig.side.target)}, cid=9)
    set_key(rig.peer.core.app.session, 0, 'New', 'STRING new')
    before = _session_of(rig)

    run = rig.run(LATEST)

    assert _titles(run) == [('askyesno_warning', CONFIRM_TITLE), ('showinfo', firmware.FLASH_TITLE)]
    assert firmware.RECONNECT_TEXT not in (run.asked[-1][2] or '')
    assert rig.pad.writes()[0] == 'open_card:AB12'
    assert _session_of(rig)[2:] == before[2:]
    assert rig.peer.core.view.editable is True


@pytest.mark.parametrize('answer', [False, True])
def test_unsaved_changes_are_asked_about_before_the_first_write_to_the_connected_pad(
    tmp_path: Path, make_peer: Callable[..., Peer], answer: bool
) -> None:
    rig = _rig(tmp_path, make_peer)
    _connect(rig, pad_info(serial='AB12'))
    set_key(rig.peer.core.app.session, 0, 'New', 'STRING new')
    before = _session_of(rig)

    run = rig.run(LATEST, {firmware.UNSAVED_TITLE: answer})

    assert run.asked[0] == ('askyesno_warning', firmware.UNSAVED_TITLE, firmware.UNSAVED_TEXT)
    if answer:
        assert _titles(run)[1] == ('askyesno_warning', CONFIRM_TITLE)
        assert rig.peer.core.view.editable is False
        assert rig.peer.core.app.session.has_unsaved_changes()  # kept loaded; the next Connect asks again
    else:
        assert len(run.asked) == 1
        assert rig.pad.writes() == []
        assert _session_of(rig) == before


@pytest.mark.parametrize('answer', [False, True])
def test_a_pad_copy_with_unsaved_edits_is_asked_about_before_the_first_write(
    tmp_path: Path, make_peer: Callable[..., Peer], answer: bool
) -> None:
    """F8 owner decision 2026-12-16: a flash with a pad copy open asks about its unsaved edits, as other flows do."""
    rig = _rig(tmp_path, make_peer)
    assert rig.run({'name': 'set_library_root', 'path': str(rig.side.library)}, cid=8).reply['ok'] is True
    assert rig.run({'name': 'new_pad_copy', 'model': 'pro', 'pad_name': 'Desk'}, cid=9).reply['ok'] is True
    assert rig.run({'name': 'new_profile', 'new_name': 'Fresh'}, cid=10).reply['ok'] is True
    assert rig.peer.core.app.session.has_unsaved_changes()

    run = rig.run(LATEST, {firmware.UNSAVED_TITLE: answer})

    assert run.asked[0] == ('askyesno_warning', firmware.UNSAVED_TITLE, firmware.COPY_UNSAVED_TEXT)
    if answer:
        assert _titles(run)[1] == ('askyesno_warning', CONFIRM_TITLE)
        assert rig.peer.core.view.editable is True  # the flash leaves the copy and Save as they were
        assert rig.peer.core.app.session.has_unsaved_changes()
    else:
        assert len(run.asked) == 1
        assert rig.pad.writes() == []


def test_the_flash_runs_the_pending_text_edits_first(tmp_path: Path, make_peer: Callable[..., Peer]) -> None:
    rig = _rig(tmp_path, make_peer, scan_result=[])
    flushes = len(rig.peer.flushes)
    rig.run(LATEST)
    assert len(rig.peer.flushes) == flushes + 1


@pytest.mark.parametrize(
    'command', [{'name': 'close_request'}, {'name': 'save'}, {'name': 'connect'}, {'name': 'flash_firmware'}]
)
def test_other_operations_are_refused_while_a_flash_runs(
    tmp_path: Path, make_peer: Callable[..., Peer], command: dict[str, Any]
) -> None:
    rig = _rig(tmp_path, make_peer)
    rig.peer.send({'type': 'cmd', 'id': 1, 'command': LATEST})
    question = rig.peer.recv_until_type('question')
    assert question['title'] == CONFIRM_TITLE

    rig.peer.send({'type': 'cmd', 'id': 2, 'command': command})
    reply = rig.peer.recv_until_type('reply')
    assert (reply['id'], reply['error']['code']) == (2, 'refused')

    rig.peer.answer(question['id'], False)
    assert rig.peer.recv_until_reply(1)[-1]['ok'] is True
    assert rig.pad.writes() == []


def test_the_drive_wait_status_reaches_the_page(tmp_path: Path, make_peer: Callable[..., Peer]) -> None:
    rig = _rig(tmp_path, make_peer)
    run = rig.run(LATEST)
    assert DRIVE_WAIT in run.statuses
