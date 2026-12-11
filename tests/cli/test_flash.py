"""F17 ``flash``: the checks, the questions, the dry run and the write port, over the record fakes.

No test reaches a device: ``FakeFlashPad`` is the scan, the card (a folder), the listing, the core
lock and the pad that comes back. A dry run must make none of the write port's calls.
"""

from dataclasses import replace
from pathlib import Path

import pytest

from cli.firmware_files import dfuse_file, pro_image, pro_name
from cli.flash_fakes import FakeFlashPad, network_down, official
from cli.push_fakes import pad_info
from dpconfig.domain.device_model import DP_MODEL_OG_DUCKYPAD
from dpconfig.domain.domain_errors import EjectUnconfirmedError, HidRequestError
from dpconfig.service_layer.flash import FLASH_WAIT_S, FlashError, FlashRequest, flash
from dpconfig.service_layer.ui_ports import DeviceInfo


def _local_pro(pad: FakeFlashPad, version: str = '3.3.6') -> tuple[str, str, bytes]:
    data = pro_image(8192)
    name = pro_name(version, data)
    return pad.local_file(name, data), name, data


# --- the Pro: an official release -------------------------------------------------------------


def test_latest_copies_the_official_file_as_is_ejects_reboots_and_checks_the_new_version(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path)
    release, data = pad.release

    outcome = flash(FlashRequest(latest=True), pad.adapters())

    assert outcome.ok, outcome
    assert pad.card_tree() == {release.name: data}
    assert pad.writes() == ['open_card:AB12', f'copy:{release.name}', 'eject', 'reboot:AB12', 'wait:AB12']
    assert pad.calls[:2] == ['lock', 'scan']
    assert pad.calls[-1] == 'unlock'
    assert outcome.status == 'done: the duckyPad runs 3.3.6'


def test_latest_downloads_only_when_asked(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path)
    path, _name, _data = _local_pro(pad)
    flash(FlashRequest(file=path, yes=True), pad.adapters())
    assert not [call for call in pad.calls if call.startswith(('newest', 'download'))]


def test_an_official_release_outside_the_firmware_window_is_refused_even_with_yes(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path, release=official(version='3.11.0'))
    with pytest.raises(FlashError, match=r'outside the window 3\.0\.0 to 3\.10\.0'):
        flash(FlashRequest(latest=True, yes=True), pad.adapters())
    assert pad.writes() == []


def test_a_listing_that_cannot_be_read_stops_before_any_write(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path, download_error=network_down())
    with pytest.raises(FlashError, match='offline'):
        flash(FlashRequest(latest=True), pad.adapters())
    assert pad.writes() == []


# --- the Pro: a local file --------------------------------------------------------------------


def test_a_local_file_is_refused_without_yes(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path)
    path, _name, _data = _local_pro(pad)

    outcome = flash(FlashRequest(file=path), pad.adapters())

    assert not outcome.ok
    assert outcome.refused == ('Local firmware file',)
    assert pad.writes() == []
    assert pad.card_tree() == {}


def test_a_local_file_with_yes_is_flashed(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path)
    path, name, data = _local_pro(pad)

    outcome = flash(FlashRequest(file=path, yes=True), pad.adapters())

    assert outcome.ok, outcome
    assert pad.card_tree() == {name: data}


def test_a_local_file_outside_the_window_asks_once_more(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path)
    path, _name, _data = _local_pro(pad, version='4.0.0')

    outcome = flash(FlashRequest(file=path), pad.adapters())

    assert outcome.refused == ('Local firmware file', 'Firmware outside the window')
    assert pad.writes() == []


@pytest.mark.parametrize(('version', 'title'), [('3.3.4', 'Older firmware'), ('3.3.5', 'Same firmware')])
def test_an_older_or_the_same_version_asks_first(tmp_path: Path, version: str, title: str) -> None:
    pad = FakeFlashPad(tmp_path, release=official(version=version))  # the pad runs 3.3.5

    outcome = flash(FlashRequest(latest=True), pad.adapters())

    assert outcome.refused == (title,)
    assert pad.writes() == []
    assert flash(FlashRequest(latest=True, yes=True), pad.adapters()).ok


def test_a_file_of_the_other_model_is_refused(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path)
    path = pad.local_file('duckypad_v3.0.4.dfu', dfuse_file())
    with pytest.raises(FlashError, match=r'DPP_FW_<version>_<crc32>\.bin'):
        flash(FlashRequest(file=path, yes=True), pad.adapters())
    assert pad.writes() == []


