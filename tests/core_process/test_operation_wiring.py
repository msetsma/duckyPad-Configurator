"""The core's operation settings and wiring that need no scenario: backup count messages, idle calls, real adapters."""

import threading
from collections.abc import Callable
from functools import partial

import pytest

from core_process.core_support import TIMEOUT_S, Peer
from dpconfig.adapters import backup_retention, hid_op
from dpconfig.entrypoints.common import device_wiring
from dpconfig.entrypoints.core_process.operations import Adapters
from dpconfig.service_layer.app_config import DEFAULT_BACKUP_KEEP, AppConfig


@pytest.mark.parametrize('keep', [0, -1, True, '5', 2.0])
def test_a_kept_backup_count_below_one_or_not_a_whole_number_is_a_bad_message(
    keep: object, make_peer: Callable[..., Peer]
) -> None:
    """The protocol takes a whole number of at least 1, as ``app_config.parse_backup_keep`` does; the setting stays."""
    peer = make_peer()
    peer.hello()
    peer.send({'type': 'cmd', 'id': 1, 'command': {'name': 'set_backup_keep', 'keep': keep}})
    reply = peer.recv_until_reply(1)[-1]
    assert reply['error']['code'] == 'bad_message'
    assert peer.core.view.settings.backup_keep == DEFAULT_BACKUP_KEEP


def test_a_finished_background_call_is_applied_on_the_flow_thread_while_idle(make_peer: Callable[..., Peer]) -> None:
    """No command needed, and never on the thread that reads stdin."""
    peer = make_peer()
    peer.hello()
    threads: list[str] = []
    done = threading.Event()

    def apply(_result: object) -> None:
        threads.append(threading.current_thread().name)
        done.set()

    peer.core.app.background.start('test-call', lambda: None, apply)
    assert done.wait(TIMEOUT_S)
    assert threads == ['core-flow']


def test_the_real_adapters_build_save_deps_through_device_wiring() -> None:
    """``Adapters.real`` builds Save's deps with ``device_wiring.save_deps``: the F13 profile switch included."""
    ui = device_wiring.SaveUi(msc_drive=lambda info: None, progress=lambda text: None)
    deps = Adapters.real(AppConfig.from_env({})).save_deps(ui, 7)
    assert deps.show_profile is hid_op.show_profile
    assert isinstance(deps.prune_backups, partial)
    assert (deps.prune_backups.func, deps.prune_backups.keywords) == (backup_retention.prune_backups, {'keep': 7})
    assert (deps.msc_drive, deps.progress) == (ui.msc_drive, ui.progress)
