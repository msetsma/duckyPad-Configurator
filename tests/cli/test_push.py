"""F13 ``push``: Connect and Save without a window, over the record fakes (no device, no network).

A Pro's drive is a folder (``FakePad.card``); the app's own loader, planner, backup and
file copy write it, so these tests check what reaches the "card", not only the calls.
"""

import shutil
from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from profile_support import TREES

from cli.push_fakes import FakePad, pad_info
from dpconfig.domain.device_model import DP_MODEL_OG_DUCKYPAD
from dpconfig.domain.domain_errors import DeviceError, EjectTimeoutError, EjectUnconfirmedError, SyncDeleteError
from dpconfig.entrypoints.cli.push import DONE_STATUS, PushAdapters, PushError, PushRequest, push
from dpconfig.entrypoints.common.device_wiring import SaveUi
from dpconfig.service_layer import profile_delete_confirm, stale_key_files
from dpconfig.service_layer.ui_ports import DeviceInfo, SaveDeps


def _copy(tree: str, to: Path) -> Path:
    shutil.copytree(TREES / tree, to)
    return to


def _pro(tmp_path: Path, scan: Sequence[DeviceInfo] | None = (pad_info(),)) -> FakePad:
    return FakePad(tmp_path=tmp_path, card=_copy('pro_typical', tmp_path / 'card'), scan=scan)


def _folder(tmp_path: Path, tree: str = 'pro_typical') -> Path:
    return _copy(tree, tmp_path / 'folder')


def _profiles(root: Path) -> list[str]:
    return (root / 'profile_info.txt').read_text(encoding='utf-8').split()


def _tree(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob('*')) if p.is_file()}


def _drop_key_lines(folder: Path, profile: str, key: int) -> None:
    """Remove every ``config.txt`` line of ``key`` (its name and its settings), as if it were never assigned."""
    config = folder / profile / 'config.txt'
    lines = config.read_text(encoding='utf-8').splitlines(keepends=True)
    kept = [text for text in lines if not (len(text.split()) > 1 and text.split()[1] == str(key) and text[0].islower())]
    kept = [text for text in kept if not text.startswith(f'z{key} ')]
    config.write_text(''.join(kept), encoding='utf-8')


def _raising(error: BaseException) -> Callable[..., None]:
    def fail(*args: object) -> None:
        del args
        raise error

    return fail


def _failing_save(pad: FakePad, **changes: Callable[..., None]) -> PushAdapters:
    """The pad's adapters with some Save deps replaced, such as an eject that times out."""

    def save_deps(ui: SaveUi) -> SaveDeps:
        return replace(pad.save_deps(ui), **changes)

    return replace(pad.adapters(), save_deps=save_deps)


def test_push_writes_the_folder_to_the_pro_then_ejects_reboots_and_shows_the_profile(tmp_path: Path) -> None:
    pad = _pro(tmp_path)
    folder = _folder(tmp_path)
    (folder / 'profile_Coding' / 'key2.txt').write_text('STRING pushed\n', encoding='utf-8')

    outcome = push(PushRequest(folder=str(folder), profile='Media'), pad.adapters())

    assert outcome.ok, outcome
    assert (pad.card / 'profile_Coding' / 'key2.txt').read_text(encoding='utf-8') == 'STRING pushed\n'
    assert (pad.card / 'profile_Coding' / 'key2.dsb').is_file()
    assert pad.calls[0] == 'scan'
    assert pad.calls[-3:] == ['eject', 'reset:0', 'show_profile:Media']
    assert list((tmp_path / 'backups').iterdir())  # the model backup and the copy of the card


def test_push_refuses_to_delete_a_profile_without_yes_and_writes_nothing(tmp_path: Path) -> None:
    pad = _pro(tmp_path)
    folder = _folder(tmp_path)
    shutil.rmtree(folder / 'profile_Gaming')
    (folder / 'profile_info.txt').write_text('1 Coding\n2 Media\n', encoding='utf-8')
    before = sorted(p.relative_to(pad.card).as_posix() for p in pad.card.rglob('*'))

    outcome = push(PushRequest(folder=str(folder)), pad.adapters())

    assert not outcome.ok
    assert outcome.refused == (profile_delete_confirm.CONFIRM_TITLE,)
    assert sorted(p.relative_to(pad.card).as_posix() for p in pad.card.rglob('*')) == before
    assert 'eject' not in pad.calls


