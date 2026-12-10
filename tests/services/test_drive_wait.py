"""The wait for the Pro's USB drive (step 7.8; ``drive_wait`` since step 8.4).

It runs over a fake clock, drive lookup, status line, pump and sleep, without Tk.
"""

from collections.abc import Callable
from dataclasses import dataclass, field, replace

import pytest

from dpconfig.service_layer.drive_wait import MSC_POLL_S, MscWait, msc_disk_label, msc_drive_path


@dataclass(frozen=True)
class FakeMsc:
    """A drive that shows up at a given clock reading, and a log of every outside call in order."""

    appears_at: float | None
    already_mounted: bool = False
    now: list[float] = field(default_factory=lambda: [100.0])
    calls: list[tuple[object, ...]] = field(default_factory=list)

    def clock(self) -> float:
        return self.now[0]

    def get_drive(self, label: str) -> str | None:
        self.calls.append(('get_drive', label))
        if self.already_mounted or (self.appears_at is not None and self.now[0] >= self.appears_at):
            return 'E:\\'
        return None

    def sw_reset(self, info: object, **kwargs: object) -> None:
        self.calls.append(('sw_reset', kwargs))

    def status(self, text: str) -> None:
        self.calls.append(('status', text))

    def pump(self) -> None:
        self.calls.append(('pump',))

    def sleep(self, seconds: float) -> None:
        self.calls.append(('sleep', seconds))
        self.now[0] += seconds

    def wait(self, timeout_s: float = 2, mountpoint: str | None = None) -> MscWait:
        return MscWait(
            mountpoint=mountpoint,
            timeout_s=timeout_s,
            get_drive=self.get_drive,
            sw_reset=self.sw_reset,
            status=self.status,
            pump=self.pump,
            sleep=self.sleep,
            clock=self.clock,
        )


INFO = {'hid_msg': [0, 0, 0, 0, 0, 0, 24, 0, 0, 0xAB, 0x0C, 0, 0, 0, 0, 0]}
LABEL = 'DP24_AB0C'


def test_disk_label_from_the_device_or_the_mount_point() -> None:
    assert msc_disk_label(INFO, None) == LABEL
    assert msc_disk_label(INFO, '') == LABEL
    assert msc_disk_label(INFO, 'MYPAD') == 'MYPAD'


def test_already_mounted_drive_needs_no_reboot(capsys: pytest.CaptureFixture[str]) -> None:
    fake = FakeMsc(appears_at=None, already_mounted=True)
    assert msc_drive_path(INFO, fake.wait()) == 'E:\\'
    assert fake.calls == [('get_drive', LABEL)]
    assert capsys.readouterr().out == f'disk label should be {LABEL}\n'


def test_reboots_then_polls_until_the_drive_appears() -> None:
    fake = FakeMsc(appears_at=101.0)
    assert msc_drive_path(INFO, fake.wait(timeout_s=2)) == 'E:\\'
    waiting = [('status', 'duckyPad detected! Waiting for storage... 2'), ('pump',), ('sleep', MSC_POLL_S)]
    assert fake.calls == [
        ('get_drive', LABEL),
        ('sw_reset', {'reboot_into_usb_msc_mode': 1}),
        ('get_drive', LABEL),
        *waiting,
        ('get_drive', LABEL),
        ('status', 'duckyPad detected! Waiting for storage... 1'),
        ('pump',),
        ('sleep', MSC_POLL_S),
        ('get_drive', LABEL),
        ('status', ''),
    ]


def test_gives_up_after_the_timeout_and_clears_the_status() -> None:
    fake = FakeMsc(appears_at=None)
    assert msc_drive_path(INFO, fake.wait(timeout_s=1, mountpoint='MYPAD')) is None
    statuses = [call[1] for call in fake.calls if call[0] == 'status']
    assert statuses == [
        'duckyPad detected! Waiting for storage... 1',
        'duckyPad detected! Waiting for storage... 0',
        'duckyPad detected! Waiting for storage... 0',
        '',
    ]
    assert fake.calls[0] == ('get_drive', 'MYPAD')
    assert sum(1 for call in fake.calls if call[0] == 'get_drive') == 5


