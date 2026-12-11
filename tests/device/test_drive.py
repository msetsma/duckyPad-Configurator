"""hid_op drive lookup (psutil + win32api, mocked) and eject command per OS."""

import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import BinaryIO

import pytest

from dpconfig.adapters import hid_op, posix_volume, win_volume
from dpconfig.domain.domain_errors import DeviceError, EjectTimeoutError, EjectUnconfirmedError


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
    assert hid_op.get_duckypad_drive('  DP24_1A2B ') == 'E:\\'
    assert win32.queried == ['D:\\', 'E:\\']


class VolumeError(Exception):
    """Stands for ``pywintypes.error``, which is no ``OSError``."""


def test_windows_skips_a_drive_that_goes_away_or_is_not_ready(
    parts: Callable[[list[Part]], None], monkeypatch: pytest.MonkeyPatch, platform: Callable[[str], None]
) -> None:
    """B170: it ended Connect without a dialog; the wait for the duckyPad's drive now goes on."""

    def volume_information(path: str) -> tuple[str]:
        if path == 'D:\\':
            raise VolumeError(21, 'GetVolumeInformation', 'The device is not ready.')
        return (LABELS[path],)

    module = SimpleNamespace(GetVolumeInformation=volume_information, error=VolumeError)
    monkeypatch.setattr(hid_op, 'win32api', module, raising=False)
    parts(WIN_PARTS)
    platform('win32')
    assert hid_op.get_duckypad_drive('DP24_1A2B') == 'E:\\'
    assert hid_op.get_duckypad_drive('USB STICK') is None


def test_windows_single_removable_fat_drive(
    parts: Callable[[list[Part]], None], win32: FakeWin32Api, platform: Callable[[str], None]
) -> None:
    parts([WIN_PARTS[0], WIN_PARTS[2]])
    platform('win32')
    assert hid_op.get_duckypad_drive('DP24_1A2B') == 'E:\\'
    assert win32.queried == ['E:\\']


def test_windows_lookup_lists_the_removable_drives_on_the_console(
    parts: Callable[[list[Part]], None],
    win32: FakeWin32Api,
    platform: Callable[[str], None],
    capsys: pytest.CaptureFixture[str],
) -> None:
    parts([WIN_PARTS[0], WIN_PARTS[2]])
    platform('win32')
    hid_op.get_duckypad_drive('DP24_1A2B')
    assert win32.queried == ['E:\\']
    assert capsys.readouterr().out == f'removable drives: {WIN_PARTS[2]}\n'


def test_win32api_is_imported_only_on_windows() -> None:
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
    assert hid_op.get_duckypad_drive('/') == '/'


@pytest.mark.parametrize('name', ['darwin', 'linux'])
def test_b190_posix_matches_the_whole_mount_name_not_a_part_of_the_path(
    parts: Callable[[list[Part]], None], platform: Callable[[str], None], name: str
) -> None:
    """B190 (fixed): a mount listed first whose path only contains the label is not the Pro's drive."""
    parts(
        [
            Part('/dev/sdb1', '/mnt/DP24_1A2B_old', 'vfat', 'rw'),
            Part('/dev/sdc1', '/mnt/DP24_1A2B/stick', 'vfat', 'rw'),
            Part('/dev/sdd1', '/media/me/DP24_1A2B', 'vfat', 'rw'),
        ]
    )
    platform(name)
    assert hid_op.get_duckypad_drive('DP24_1A2B') == '/media/me/DP24_1A2B'
    assert hid_op.get_duckypad_drive('/MEDIA/me/DP24_1A2B') == '/media/me/DP24_1A2B'
    assert hid_op.get_duckypad_drive('/media/me') is None
    parts([Part('/dev/sdb1', '/mnt/DP24_1A2B_old', 'vfat', 'rw')])
    assert hid_op.get_duckypad_drive('DP24_1A2B') is None