def test_push_with_yes_deletes_the_profile_the_folder_lacks(tmp_path: Path) -> None:
    pad = _pro(tmp_path)
    folder = _folder(tmp_path)
    shutil.rmtree(folder / 'profile_Gaming')
    (folder / 'profile_info.txt').write_text('1 Coding\n2 Media\n', encoding='utf-8')

    outcome = push(PushRequest(folder=str(folder), yes=True), pad.adapters())

    assert outcome.ok, outcome
    assert not (pad.card / 'profile_Gaming').exists()
    assert _profiles(pad.card) == ['1', 'Coding', '2', 'Media']


def test_push_keeps_what_the_load_of_the_card_skipped(tmp_path: Path) -> None:
    """B4: a file the app does not read stays on the card, though the folder lacks it."""
    pad = _pro(tmp_path)
    folder = _folder(tmp_path)
    (pad.card / 'notes.txt').write_text('mine\n', encoding='utf-8')

    outcome = push(PushRequest(folder=str(folder)), pad.adapters())

    assert outcome.ok, outcome
    assert (pad.card / 'notes.txt').read_text(encoding='utf-8') == 'mine\n'


def test_push_keeps_the_card_user_header_when_the_folder_has_none(tmp_path: Path) -> None:
    pad = _pro(tmp_path)
    folder = _folder(tmp_path)
    header = (pad.card / 'user_header.txt').read_bytes()
    (folder / 'user_header.txt').unlink()

    outcome = push(PushRequest(folder=str(folder)), pad.adapters())

    assert outcome.ok, outcome
    assert (pad.card / 'user_header.txt').read_bytes() == header


def test_an_empty_folder_user_header_clears_the_card_header(tmp_path: Path) -> None:
    """Only a missing user_header.txt keeps the card's; an empty one is the user clearing it."""
    pad = _pro(tmp_path)
    folder = _folder(tmp_path)
    (folder / 'user_header.txt').write_text('', encoding='utf-8')
    (folder / 'profile_Coding' / 'key5.txt').unlink()  # its USE_UH needs the header
    _drop_key_lines(folder, 'profile_Coding', 5)

    outcome = push(PushRequest(folder=str(folder)), pad.adapters())

    assert outcome.ok, outcome
    assert not (pad.card / 'user_header.txt').exists()


def test_a_folder_whose_load_skipped_a_key_is_refused_before_the_scan(tmp_path: Path) -> None:
    """Save would delete the card's key 2, which the folder still has as a file but not in config.txt."""
    pad = _pro(tmp_path)
    folder = _folder(tmp_path)
    _drop_key_lines(folder, 'profile_Coding', 2)
    before = _tree(pad.card)

    with pytest.raises(PushError, match=r'profile_Coding/key2\.txt .*--allow-skipped'):
        push(PushRequest(folder=str(folder), yes=True), pad.adapters())

    assert pad.calls == []
    assert _tree(pad.card) == before


def test_a_folder_with_a_lost_config_line_is_refused(tmp_path: Path) -> None:
    pad = _pro(tmp_path)
    folder = _folder(tmp_path)
    with (folder / 'profile_Coding' / 'config.txt').open('a', encoding='utf-8') as config:
        config.write('NOT_A_SETTING 1\n')

    with pytest.raises(PushError, match='NOT_A_SETTING'):
        push(PushRequest(folder=str(folder)), pad.adapters())
    assert pad.calls == []