@dataclass(frozen=True)
class SlowLookupMsc(FakeMsc):
    """Each lookup takes 10 s, as one did on Windows while the drive mounted (B184), and logs the clock at each status line."""

    status_at: list[tuple[str, float]] = field(default_factory=list)

    def get_drive(self, label: str) -> str | None:
        found = super().get_drive(label)
        self.now[0] += 10
        return found

    def status(self, text: str) -> None:
        super().status(text)
        self.status_at.append((text, self.now[0]))


LOOKUP_S = 10
# The first lookup and the reboot come before the wait starts its clock.
WAIT_START = 100.0 + LOOKUP_S


def test_slow_lookups_end_the_wait_two_lookups_and_a_poll_past_the_timeout_at_most() -> None:
    """A lookup cannot be stopped: one may run over the timeout, and the last one starts after it."""
    fake = SlowLookupMsc(appears_at=None)
    assert msc_drive_path(INFO, fake.wait(timeout_s=10.5)) is None
    assert fake.now[0] - WAIT_START <= 10.5 + 2 * LOOKUP_S + MSC_POLL_S


def test_the_count_follows_the_elapsed_time() -> None:
    """B184: each count is the time left when it is written, not when the lookup before it started, and never below 0."""
    fake = SlowLookupMsc(appears_at=None)
    msc_drive_path(INFO, fake.wait(timeout_s=25))
    counts = [(text, at) for text, at in fake.status_at if text]
    assert counts
    for text, at in counts:
        assert text == f'duckyPad detected! Waiting for storage... {max(0, int(25 - (at - WAIT_START)))}'


def test_time_lost_inside_a_lookup_gets_one_more_lookup() -> None:
    """Step 8.4: the clock can pass the timeout inside a lookup (the Tk pump, a slow mount) while the drive shows up."""
    assert msc_drive_path(INFO, SlowLookupMsc(appears_at=115.0).wait(timeout_s=2)) == 'E:\\'


@dataclass(frozen=True)
class TickingLookupMsc(SlowLookupMsc):
    """Each lookup takes 10 s in 1 s steps and calls the wait's tick after each, as the worker's pump does."""

    def get_drive(self, label: str) -> str | None:
        return FakeMsc.get_drive(self, label)

    def run_lookup(self, lookup: Callable[[], str | None], tick: Callable[[], object]) -> str | None:
        self.calls.append(('run_lookup',))
        found = lookup()
        for _ in range(LOOKUP_S):
            self.now[0] += 1
            tick()
        return found

    def wait(self, timeout_s: float = 2, mountpoint: str | None = None) -> MscWait:
        return replace(super().wait(timeout_s, mountpoint), run_lookup=self.run_lookup)


def test_the_count_moves_while_a_lookup_runs() -> None:
    """B184: the tick writes the count during a lookup, each time it changed, as the time left then, never below 0."""
    fake = TickingLookupMsc(appears_at=None)
    assert msc_drive_path(INFO, fake.wait(timeout_s=12)) is None
    counts = [(text, at) for text, at in fake.status_at if text]
    for text, at in counts:
        assert text == f'duckyPad detected! Waiting for storage... {max(0, int(12 - (at - WAIT_START)))}'
    shown = [int(text.rsplit(' ', 1)[1]) for text, _at in counts]
    assert shown == sorted(shown, reverse=True)
    # Ten during the first lookup, then the loop's line, then the next lookup's from 0.5 s later on.
    assert sorted(set(shown), reverse=True) == [11, 10, 9, 8, 7, 6, 5, 4, 3, 2, 0]
    assert fake.status_at[-1][0] == ''


def test_the_tick_pumps_and_writes_nothing_while_the_count_holds() -> None:
    """A tick within the same second only pumps; the lookup before the reboot gets the plain pump."""
    fake = FakeMsc(appears_at=None)
    ticks: list[Callable[[], object]] = []

    def run_lookup(lookup: Callable[[], str | None], tick: Callable[[], object]) -> str | None:
        ticks.append(tick)
        found = 'E:\\' if len(ticks) > 1 else lookup()
        tick()
        return found

    assert msc_drive_path(INFO, replace(fake.wait(timeout_s=5), run_lookup=run_lookup)) == 'E:\\'
    assert ticks[0] == fake.pump
    assert fake.calls == [
        ('get_drive', LABEL),
        ('pump',),
        ('sw_reset', {'reboot_into_usb_msc_mode': 1}),
        ('pump',),
        ('status', ''),
    ]
