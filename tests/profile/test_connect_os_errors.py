"""B170: an OS error in any device or load step of Connect ends in a dialog and restores the previous target (B6)."""

import shutil
import zipfile
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import hid
import pytest
from app_state_support import make_session
from connect_fakes import OLD_DISPLAY, ConnectRun, FakeGui, make_connect_run
from device.fake_hid import FakeFirmware, FakeHidBus
from profile_support import TREES, make_setting

from dpconfig.adapters import dp20_dumpsd, hid_common, profile_store, profile_transfer, text_io
from dpconfig.adapters.load_report import LoadReport
from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD, DuckyPadDevice
from dpconfig.domain.domain_errors import ProfileImportError, ProfileLoadError
from dpconfig.domain.dp_constants import user_header_dot_txt


USBMSC = 3
BYTE_ORDER_MARK = '\ufeff'
OLD_INFO = {'dp_model': DP_MODEL_DUCKYPAD_PRO, 'serial': 'OLD', 'hid_path': b'old'}
PRO = {'dp_model': DP_MODEL_DUCKYPAD_PRO, 'serial': 'PRO', 'hid_path': b'pro', 'fw_version': '3.0.0'}
DP20 = {'dp_model': DP_MODEL_OG_DUCKYPAD, 'serial': 'OG', 'hid_path': b'dp20', 'fw_version': '3.0.4'}
COMMON_STEPS = ['scan', 'fw_compatible', 'sync_rtc', 'load_tree']
STEPS = [
    *[(PRO, step) for step in [*COMMON_STEPS, 'msc_drive']],
    *[(DP20, step) for step in [*COMMON_STEPS, 'wait_for_start', 'dump_sd']],
]


def _connect_from_a_pro(tmp_path: Path, gui: FakeGui, **deps: object) -> ConnectRun:
    device = DuckyPadDevice()
    device.device_type, device.connection_type, device.info_dict = DP_MODEL_DUCKYPAD_PRO, USBMSC, OLD_INFO
    old_profiles: list[Any] = ['old profiles']
    state = make_session(device=device, settings=make_setting(), profiles=old_profiles, root_path='E:/')
    return make_connect_run(tmp_path, gui, state, **deps)


def _assert_restored(run: ConnectRun, gui: FakeGui) -> None:
    state, device = run.state, run.state.device
    assert (device.device_type, device.connection_type, device.info_dict) == (DP_MODEL_DUCKYPAD_PRO, USBMSC, OLD_INFO)
    assert (state.root_path, state.profiles, gui.display) == ('E:/', ['old profiles'], OLD_DISPLAY)


def _only_error(gui: FakeGui) -> str:
    (error,) = [call for call in gui.calls if call.startswith(('error:', 'info:'))]
    return error


def _raiser(error: Exception) -> Callable[..., object]:
    def call(*args: object, **kwargs: object) -> object:
        del args, kwargs
        raise error

    return call


@pytest.mark.parametrize(('info', 'step'), STEPS, ids=[f'{info["serial"]}-{step}' for info, step in STEPS])
def test_os_error_in_a_step_shows_a_dialog_and_restores(tmp_path: Path, info: dict[str, object], step: str) -> None:
    gui = FakeGui(scan=[info], drive=str(TREES / 'pro_typical'))
    run = _connect_from_a_pro(tmp_path, gui, **{step: _raiser(OSError('it is gone'))})
    run.connect_button_click()
    text = _only_error(gui)
    assert 'it is gone' in text
    assert 'No profiles were loaded' in text
    _assert_restored(run, gui)


@pytest.mark.parametrize('error', [TypeError, AttributeError, RuntimeError, ValueError])
def test_programming_error_is_not_hidden(tmp_path: Path, error: type[Exception]) -> None:
    gui = FakeGui(scan=[PRO])
    run = _connect_from_a_pro(tmp_path, gui, sync_rtc=_raiser(error('bug')))
    with pytest.raises(error, match='bug'):
        run.connect_button_click()
    _assert_restored(run, gui)


@pytest.mark.parametrize('step', ['sync_rtc', 'dump_sd'])
def test_dp20_unplugged_before_a_real_device_call(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, step: str) -> None:
    monkeypatch.setattr(hid, 'device', FakeHidBus().device)
    real = {'sync_rtc': hid_common.duckypad_sync_rtc, 'dump_sd': dp20_dumpsd.dump_sd}
    gui = FakeGui(scan=[DP20])
    run = _connect_from_a_pro(tmp_path, gui, hid_dump_path=str(tmp_path / 'dump'), **{step: real[step]})
    run.connect_button_click()
    assert 'open failed' in _only_error(gui)
    _assert_restored(run, gui)


