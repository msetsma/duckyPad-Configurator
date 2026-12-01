"""hid_op drive lookup (psutil + win32api, mocked) and eject command per OS."""

import sys
from collections.abc import Callable
from dataclasses import dataclass
from types import SimpleNamespace

import pytest

import hid_op


@dataclass(frozen=True)
class Part:
    """Shape of psutil's sdiskpart fields the code reads."""

    device: str
    mountpoint: str
    fstype: str
    opts: str


WIN_PARTS = [
    Part('C:\\', 'C:\\', 'NTFS', 'rw,fixed'),
    Part('D:\\', 'D:\\', 'FAT32', 'rw,removable'),
    Part('E:\\', 'E:\\', 'exFAT', 'rw,removable'),
    Part('F:\\', 'F:\\', 'NTFS', 'rw,removable'),
]
LABELS = {'C:\\': 'OS', 'D:\\': 'USB STICK', 'E:\\': ' dp24_1a2b ', 'F:\\': 'DP24_1A2B'}


class FakeWin32Api:
    """Records which mountpoints were queried; exposes pywin32's call name via a namespace."""

    def __init__(self, labels: dict[str, str]) -> None:
        self.labels = labels
        self.queried: list[str] = []

    def volume_information(self, path: str) -> tuple[str, int, int, int, str]:
        self.queried.append(path)
        return (self.labels[path], 0, 255, 0, 'FAT32')


@pytest.fixture
def parts(monkeypatch: pytest.MonkeyPatch) -> Callable[[list[Part]], None]:
    def _set(items: list[Part]) -> None:
        monkeypatch.setattr(hid_op.psutil, 'disk_partitions', lambda *_a, **_k: list(items))

    return _set


@pytest.fixture
def win32(monkeypatch: pytest.MonkeyPatch) -> FakeWin32Api:
    api = FakeWin32Api(LABELS)
    module = SimpleNamespace(GetVolumeInformation=api.volume_information)
    monkeypatch.setattr(hid_op, 'win32api', module, raising=False)
    return api


def test_windows_matches_removable_fat_label(
    parts: Callable[[list[Part]], None], win32: FakeWin32Api, platform: Callable[[str], None]
) -> None:
    parts(WIN_PARTS)
    platform('win32')
    # Case-insensitive, stripped substring match; NTFS F: is never queried.
    assert hid_op.get_duckypad_drive('  DP24_1A2B ') == 'E:\\'
    assert win32.queried == ['D:\\', 'E:\\']


def test_windows_single_removable_fat_drive(
    parts: Callable[[list[Part]], None], win32: FakeWin32Api, platform: Callable[[str], None]
) -> None:
    # The usual case: the Pro is the only removable FAT drive.
    parts([WIN_PARTS[0], WIN_PARTS[2]])
    platform('win32')
    assert hid_op.get_duckypad_drive('DP24_1A2B') == 'E:\\'
    assert win32.queried == ['E:\\']


def test_win32api_is_imported_only_on_windows() -> None:
    # The Windows drive lookup reads volume labels through pywin32's win32api.
    if 'win32' in sys.platform:
        assert hid_op.win32api is sys.modules['win32api']
    else:
        assert not hasattr(hid_op, 'win32api')


def test_windows_no_match_and_no_removable(
    parts: Callable[[list[Part]], None], win32: FakeWin32Api, platform: Callable[[str], None]
) -> None:
    platform('win32')
    parts(WIN_PARTS)
    assert hid_op.get_duckypad_drive('DP20_FFFF') is None
    parts(WIN_PARTS[:1])
    assert hid_op.get_duckypad_drive('DP24_1A2B') is None
    assert win32.queried == ['D:\\', 'E:\\']


POSIX_PARTS = [
    Part('/dev/sda1', '/', 'ext4', 'rw'),
    Part('/dev/sdb1', '/media/me/dp24_1a2b', 'vfat', 'rw'),
    Part('/dev/sdc1', '/media/me/DP24_1A2B1', 'vfat', 'rw'),
]