@pytest.mark.parametrize('name', ['darwin', 'linux'])
@pytest.mark.parametrize('value', ['/media/me/DP24_1A2B/', '/media/me//DP24_1A2B', ' /MEDIA/me/DP24_1A2B/ '])
def test_b196_a_mount_point_value_matches_as_a_path_not_as_text(
    parts: Callable[[list[Part]], None], platform: Callable[[str], None], name: str, value: str
) -> None:
    """B196 (fixed): a ``DUCKYPAD_MS_MOUNTPOINT`` path with a trailing or doubled ``/`` found no drive."""
    parts(
        [Part('/dev/sdb1', '/mnt/DP24_1A2B_old', 'vfat', 'rw'), Part('/dev/sdd1', '/media/me/DP24_1A2B', 'vfat', 'rw')]
    )
    platform(name)
    assert hid_op.get_duckypad_drive(value) == '/media/me/DP24_1A2B'
    assert hid_op.get_duckypad_drive('/media/me/') is None
    assert hid_op.get_duckypad_drive('/media/me/DP24_1A2B_/') is None


@pytest.mark.parametrize('name', ['darwin', 'linux'])
@pytest.mark.parametrize('value', ['//media/me/DP24_1A2B', ' //MEDIA//me/DP24_1A2B/ '])
def test_b207_a_mount_point_value_that_starts_with_a_doubled_slash_finds_the_drive(
    parts: Callable[[list[Part]], None], platform: Callable[[str], None], name: str, value: str
) -> None:
    """A leading ``//`` stays in a ``PurePosixPath`` (POSIX keeps it), so the value matched no mount point."""
    parts(
        [Part('/dev/sdb1', '/mnt/DP24_1A2B_old', 'vfat', 'rw'), Part('/dev/sdd1', '/media/me/DP24_1A2B', 'vfat', 'rw')]
    )
    platform(name)
    assert hid_op.get_duckypad_drive(value) == '/media/me/DP24_1A2B'
    assert hid_op.get_duckypad_drive('//media/me') is None
    assert hid_op.get_duckypad_drive('//mnt/DP24_1A2B') is None


@pytest.mark.parametrize('name', ['win32', 'darwin', 'linux'])
def test_b190_a_blank_label_names_no_drive(
    parts: Callable[[list[Part]], None], win32: FakeWin32Api, platform: Callable[[str], None], name: str
) -> None:
    """A blank ``DUCKYPAD_MS_MOUNTPOINT`` used to match the first drive; it now matches none."""
    parts([*WIN_PARTS, *POSIX_PARTS])
    platform(name)
    assert hid_op.get_duckypad_drive('  ') is None
    assert win32.queried == []


@pytest.mark.parametrize('mount', ['/Volumes/DP24_1A2B 1', '/media/me/DP24_1A2B2'])
def test_b190_posix_finds_a_second_mount_of_the_name_by_its_number(
    parts: Callable[[list[Part]], None], platform: Callable[[str], None], mount: str
) -> None:
    """macOS adds `` 1`` and Linux ``1`` to a mount name already in use; the drive with the exact name comes first."""
    platform('darwin')
    parts([Part('/dev/sdb1', mount, 'vfat', 'rw')])
    assert hid_op.get_duckypad_drive('DP24_1A2B') == mount
    parts([Part('/dev/sdb1', mount, 'vfat', 'rw'), Part('/dev/sdc1', '/Volumes/DP24_1A2B', 'vfat', 'rw')])
    assert hid_op.get_duckypad_drive('DP24_1A2B') == '/Volumes/DP24_1A2B'


def test_b190_windows_matches_the_whole_label(
    parts: Callable[[list[Part]], None], monkeypatch: pytest.MonkeyPatch, platform: Callable[[str], None]
) -> None:
    """B190 (fixed): a removable FAT drive listed first whose label only contains the Pro's label is not the Pro."""
    labels = {'D:\\': 'DP24_1A2BX', 'E:\\': 'dp24_1a2b'}
    module = SimpleNamespace(GetVolumeInformation=lambda path: (labels[path],))
    monkeypatch.setattr(hid_op, 'win32api', module, raising=False)
    parts(WIN_PARTS)
    platform('win32')
    assert hid_op.get_duckypad_drive('DP24_1A2B') == 'E:\\'