def test_a_file_whose_crc_does_not_match_its_name_is_refused(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path)
    data = pro_image()
    path = pad.local_file('DPP_FW_3.3.6_1234abcd.bin', data)
    with pytest.raises(FlashError, match=pro_name('3.3.6', data)):
        flash(FlashRequest(file=path, yes=True), pad.adapters())


# --- picking the pad and the lock -------------------------------------------------------------


def test_another_session_holding_the_core_lock_stops_before_the_scan(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path, lock_held_elsewhere=True)
    with pytest.raises(FlashError, match='another Configurator'):
        flash(FlashRequest(latest=True), pad.adapters())
    assert pad.calls == ['lock', 'unlock']


@pytest.mark.parametrize(
    ('scan', 'reason'),
    [
        (None, 'scan for duckyPads failed'),
        ([], 'no duckyPad found'),
        ([pad_info(serial='AB12'), pad_info(serial='CD34')], 'more than one duckyPad'),
        ([pad_info(model=30)], 'unknown duckyPad model 30'),
    ],
)
def test_the_target_must_be_one_known_pad(tmp_path: Path, scan: list[dict[str, object]] | None, reason: str) -> None:
    pad = FakeFlashPad(tmp_path, scan_result=scan)
    with pytest.raises(FlashError, match=reason):
        flash(FlashRequest(latest=True, yes=True), pad.adapters())
    assert pad.writes() == []
    assert pad.calls[-1] == 'unlock'


def test_serial_and_model_narrow_the_scan(tmp_path: Path) -> None:
    pad = FakeFlashPad(
        tmp_path,
        scan_result=[pad_info(serial='AB12'), pad_info(serial='CD34'), pad_info(DP_MODEL_OG_DUCKYPAD, serial='EF56')],
    )
    assert flash(FlashRequest(latest=True, serial='CD34', model='pro'), pad.adapters()).ok
    assert 'open_card:CD34' in pad.writes()


# --- the card ---------------------------------------------------------------------------------


def test_another_firmware_file_on_the_card_stops_before_the_copy(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path)
    (pad.card / 'DPP_FW_3.3.5_7e717835.bin').write_bytes(b'old')

    outcome = flash(FlashRequest(latest=True), pad.adapters())

    assert not outcome.ok
    assert 'DPP_FW_3.3.5_7e717835.bin' in outcome.status
    assert pad.writes() == ['open_card:AB12']


def test_the_same_file_already_on_the_card_is_written_again(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path)
    release, data = pad.release
    (pad.card / release.name).write_bytes(b'half a file')

    assert flash(FlashRequest(latest=True), pad.adapters()).ok
    assert pad.card_tree() == {release.name: data}


def test_a_card_without_room_stops_before_the_copy(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path)
    adapters = pad.adapters()
    outcome = flash(FlashRequest(latest=True), replace(adapters, free_bytes=lambda card: 10))

    assert not outcome.ok
    assert 'free' in outcome.status
    assert pad.writes() == ['open_card:AB12']


def test_a_drive_that_does_not_show_up_stops(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path)

    class NoDrive(FakeFlashPad):
        def open_card(self, info: DeviceInfo) -> str | None:
            super().open_card(info)
            return None

    nodrive = NoDrive(tmp_path)
    outcome = flash(FlashRequest(latest=True), replace(pad.adapters(), writer=nodrive))
    assert not outcome.ok
    assert 'drive' in outcome.status
    assert nodrive.writes() == ['open_card:AB12']


def test_an_eject_that_is_not_confirmed_stops_without_a_reboot(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path, eject_error=EjectUnconfirmedError('not flushed'))

    outcome = flash(FlashRequest(latest=True), pad.adapters())

    assert not outcome.ok
    assert 'not flushed' in outcome.status
    assert pad.writes()[-1] == 'eject'


# --- an error during the write ----------------------------------------------------------------


def test_a_copy_that_fails_stops_and_names_the_part_file_it_may_leave(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path, copy_error=OSError(28, 'No space left on device'))
    release, _data = pad.release

    outcome = flash(FlashRequest(latest=True), pad.adapters())

    assert not outcome.ok
    assert 'No space left on device' in outcome.status
    assert f'{release.name}.part' in outcome.status
    assert 'docs/firmware-update.md section 4' in outcome.status
    assert pad.writes() == ['open_card:AB12', f'copy:{release.name}']
    assert pad.calls[-1] == 'unlock'


