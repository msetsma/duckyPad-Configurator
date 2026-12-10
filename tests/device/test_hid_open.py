"""hid_open.open_path: the non-exclusive open on macOS (F6), and every HID open of the app goes through it."""

import ast
import logging
import sys
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from device.fake_hid import FakeFirmware, FakeHidBus, FakeSdCard
from dpconfig.adapters import dp20_dumpsd, hid_common, hid_find, hid_op, hid_open, sync_exec
from dpconfig.domain.domain_errors import DeviceReplyError
from dpconfig.domain.dp_constants import profile_info_dot_txt
from dpconfig.service_layer import connect_prompts


class _Handle:
    def __init__(self, log: list[str]) -> None:
        self.log = log

    def open_path(self, path: bytes) -> None:
        self.log.append(f'open {path.decode()}')


@pytest.fixture(autouse=True)
def _fresh_setter() -> Iterator[None]:
    hid_open._non_exclusive_setter.cache_clear()
    yield
    hid_open._non_exclusive_setter.cache_clear()


def _fake_setter(monkeypatch: pytest.MonkeyPatch, log: list[str], *, taken: bool = True) -> None:
    def set_non_exclusive() -> bool:
        log.append('non-exclusive')
        return taken

    monkeypatch.setattr(hid_open, '_non_exclusive_setter', lambda: set_non_exclusive)


def test_mac_sets_the_non_exclusive_mode_before_every_open(
    monkeypatch: pytest.MonkeyPatch, platform: Callable[[str], None]
) -> None:
    platform('darwin')
    log: list[str] = []
    _fake_setter(monkeypatch, log)
    hid_open.open_path(_Handle(log), b'a')
    hid_open.open_path(_Handle(log), b'b')
    assert log == ['non-exclusive', 'open a', 'non-exclusive', 'open b']


@pytest.mark.parametrize('name', ['linux', 'win32', 'cygwin'])
def test_other_platforms_open_as_before(
    monkeypatch: pytest.MonkeyPatch, platform: Callable[[str], None], name: str
) -> None:
    platform(name)
    log: list[str] = []
    _fake_setter(monkeypatch, log)
    hid_open.open_path(_Handle(log), b'a')
    assert log == ['open a']


def test_mode_not_taken_is_logged_and_the_open_goes_on(
    monkeypatch: pytest.MonkeyPatch, platform: Callable[[str], None], caplog: pytest.LogCaptureFixture
) -> None:
    platform('darwin')
    log: list[str] = []
    _fake_setter(monkeypatch, log, taken=False)
    with caplog.at_level(logging.WARNING, logger=hid_open.__name__):
        hid_open.open_path(_Handle(log), b'a')
    assert log == ['non-exclusive', 'open a']
    assert 'did not take the non-exclusive open mode' in caplog.text


class _LibWithoutSymbols:
    def __init__(self, name: str) -> None:
        self.name = name


def test_missing_symbol_falls_back_to_the_default_open_and_logs_once(
    monkeypatch: pytest.MonkeyPatch, platform: Callable[[str], None], caplog: pytest.LogCaptureFixture
) -> None:
    platform('darwin')
    monkeypatch.setattr(hid_open.ctypes, 'CDLL', _LibWithoutSymbols)
    log: list[str] = []
    with caplog.at_level(logging.WARNING, logger=hid_open.__name__):
        hid_open.open_path(_Handle(log), b'a')
        hid_open.open_path(_Handle(log), b'b')
    assert log == ['open a', 'open b']
    assert caplog.text.count('hidapi has no non-exclusive open') == 1


def test_unloadable_library_falls_back_to_the_default_open(
    monkeypatch: pytest.MonkeyPatch, platform: Callable[[str], None]
) -> None:
    def no_library(name: str) -> None:
        raise OSError(f'cannot load {name}')

    platform('darwin')
    monkeypatch.setattr(hid_open.ctypes, 'CDLL', no_library)
    log: list[str] = []
    hid_open.open_path(_Handle(log), b'a')
    assert log == ['open a']


@pytest.mark.skipif(sys.platform != 'darwin', reason='the hid wheel exports hid_darwin_* only on macOS')
def test_the_installed_hid_wheel_takes_the_non_exclusive_mode() -> None:
    setter = hid_open._non_exclusive_setter()
    assert setter is not None
    assert setter() is True


def _sync_rtc(_tmp: Path) -> None:
    hid_common.duckypad_sync_rtc(b'pad')


def _read_profile_list(_tmp: Path) -> None:
    hid_find._read_profile_list(b'pad')


def _reset(_tmp: Path) -> None:
    hid_op.duckypad_hid_sw_reset({'serial': '1A2B3C4D', 'hid_path': b'pad'})


def _show(_tmp: Path) -> None:
    # The fake pad has loaded no profile of that name, so it answers INVALID_ARG after the open.
    with pytest.raises(DeviceReplyError):
        hid_op.show_profile({'serial': '1A2B3C4D', 'hid_path': b'pad'}, 'work')