def test_unknown_platform_has_no_drive(parts: Callable[[list[Part]], None], platform: Callable[[str], None]) -> None:
    parts(POSIX_PARTS)
    platform('freebsd13')
    assert hid_op.get_duckypad_drive('DP24_1A2B') is None


REAL_FLUSH = posix_volume.flush
SYSTEMS = [('darwin', 'macOS'), ('linux', 'Linux')]
FLUSHED = ('flush', '/Volumes/DP24 1A2B', 30)


@pytest.fixture
def shell(monkeypatch: pytest.MonkeyPatch) -> list[object]:
    """Record each eject command (argv list, never a shell string) and each sleep."""
    calls: list[object] = []

    def popen(argv: list[str], *, stdout: int, stderr: object) -> SimpleNamespace:
        assert stdout == subprocess.DEVNULL
        assert stderr is not None
        calls.append(argv)
        return SimpleNamespace(wait=lambda timeout_s: 0)

    monkeypatch.setattr(hid_op.subprocess, 'Popen', popen)
    monkeypatch.setattr(hid_op.shutil, 'which', lambda name: f'/usr/bin/{name}')
    monkeypatch.setattr(hid_op.time, 'sleep', lambda s: calls.append(f'sleep {s}'))
    monkeypatch.setattr(
        hid_op.posix_volume, 'flush', lambda root, timeout_s: calls.append(('flush', root, timeout_s)) or True
    )
    return calls


@pytest.mark.parametrize(
    ('name', 'expected'),
    [
        # B19; B174: the flush comes first
        ('darwin', [FLUSHED, ['/usr/bin/diskutil', 'unmountDisk', 'force', '/Volumes/DP24 1A2B']]),
        ('linux', [FLUSHED, ['/usr/bin/umount', '-l', '/Volumes/DP24 1A2B']]),
        ('freebsd13', ['sleep 1']),
    ],
)
def test_eject_command(shell: list[object], platform: Callable[[str], None], name: str, expected: list[object]) -> None:
    platform(name)
    assert hid_op.eject_drive('/Volumes/DP24 1A2B') is None
    assert shell == expected


def test_windows_eject_flushes_and_dismounts_then_waits(
    shell: list[object], platform: Callable[[str], None], monkeypatch: pytest.MonkeyPatch
) -> None:
    """B76: the Win32 eject, with the 30 s limit; the old 1 s wait stays before the reboot."""
    platform('win32')
    monkeypatch.setattr(hid_op.win_volume, 'eject', lambda root, timeout_s: shell.append(('eject', root, timeout_s)))
    hid_op.eject_drive('E:\\')
    assert shell == [('eject', 'E:\\', 30), 'sleep 1']


@pytest.mark.parametrize(
    'failure', [TimeoutError('did not end within 30 seconds'), win_volume.VolumeError(1117, 'FlushFileBuffers: I/O')]
)
def test_windows_eject_failure_raises_before_the_reboot(
    shell: list[object], platform: Callable[[str], None], monkeypatch: pytest.MonkeyPatch, failure: Exception
) -> None:
    def eject(root: str, timeout_s: float) -> None:
        raise failure

    platform('win32')
    monkeypatch.setattr(hid_op.win_volume, 'eject', eject)
    with pytest.raises(EjectTimeoutError) as caught:
        hid_op.eject_drive('E:\\')
    assert type(caught.value) is EjectUnconfirmedError
    assert str(failure) in str(caught.value)
    assert 'E:\\' in str(caught.value)
    assert shell == []


def test_eject_keeps_shell_metacharacters_in_the_path(shell: list[object], platform: Callable[[str], None]) -> None:
    # B19
    platform('linux')
    hid_op.eject_drive('/media/x; touch pwned')
    assert shell[1:] == [['/usr/bin/umount', '-l', '/media/x; touch pwned']]