def test_allow_skipped_pushes_and_keeps_the_card_files_of_the_skipped_key(tmp_path: Path) -> None:
    pad = _pro(tmp_path)
    folder = _folder(tmp_path)
    _drop_key_lines(folder, 'profile_Coding', 2)
    (pad.card / 'profile_Coding' / 'key2.dsb').write_bytes(b'old')
    key2 = (pad.card / 'profile_Coding' / 'key2.txt').read_bytes()

    outcome = push(PushRequest(folder=str(folder), allow_skipped=True), pad.adapters())

    assert outcome.ok, outcome
    assert (pad.card / 'profile_Coding' / 'key2.txt').read_bytes() == key2
    assert (pad.card / 'profile_Coding' / 'key2.dsb').read_bytes() == b'old'
    assert 'z2 ' not in (pad.card / 'profile_Coding' / 'config.txt').read_text(encoding='utf-8')


@pytest.mark.parametrize(
    ('change', 'error'),
    [
        ('eject', EjectTimeoutError('the eject did not end')),
        ('eject', EjectUnconfirmedError('the drive was not flushed')),
        ('apply_sync', DeviceError('no reply')),
        ('apply_sync', SyncDeleteError('delete failed')),
        ('apply_sync', OSError('disk full')),
    ],
)
def test_a_save_that_fails_is_not_done(tmp_path: Path, change: str, error: BaseException) -> None:
    pad = _pro(tmp_path)

    outcome = push(PushRequest(folder=str(_folder(tmp_path))), _failing_save(pad, **{change: _raising(error)}))

    assert not outcome.ok
    assert outcome.status != DONE_STATUS
    assert not any(call.startswith('show_profile') for call in pad.calls)


def test_a_refused_stale_key_question_stops_the_push_and_writes_nothing(tmp_path: Path) -> None:
    """An old key3-release.dsb the card load skipped would belong to the folder's new key 3."""
    pad = _pro(tmp_path)
    (pad.card / 'profile_Media' / 'key9-release.dsb').write_bytes(b'old')
    folder = _folder(tmp_path)
    (folder / 'profile_Media' / 'key9.txt').write_text('STRING new\n', encoding='utf-8')
    with (folder / 'profile_Media' / 'config.txt').open('a', encoding='utf-8') as config:
        config.write('z9 New\n')
    before = _tree(pad.card)

    outcome = push(PushRequest(folder=str(folder)), pad.adapters())

    assert not outcome.ok
    assert outcome.refused == (stale_key_files.STALE_TITLE,)
    assert _tree(pad.card) == before
    assert 'eject' not in pad.calls


def test_a_to_folder_that_is_not_a_folder_stops_before_the_scan(tmp_path: Path) -> None:
    pad = _pro(tmp_path)
    with pytest.raises(PushError, match='not a folder'):
        push(PushRequest(folder=str(_folder(tmp_path)), to_folder=str(tmp_path / 'gone'), model='pro'), pad.adapters())
    assert pad.calls == []


@pytest.mark.parametrize(
    ('request_fields', 'message'),
    [
        ({'profile': 'Nope'}, "no profile named 'Nope'"),
        ({'to_folder': 'x'}, '--to-folder needs --model'),
        ({'model': 'pad'}, "unknown model 'pad'"),
    ],
)
def test_a_request_that_names_nothing_stops_before_the_scan(
    tmp_path: Path, request_fields: dict[str, Any], message: str
) -> None:
    pad = _pro(tmp_path)
    with pytest.raises(PushError, match=message):
        push(PushRequest(folder=str(_folder(tmp_path)), **request_fields), pad.adapters())
    assert pad.calls == []


def test_a_missing_or_empty_folder_stops_before_the_scan(tmp_path: Path) -> None:
    pad = _pro(tmp_path)
    with pytest.raises(PushError, match='not a folder'):
        push(PushRequest(folder=str(tmp_path / 'gone')), pad.adapters())
    with pytest.raises(PushError, match='no profile to push'):
        push(PushRequest(folder=str(_copy('empty_card', tmp_path / 'empty'))), pad.adapters())
    assert pad.calls == []


def test_two_pads_without_a_serial_are_refused(tmp_path: Path) -> None:
    pad = _pro(tmp_path, scan=[pad_info(serial='AB12'), pad_info(serial='CD34')])

    outcome = push(PushRequest(folder=str(_folder(tmp_path))), pad.adapters())

    assert not outcome.ok
    assert 'More than one duckyPad matches' in outcome.errors[0]
    assert pad.calls == ['scan']