@pytest.mark.parametrize('name', ['darwin', 'linux'])
def test_posix_first_mountpoint_containing_label(
    parts: Callable[[list[Part]], None], platform: Callable[[str], None], name: str
) -> None:
    parts(POSIX_PARTS)
    platform(name)
    assert hid_op.get_duckypad_drive(' DP24_1A2B ') == '/media/me/dp24_1a2b'
    assert hid_op.get_duckypad_drive('DP24_1A2B1') == '/media/me/DP24_1A2B1'
    assert hid_op.get_duckypad_drive('DP20') is None
    # Any partition qualifies, removable or not, any filesystem.
    assert hid_op.get_duckypad_drive('/') == '/'


def test_unknown_platform_has_no_drive(parts: Callable[[list[Part]], None], platform: Callable[[str], None]) -> None:
    parts(POSIX_PARTS)
    platform('freebsd13')
    assert hid_op.get_duckypad_drive('DP24_1A2B') is None


@pytest.fixture
def shell(monkeypatch: pytest.MonkeyPatch) -> list[object]:
    """Record each eject command (argv list, never a shell string) and each sleep."""
    calls: list[object] = []

    def run(argv: list[str], **kwargs: object) -> SimpleNamespace:
        # No shell; a failed eject returns (never raises) with stderr as text.
        assert kwargs == {'check': False, 'capture_output': True, 'text': True}
        calls.append(argv)
        return SimpleNamespace(returncode=0, stderr='')

    monkeypatch.setattr(hid_op.subprocess, 'run', run)
    monkeypatch.setattr(hid_op.shutil, 'which', lambda name: f'/usr/bin/{name}')
    monkeypatch.setattr(hid_op.time, 'sleep', lambda s: calls.append(f'sleep {s}'))
    return calls


@pytest.mark.parametrize(
    ('name', 'expected'),
    [
        # B19 (fixed in step 5): the mount path is one argument, spaces included.
        ('darwin', ['/usr/bin/diskutil', 'unmountDisk', 'force', '/Volumes/DP24 1A2B']),
        ('linux', ['/usr/bin/umount', '-l', '/Volumes/DP24 1A2B']),
        # Windows only waits one second; the reboot that follows releases the drive.
        ('win32', 'sleep 1'),
        ('freebsd13', 'sleep 1'),
    ],
)
def test_eject_command(shell: list[object], platform: Callable[[str], None], name: str, expected: object) -> None:
    platform(name)
    assert hid_op.eject_drive('/Volumes/DP24 1A2B') is None
    assert shell == [expected]


def test_eject_keeps_shell_metacharacters_in_the_path(shell: list[object], platform: Callable[[str], None]) -> None:
    # B19 (fixed in step 5): no shell, so '; touch pwned' stays part of the path argument.
    platform('linux')
    hid_op.eject_drive('/media/x; touch pwned')
    assert shell == [['/usr/bin/umount', '-l', '/media/x; touch pwned']]


def test_eject_without_the_tool_does_nothing(
    shell: list[object], platform: Callable[[str], None], monkeypatch: pytest.MonkeyPatch
) -> None:
    platform('darwin')
    monkeypatch.setattr(hid_op.shutil, 'which', lambda name: None)
    hid_op.eject_drive('/Volumes/DP24')
    assert shell == []


def test_failed_eject_is_logged(
    platform: Callable[[str], None], monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    platform('linux')
    monkeypatch.setattr(hid_op.shutil, 'which', lambda name: f'/bin/{name}')
    monkeypatch.setattr(hid_op.subprocess, 'run', lambda argv, **kw: SimpleNamespace(returncode=32, stderr='busy\n'))
    hid_op.eject_drive('/media/dp')
    assert 'eject failed (32): busy' in caplog.text