def _eject_runs(monkeypatch: pytest.MonkeyPatch, code: str, *, is_flushed: bool = True) -> None:
    """``eject_drive`` runs Python ``code`` as the unmount command's real process, after a fake flush."""
    monkeypatch.setattr(hid_op.posix_volume, 'flush', lambda _root, _timeout_s: is_flushed)
    monkeypatch.setattr(hid_op, '_eject_argv', lambda _command, path: [sys.executable, '-c', code, path])


FAILS = "import sys; print('out'); print('busy', file=sys.stderr); sys.exit(32)"


@pytest.mark.parametrize('name', ['darwin', 'linux'])
def test_a_failed_unmount_of_a_flushed_drive_is_logged(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, platform: Callable[[str], None], name: str
) -> None:
    """B174: a normal Linux user may often not unmount the drive, and the files are on the card."""
    _eject_runs(monkeypatch, FAILS)
    platform(name)
    hid_op.eject_drive('/media/dp')
    assert caplog.messages[-1] == 'eject failed (32): busy'


@pytest.mark.parametrize(('name', 'system'), SYSTEMS)
def test_b174_neither_a_flush_nor_an_unmount_raises(
    monkeypatch: pytest.MonkeyPatch, platform: Callable[[str], None], name: str, system: str
) -> None:
    _eject_runs(monkeypatch, FAILS, is_flushed=False)
    platform(name)
    with pytest.raises(EjectUnconfirmedError) as caught:
        hid_op.eject_drive('/media/dp')
    text = str(caught.value)
    assert text.startswith(
        f'Your profiles were copied, but {system} could not confirm that they are all on the SD card:'
    )
    assert '/media/dp\neject failed (32): busy\n' in text
    assert 'press Save again' in text


@pytest.mark.parametrize(
    ('name', 'command'), [('darwin', ['/usr/bin/diskutil', 'unmountDisk', 'force']), ('linux', ['/usr/bin/umount'])]
)
def test_b174_without_a_flush_a_real_unmount_is_enough(
    shell: list[object], monkeypatch: pytest.MonkeyPatch, platform: Callable[[str], None], name: str, command: list[str]
) -> None:
    """Not ``umount -l``: it succeeds before the writes are on the card when another program uses the drive."""
    monkeypatch.setattr(hid_op.posix_volume, 'flush', lambda _root, _timeout_s: False)
    platform(name)
    hid_op.eject_drive('/media/dp')
    assert shell == [[*command, '/media/dp']]


@pytest.mark.parametrize('failure', [OSError(5, 'I/O error'), TimeoutError('not within 30 seconds')])
def test_b174_a_failed_flush_raises_and_leaves_the_drive_mounted(
    shell: list[object], monkeypatch: pytest.MonkeyPatch, platform: Callable[[str], None], failure: OSError
) -> None:
    """An unmount after it could succeed and hide the error: both kernels ignore write errors there."""

    def flush(root: str, timeout_s: float) -> bool:
        raise failure

    monkeypatch.setattr(hid_op.posix_volume, 'flush', flush)
    for name, system in SYSTEMS:
        platform(name)
        with pytest.raises(EjectUnconfirmedError) as caught:
            hid_op.eject_drive('/media/dp')
        assert f'but {system} could not' in str(caught.value)
        assert str(failure) in str(caught.value)
    assert shell == []


@pytest.mark.parametrize('name', ['darwin', 'linux'])
def test_b174_a_gone_drive_is_not_confirmed(
    shell: list[object], monkeypatch: pytest.MonkeyPatch, platform: Callable[[str], None], tmp_path: Path, name: str
) -> None:
    """The real flush, on a path that is gone: pulled out or ejected, nothing proves that the files are on the card."""
    monkeypatch.setattr(hid_op.posix_volume, 'flush', REAL_FLUSH)
    platform(name)
    with pytest.raises(EjectUnconfirmedError):
        hid_op.eject_drive(str(tmp_path / 'gone'))
    assert shell == []