def test_a_card_that_cannot_be_read_stops_before_the_copy(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path)

    def unreadable(card: str) -> list[str]:
        raise OSError(5, 'Input/output error', card)

    outcome = flash(FlashRequest(latest=True), replace(pad.adapters(), card_names=unreadable))

    assert not outcome.ok
    assert 'Input/output error' in outcome.status
    assert 'nothing was written' in outcome.status
    assert pad.writes() == ['open_card:AB12']
    assert pad.calls[-1] == 'unlock'


def test_a_restart_that_fails_leaves_the_file_on_the_card_and_says_so(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path, reboot_error=HidRequestError('the duckyPad did not answer'))
    release, data = pad.release

    outcome = flash(FlashRequest(latest=True), pad.adapters())

    assert not outcome.ok
    assert 'did not answer' in outcome.status
    assert f'{release.name} is on its card' in outcome.status
    assert pad.card_tree() == {release.name: data}
    assert pad.writes()[-1] == 'reboot:AB12'
    assert pad.calls[-1] == 'unlock'


# --- after the reboot -------------------------------------------------------------------------


def test_a_pad_that_does_not_come_back_stops_with_the_recovery_steps(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path, comes_back=False)

    outcome = flash(FlashRequest(latest=True), pad.adapters())

    assert not outcome.ok
    assert f'{int(FLASH_WAIT_S)} s' in outcome.status
    assert 'docs/firmware-update.md' in outcome.status


@pytest.mark.parametrize('version', ['3.3.5', '3.3.6'], ids=['same_version', 'newer_version'])
def test_a_pad_that_never_drops_off_usb_did_not_restart_and_keeps_the_file(tmp_path: Path, version: str) -> None:
    # the old firmware still answering must not count as the pad coming back (the pad runs 3.3.5)
    pad = FakeFlashPad(tmp_path, release=official(version=version), never_restarts=True)
    release, data = pad.release

    outcome = flash(FlashRequest(latest=True, yes=True), pad.adapters())

    assert not outcome.ok
    assert 'did not restart' in outcome.status
    assert f'{release.name} is still on its card' in outcome.status
    assert 'docs/firmware-update.md section 4' in outcome.status
    assert pad.card_tree() == {release.name: data}


def test_a_same_version_flash_that_restarted_says_the_version_cannot_prove_the_install(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path, release=official(version='3.3.5'))  # the pad runs 3.3.5

    outcome = flash(FlashRequest(latest=True, yes=True), pad.adapters())

    assert outcome.ok, outcome
    assert 'a same version cannot prove the install' in outcome.status


def test_a_pad_back_on_the_old_version_did_not_install_it(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path, back_version='3.3.5')

    outcome = flash(FlashRequest(latest=True), pad.adapters())

    assert not outcome.ok
    assert 'runs 3.3.5, not 3.3.6' in outcome.status


def test_a_local_build_outside_the_window_installs_but_is_reported(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path, back_version='4.0.0')
    path, _name, _data = _local_pro(pad, version='4.0.0')

    outcome = flash(FlashRequest(file=path, yes=True), pad.adapters())

    assert not outcome.ok
    assert 'outside the window' in outcome.status


def test_a_fork_build_that_comes_back_is_placed_by_its_fork_api_b187(tmp_path: Path) -> None:
    """A fork numbers its versions on its own: 1.0.0 with fork API 1 is a success, not outside the window."""
    pad = FakeFlashPad(tmp_path, back_version='1.0.0', back_fork_api=1)
    path, _name, _data = _local_pro(pad, version='1.0.0')

    outcome = flash(FlashRequest(file=path, yes=True), pad.adapters())

    assert outcome.ok
    assert outcome.status == 'done: the duckyPad runs 1.0.0'


def test_a_fork_build_with_a_newer_fork_api_is_reported(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path, back_version='1.0.0', back_fork_api=2)
    path, _name, _data = _local_pro(pad, version='1.0.0')

    outcome = flash(FlashRequest(file=path, yes=True), pad.adapters())

    assert not outcome.ok
    assert 'outside the window' in outcome.status


# --- the dry run ------------------------------------------------------------------------------