def test_damaged_reply_of_the_dump_shows_a_dialog(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A folder name without its end used to raise a bare ``ValueError``."""
    bus = FakeHidBus()
    fw = bus.add_device(b'dp20', FakeFirmware(model=DP_MODEL_OG_DUCKYPAD))
    fw.walk = [[4, 1] + [0x41] * 62]
    monkeypatch.setattr(hid, 'device', bus.device)
    gui = FakeGui(scan=[DP20])
    run = _connect_from_a_pro(tmp_path, gui, hid_dump_path=str(tmp_path / 'dump'), dump_sd=dp20_dumpsd.dump_sd)
    run.connect_button_click()
    assert 'damaged reply' in _only_error(gui)
    _assert_restored(run, gui)


def test_drive_gone_before_the_header_is_read_loads_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A missing header reads as an empty one, so a Save to the drive would have deleted it."""
    drive = tmp_path / 'drive'
    shutil.copytree(TREES / 'pro_typical', drive)
    read_header = profile_store.read_user_header

    def unplug_then_read(path: str) -> list[str] | None:
        assert Path(path).name == user_header_dot_txt
        shutil.rmtree(drive)
        return read_header(path)

    monkeypatch.setattr(profile_store, 'read_user_header', unplug_then_read)
    gui = FakeGui(scan=[PRO], drive=str(drive))
    run = _connect_from_a_pro(tmp_path, gui)
    run.connect_button_click()
    assert repr(str(drive)) in _only_error(gui)
    _assert_restored(run, gui)


def test_profile_list_that_does_not_decode_shows_a_dialog(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """B171: 0x81 is neither UTF-8 nor cp1252; it used to raise a bare ``UnicodeDecodeError``."""
    monkeypatch.setattr(text_io, 'legacy_encoding', lambda: 'cp1252')
    (tmp_path / 'profile_info.txt').write_bytes(b'1 \x81\n')
    with pytest.raises(ProfileLoadError, match=r'profile_info\.txt'):
        profile_store.load_tree(str(tmp_path), is_dir_for_dp24=True)
    gui = FakeGui(scan=[PRO], drive=str(tmp_path))
    run = _connect_from_a_pro(tmp_path, gui)
    run.connect_button_click()
    assert 'profile_info.txt' in _only_error(gui)
    _assert_restored(run, gui)


@pytest.mark.parametrize('mark', [True, False], ids=['mark', 'no mark'])
@pytest.mark.parametrize('encoding', ['utf-16-le', 'utf-16-be'])
def test_profile_list_saved_as_utf16_shows_a_dialog(tmp_path: Path, encoding: str, mark: bool) -> None:
    """dpc-ego: it opened with no profiles and did not say why."""
    shutil.copytree(TREES / 'pro_typical', tmp_path / 'card')
    listing = f'{BYTE_ORDER_MARK if mark else ""}1 Coding\r\n2 Media\r\n'
    (tmp_path / 'card' / 'profile_info.txt').write_bytes(listing.encode(encoding))
    gui = FakeGui(scan=[PRO], drive=str(tmp_path / 'card'))
    run = _connect_from_a_pro(tmp_path, gui)
    run.connect_button_click()
    text = _only_error(gui)
    assert 'profile_info.txt' in text
    assert 'UTF-16' in text
    assert 'Save it as UTF-8' in text
    _assert_restored(run, gui)


@pytest.mark.parametrize('listing', [b'', b' \n\n', bytes(9)], ids=['empty', 'blank', 'only NUL bytes'])
def test_profile_list_without_text_still_loads_no_profiles(tmp_path: Path, listing: bytes) -> None:
    (tmp_path / 'profile_info.txt').write_bytes(listing)
    assert profile_store.load_tree(str(tmp_path), is_dir_for_dp24=True).profiles == []


@pytest.mark.parametrize('info', [PRO, DP20], ids=['pro', 'dp20'])
def test_load_error_of_a_2020_names_the_card_not_its_copy(tmp_path: Path, info: dict[str, object]) -> None:
    """B173: the path in the error is in ``hid_dump``, which each Connect deletes and reads again."""
    error = ProfileLoadError('replace the file')
    gui = FakeGui(scan=[info], drive=str(tmp_path))
    run = _connect_from_a_pro(tmp_path, gui, load_tree=_raiser(error))
    run.connect_button_click()
    text = _only_error(gui)
    assert 'replace the file' in text
    assert ('card reader' in text) == (info is DP20)
    _assert_restored(run, gui)


def test_drive_unmounted_during_the_load_whose_mount_point_stays(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Linux with a fixed mount point: the empty folder under it is on another device."""
    devices = iter([1, 2])
    real_stat = Path.stat

    def stat(self: Path, *, follow_symlinks: bool = True) -> object:
        if self == tmp_path:
            return SimpleNamespace(st_dev=next(devices))
        return real_stat(self, follow_symlinks=follow_symlinks)

    monkeypatch.setattr(profile_store, 'profile_reader', SimpleNamespace(build_profile=lambda root: []))
    monkeypatch.setattr(profile_store, 'load_report', SimpleNamespace(scan_load=lambda *args, **kwargs: LoadReport()))
    monkeypatch.setattr(Path, 'stat', stat)
    with pytest.raises(FileNotFoundError):
        profile_store.load_tree(str(tmp_path), is_dir_for_dp24=True)


@pytest.mark.parametrize('damage', ['unreadable', 'undecodable'])
def test_config_that_cannot_be_read_loads_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, damage: str) -> None:
    """B172: it loaded as a profile without keys, and the next Save wrote that over the file."""
    monkeypatch.setattr(text_io, 'legacy_encoding', lambda: 'cp1252')
    config = tmp_path / 'profile_A' / 'config.txt'
    config.parent.mkdir()
    (tmp_path / 'profile_info.txt').write_bytes(b'1 A\n')
    if damage == 'unreadable':
        config.mkdir()
    else:
        config.write_bytes(b'z1 \x81\n')
    gui = FakeGui(scan=[PRO], drive=str(tmp_path))
    run = _connect_from_a_pro(tmp_path, gui)
    run.connect_button_click()
    assert 'profile_A' in _only_error(gui)
    _assert_restored(run, gui)
    with zipfile.ZipFile(tmp_path / 'one.zip', 'w') as archive:
        archive.writestr('profile_A/config.txt', b'z1 \x81\n')
    with pytest.raises(ProfileImportError, match='Import Failed'):
        profile_transfer.import_profile_zip(str(tmp_path / 'one.zip'), str(tmp_path / 'temp'), DP_MODEL_DUCKYPAD_PRO)