def _dump(tmp: Path) -> None:
    dp20_dumpsd.dump_sd(b'pad', str(tmp / 'dump'), str(tmp / 'backups'))


def _sync(_tmp: Path) -> None:
    sync_exec.apply_ops_hid(b'pad', [])


SITES = {
    'hid_common.query_info': lambda _tmp: hid_common.query_info(b'pad'),
    'hid_common.duckypad_sync_rtc': _sync_rtc,
    'hid_find._read_profile_list': _read_profile_list,
    'hid_op.duckypad_hid_sw_reset': _reset,
    'hid_op.show_profile': _show,
    'dp20_dumpsd.dump_sd': _dump,
    'sync_exec.apply_ops_hid': _sync,
}


@pytest.mark.parametrize('site', SITES)
def test_every_hid_open_goes_through_the_helper(
    hid_bus: FakeHidBus, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, site: str
) -> None:
    fw = hid_bus.add_device(b'pad', FakeFirmware(model=20))
    fw.sd = FakeSdCard({profile_info_dot_txt: b'1 work\n'})
    opened: list[bytes] = []
    real_open = hid_open.open_path

    def recording_open(handle: object, path: bytes) -> None:
        opened.append(path)
        real_open(handle, path)

    monkeypatch.setattr(hid_open, 'open_path', recording_open)
    SITES[site](tmp_path)
    assert opened
    assert opened.count(b'pad') == sum(1 for e in hid_bus.transcript if e.startswith('open '))
    # Every open is closed before the next one and by the end, on the raising path too (_show).
    assert _unclosed_opens(hid_bus.transcript) == 0


def _unclosed_opens(transcript: list[str]) -> int:
    """Opens left without a close; an open while one is still open, or a stray close, fails at once."""
    held = 0
    for entry in transcript:
        if entry.startswith('open '):
            assert held == 0, f'open with a handle still open: {transcript}'
            held += 1
        elif entry.startswith('close '):
            assert held == 1, f'close with no open handle: {transcript}'
            held -= 1
    return held


def test_mac_open_failure_gets_the_input_monitoring_hint(
    hid_bus: FakeHidBus, monkeypatch: pytest.MonkeyPatch, platform: Callable[[str], None]
) -> None:
    platform('darwin')
    _fake_setter(monkeypatch, [])
    hid_bus.add_interface(b'unopenable')
    assert hid_common.scan_duckypads() is None
    hint = connect_prompts.open_failed_hint(sys.platform)
    assert hint is connect_prompts.INPUT_MONITORING_HINT
    assert 'System Settings, Privacy & Security, Input Monitoring' in hint
    assert 'remove it with the - button' in hint
    assert 'off and on is not enough' in hint


def test_linux_open_failure_gets_the_udev_rule_hint(
    hid_bus: FakeHidBus, monkeypatch: pytest.MonkeyPatch, platform: Callable[[str], None]
) -> None:
    """F2 5.4: the hint names the rule the .deb and .rpm install, and replaces the old "run me in sudo"."""
    platform('linux')
    log: list[str] = []
    _fake_setter(monkeypatch, log)
    hid_bus.add_interface(b'unopenable')
    assert hid_common.scan_duckypads() is None
    assert log == []  # no macOS open mode on Linux
    hint = connect_prompts.open_failed_hint(sys.platform)
    assert hint is connect_prompts.UDEV_RULE_HINT
    assert 'install it as /usr/lib/udev/rules.d/41-duckypad.rules' in hint
    assert 'Unplug the duckyPad, plug it back in, then Connect again.' in hint
    assert 'Copy tools/hw/41-duckypad.rules to /etc/udev/rules.d/' in hint
    assert 'sudo udevadm control --reload-rules' in hint
    assert 'run me in sudo' not in connect_prompts.open_failed_text(hint)


@pytest.mark.parametrize('name', ['win32', 'freebsd14', 'cygwin'])
def test_other_platforms_get_no_open_failed_hint(name: str) -> None:
    assert connect_prompts.open_failed_hint(name) is None


def _direct_open_path_calls(source: str) -> list[int]:
    """Line numbers of ``<anything>.open_path(...)`` calls, other than ``hid_open.open_path(...)``."""
    lines = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'open_path':
            owner = node.func.value
            if not (isinstance(owner, ast.Name) and owner.id == 'hid_open'):
                lines.append(node.lineno)
    return lines


def test_scan_finds_a_direct_open_and_allows_the_helper() -> None:
    source = 'dev.open_path(p)\nhid_open.open_path(dev, p)\nhid.device().open_path(p)\n'
    assert _direct_open_path_calls(source) == [1, 3]


def test_no_module_opens_a_hid_path_past_the_helper() -> None:
    package = Path(hid_open.__file__).parents[1]
    direct = [
        f'{path.relative_to(package)}:{line}'
        for path in sorted(package.rglob('*.py'))
        if path != Path(hid_open.__file__)
        for line in _direct_open_path_calls(path.read_text(encoding='utf-8'))
    ]
    assert direct == [], 'open HID paths through hid_open.open_path'