def test_a_dry_run_checks_everything_and_writes_nothing(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path)

    outcome = flash(FlashRequest(latest=True, dry_run=True), pad.adapters())

    assert outcome.ok, outcome
    assert pad.writes() == []
    assert pad.card_tree() == {}
    assert 'find_drive:AB12' in pad.calls
    assert any('would copy' in step for step in outcome.steps)
    assert 'dry run' in outcome.status


def test_a_dry_run_reads_a_card_that_is_already_mounted(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path, mounted=True)
    (pad.card / 'DPP_FW_3.3.5_7e717835.bin').write_bytes(b'old')

    outcome = flash(FlashRequest(latest=True, dry_run=True), pad.adapters())

    assert not outcome.ok
    assert 'DPP_FW_3.3.5_7e717835.bin' in outcome.status
    assert pad.writes() == []


def test_a_dry_run_still_refuses_what_a_flash_would_ask(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path)
    path, _name, _data = _local_pro(pad)

    outcome = flash(FlashRequest(file=path, dry_run=True), pad.adapters())

    assert outcome.refused == ('Local firmware file',)
    assert pad.writes() == []


# --- to a card in a card reader -----------------------------------------------------------------


def test_to_card_copies_the_file_only(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path, scan_result=None)
    release, data = pad.release

    outcome = flash(FlashRequest(latest=True, to_card=str(pad.card)), pad.adapters())

    assert outcome.ok, outcome
    assert pad.card_tree() == {release.name: data}
    assert pad.writes() == [f'copy:{release.name}']
    assert 'scan' not in pad.calls
    assert 'lock' not in pad.calls


def test_to_card_needs_a_folder_and_a_pro(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path)
    with pytest.raises(FlashError, match='not a folder'):
        flash(FlashRequest(latest=True, to_card=str(tmp_path / 'none')), pad.adapters())
    with pytest.raises(FlashError, match='from its card'):
        flash(FlashRequest(latest=True, to_card=str(pad.card), model='2020'), pad.adapters())


# --- the 2020 ---------------------------------------------------------------------------------


def test_a_2020_is_checked_then_refused_with_the_manual_dfu_steps(tmp_path: Path) -> None:
    pad = FakeFlashPad(
        tmp_path, scan_result=[pad_info(DP_MODEL_OG_DUCKYPAD)], release=official(DP_MODEL_OG_DUCKYPAD, '3.0.4')
    )

    outcome = flash(FlashRequest(latest=True, yes=True), pad.adapters())

    assert not outcome.ok
    assert 'dfu-util' in ' '.join(outcome.steps)
    assert 'duckypad_v3.0.4.dfu' in ' '.join(outcome.steps)
    assert pad.writes() == []


def test_a_2020_dry_run_passes_and_lists_the_manual_steps(tmp_path: Path) -> None:
    pad = FakeFlashPad(
        tmp_path, scan_result=[pad_info(DP_MODEL_OG_DUCKYPAD)], release=official(DP_MODEL_OG_DUCKYPAD, '3.0.4')
    )

    outcome = flash(FlashRequest(latest=True, dry_run=True, yes=True), pad.adapters())

    assert outcome.ok, outcome
    assert 'DFU button' in ' '.join(outcome.steps)


def test_a_2020_in_its_bootloader_is_not_scanned_but_its_file_is_checked(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path, scan_result=[])
    path = pad.local_file('duckypad_v3.0.4.dfu', dfuse_file(bad_crc=True))
    with pytest.raises(FlashError, match='CRC'):
        flash(FlashRequest(file=path, model='2020', yes=True, dry_run=True), pad.adapters())

    good = pad.local_file('duckypad_v3.0.4.dfu', dfuse_file())
    assert flash(FlashRequest(file=good, model='2020', yes=True, dry_run=True), pad.adapters()).ok


# --- the request ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ('request_', 'reason'),
    [
        (FlashRequest(), 'one of --file or --latest'),
        (FlashRequest(file='x', latest=True), 'one of --file or --latest'),
        (FlashRequest(latest=True, model='2021'), 'unknown model'),
    ],
)
def test_a_request_that_names_nothing_is_refused(tmp_path: Path, request_: FlashRequest, reason: str) -> None:
    pad = FakeFlashPad(tmp_path)
    with pytest.raises(FlashError, match=reason):
        flash(request_, pad.adapters())
    assert pad.calls == []