@pytest.mark.parametrize('name', ['darwin', 'linux'])
def test_b174_a_missing_tool_needs_a_flush(
    shell: list[object], monkeypatch: pytest.MonkeyPatch, platform: Callable[[str], None], name: str
) -> None:
    platform(name)
    monkeypatch.setattr(hid_op.shutil, 'which', lambda _name: None)
    hid_op.eject_drive('/media/dp')
    assert shell == [('flush', '/media/dp', 30)]
    monkeypatch.setattr(hid_op.posix_volume, 'flush', lambda _root, _timeout_s: False)
    with pytest.raises(EjectUnconfirmedError, match='not found'):
        hid_op.eject_drive('/media/dp')


def test_the_windows_warning_text_is_unchanged(
    shell: list[object], platform: Callable[[str], None], monkeypatch: pytest.MonkeyPatch
) -> None:
    def eject(root: str, timeout_s: float) -> None:
        raise TimeoutError('slow')

    platform('win32')
    monkeypatch.setattr(hid_op.win_volume, 'eject', eject)
    with pytest.raises(EjectUnconfirmedError) as caught:
        hid_op.eject_drive('E:\\')
    assert str(caught.value) == (
        'Your profiles were copied, but Windows could not confirm that they are all on the SD card:\nE:\\\nslow\n\n'
        'Do not unplug the duckyPad, and do not press Save or Connect yet: it may still be writing. '
        'It was not restarted.\n\n'
        'Wait a few minutes. If the drive is still listed in your file manager, eject it there. '
        'Then unplug the duckyPad, plug it in again and press Save again: it writes what is missing. '
        'Your edits are still in this window.'
    )
    assert shell == []


WAIT_FOR_GO = """
import pathlib, sys, time
folder = pathlib.Path(sys.argv[1])
while not (folder / 'go').exists():
    time.sleep(0.01)
print('late', file=sys.stderr, flush=True)
(folder / 'ended').touch()
"""
END_WAIT_S = 20


@pytest.mark.parametrize('name', ['darwin', 'linux'])
@pytest.mark.parametrize(('is_flushed', 'error'), [(True, EjectTimeoutError), (False, EjectUnconfirmedError)])
def test_eject_timeout_raises_and_leaves_the_command_running(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    platform: Callable[[str], None],
    name: str,
    *,
    is_flushed: bool,
    error: type[EjectTimeoutError],
) -> None:
    """Step 8.4: killing the unmount could cut a flush short, and waiting for a stuck one would hang again."""
    started: list[subprocess.Popen[bytes]] = []
    real_popen = subprocess.Popen

    def popen(argv: list[str], *, stdout: int, stderr: BinaryIO) -> subprocess.Popen[bytes]:
        started.append(real_popen(argv, stdout=stdout, stderr=stderr))
        return started[-1]

    _eject_runs(monkeypatch, WAIT_FOR_GO, is_flushed=is_flushed)
    platform(name)
    monkeypatch.setattr(hid_op.subprocess, 'Popen', popen)
    monkeypatch.setattr(hid_op, 'EJECT_TIMEOUT_S', 0.2)
    try:
        with pytest.raises(EjectTimeoutError) as caught:
            hid_op.eject_drive(str(tmp_path))
        is_running = started[0].poll() is None
    finally:
        (tmp_path / 'go').touch()
        exit_codes = [process.wait(END_WAIT_S) for process in started]
    assert is_running
    assert exit_codes == [0]
    assert (tmp_path / 'ended').exists()
    assert type(caught.value) is error  # B174: only a flushed drive's edits count as saved
    assert str(tmp_path) in str(caught.value)
    assert '0.2 seconds' in str(caught.value)


def test_eject_limit_is_30_s_and_no_device_error() -> None:
    """Save's ``DeviceError`` branch says "Save failed"; after an eject timeout the files are copied."""
    assert hid_op.EJECT_TIMEOUT_S == 30
    assert not issubclass(EjectTimeoutError, DeviceError)
