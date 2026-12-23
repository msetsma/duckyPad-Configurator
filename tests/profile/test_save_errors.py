"""B152: what Save's error dialogs tell the user to do, and that Connect's own errors still say "press Connect"."""

import pytest

from dpconfig.adapters import hid_transport
from dpconfig.domain import domain_errors
from dpconfig.domain.domain_errors import DeviceError, DuckypadError
from dpconfig.service_layer.save_errors import CONNECT_STEPS, KEEP_EDITS_TEXT, save_failed_text


PLAIN = [
    domain_errors.DeviceTimeoutError('p', 'press Connect and try again'),
    domain_errors.DeviceBusyError('p'),
    domain_errors.FolderTakenError('p'),
    domain_errors.MirrorUpdateError('p, then press Save again.'),
    domain_errors.SyncDeleteError('p'),
    domain_errors.NameTakenError('p'),
    domain_errors.HidRequestError('p'),
    OSError('p'),
]
MAY_NEED_CONNECT = [
    domain_errors.DeviceReplyError('p'),
    domain_errors.DeviceUnreachableError('p'),
    domain_errors.NotConnectedError('p'),
    domain_errors.DeviceChangedError('p'),
]


@pytest.mark.parametrize('error', PLAIN, ids=lambda error: type(error).__name__)
def test_save_again_finishes_the_save(error: DuckypadError | OSError) -> None:
    text = save_failed_text(error)
    assert text.startswith('p')
    assert KEEP_EDITS_TEXT in text
    assert 'ress Save again' in text
    assert 'press Connect' not in text


@pytest.mark.parametrize('error', MAY_NEED_CONNECT, ids=lambda error: type(error).__name__)
def test_connect_is_named_only_after_the_steps_that_keep_the_edits(error: DeviceError) -> None:
    text = save_failed_text(error)
    assert KEEP_EDITS_TEXT in text
    assert text.endswith(CONNECT_STEPS)
    assert text.index('Export the profiles') < text.index('press Connect')


def test_errors_that_save_again_cannot_help() -> None:
    without = [type(e).__name__ for e in MAY_NEED_CONNECT if 'ress Save again' not in save_failed_text(e)]
    assert without == ['NotConnectedError', 'DeviceChangedError']


class _SilentHandle:
    def write(self, buff: object, /) -> int:
        del buff
        return hid_transport.FRAME_SIZE

    def read(self, max_length: int, timeout_ms: int = 0, /) -> list[int]:
        del max_length, timeout_ms
        return []


def test_timeout_says_press_connect_in_connect_and_press_save_in_save() -> None:
    with pytest.raises(DeviceError) as caught:
        hid_transport.exchange(_SilentHandle(), hid_transport.make_frame(0), 'reading device info')
    problem = 'duckyPad did not answer within 5 s while reading device info.'
    assert str(caught.value) == f'{problem}\n\nCheck the cable, then press Connect and try again.'
    assert save_failed_text(caught.value).startswith(
        f'{problem}\n\n{KEEP_EDITS_TEXT}\n\nCheck the cable, then press Save'
    )