def test_serial_picks_one_of_two_pads(tmp_path: Path) -> None:
    pad = _pro(tmp_path, scan=[pad_info(serial='AB12'), pad_info(serial='CD34')])

    outcome = push(PushRequest(folder=str(_folder(tmp_path)), serial='CD34'), pad.adapters())

    assert outcome.ok, outcome
    assert 'get_drive:DP24_CD34' in pad.calls


def test_no_matching_pad_never_falls_back_to_a_folder(tmp_path: Path) -> None:
    pad = _pro(tmp_path)

    outcome = push(PushRequest(folder=str(_folder(tmp_path)), model='2020'), pad.adapters())

    assert not outcome.ok
    assert pad.calls == ['scan']


def test_a_failed_scan_is_refused_on_every_platform(tmp_path: Path) -> None:
    pad = _pro(tmp_path, scan=None)

    outcome = push(PushRequest(folder=str(_folder(tmp_path))), pad.adapters())

    assert not outcome.ok
    assert pad.calls == ['scan']


def test_a_firmware_outside_the_window_is_refused_even_with_yes(tmp_path: Path) -> None:
    pad = _pro(tmp_path, scan=[pad_info(fw='2.0.0')])

    outcome = push(PushRequest(folder=str(_folder(tmp_path)), yes=True), pad.adapters())

    assert not outcome.ok
    assert pad.calls == ['scan']


def _dp20_pad(tmp_path: Path) -> FakePad:
    return FakePad(
        tmp_path=tmp_path,
        card=_copy('dp20_typical', tmp_path / 'card'),
        scan=[pad_info(DP_MODEL_OG_DUCKYPAD, fw='3.0.1')],
    )


def test_a_pro_folder_is_never_pushed_to_a_2020(tmp_path: Path) -> None:
    """dpc-7yv: a Pro's folder is refused on a 2020 right after the scan, before any other device step."""
    pad = _dp20_pad(tmp_path)

    with pytest.raises(PushError, match='is for a duckyPad Pro, and the target is a duckyPad 2020'):
        push(PushRequest(folder=str(_folder(tmp_path)), folder_model='pro'), pad.adapters())

    assert 'hid_sync' not in pad.calls


def test_a_pro_folder_without_folder_model_is_refused_by_its_keys(tmp_path: Path) -> None:
    """dpc-7yv: read for the 2020 target, the Pro folder's key 20 tells it is a Pro's."""
    pad = _dp20_pad(tmp_path)

    with pytest.raises(PushError, match='for a duckyPad Pro, not a duckyPad 2020'):
        push(PushRequest(folder=str(_folder(tmp_path))), pad.adapters())

    assert 'hid_sync' not in pad.calls


def test_a_folder_model_other_than_model_stops_before_the_scan(tmp_path: Path) -> None:
    pad = _pro(tmp_path)

    with pytest.raises(PushError, match='is for a duckyPad 2020, and the target is a duckyPad Pro'):
        push(
            PushRequest(folder=str(_folder(tmp_path, 'dp20_typical')), model='pro', folder_model='2020'), pad.adapters()
        )

    assert pad.calls == []


def test_push_of_a_2020_folder_to_a_2020_syncs_over_hid_and_reboots(tmp_path: Path) -> None:
    pad = FakePad(
        tmp_path=tmp_path,
        card=_copy('dp20_typical', tmp_path / 'card'),
        scan=[pad_info(DP_MODEL_OG_DUCKYPAD, fw='3.0.1')],
    )
    folder = _folder(tmp_path, 'dp20_typical')
    (folder / 'profile_Default' / 'key1.txt').write_text('STRING pushed\n', encoding='utf-8')

    outcome = push(PushRequest(folder=str(folder), profile='Photoshop'), pad.adapters())

    assert outcome.ok, outcome
    assert pad.calls[-4:] == ['hid_sync', 'reset:0', 'mirror', 'show_profile:Photoshop']
