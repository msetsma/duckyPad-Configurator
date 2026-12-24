"""F13 ``push`` from the command line: exit codes, and a push to a local folder with the app's own file adapters.

The local-folder test keeps the app's loader, backup and file copy, and replaces every
device call with one that fails, so it can never reach a plugged-in duckyPad.
"""

import os
import shutil
import socket
import urllib.request
from dataclasses import replace
from pathlib import Path

import pytest
from profile_support import TREES

from cli.push_fakes import FakeLock, FakePad
from dpconfig.entrypoints.cli import __main__ as cli
from dpconfig.entrypoints.cli.push import PushAdapters
from dpconfig.entrypoints.common import device_wiring
from dpconfig.service_layer.app_config import AppConfig
from dpconfig.service_layer.ui_ports import ConnectDeps, SaveDeps


def _no_device(*args: object, **kwargs: object) -> None:
    raise AssertionError(f'a push to a folder reached the device layer: {args} {kwargs}')


def _folder_only_adapters(tmp_path: Path) -> PushAdapters:
    """The app's adapters, the device calls failing, the backups under ``tmp_path`` (one per test)."""
    real = PushAdapters.real(AppConfig.from_env(os.environ), lambda: FakeLock(held_elsewhere=False, calls=[]))

    def connect_deps(ui: device_wiring.ConnectUi) -> ConnectDeps:
        return replace(
            device_wiring.connect_deps(ui),
            scan=_no_device,
            sync_rtc=_no_device,
            dump_sd=_no_device,
            msc_drive=_no_device,
        )

    def save_deps(ui: device_wiring.SaveUi) -> SaveDeps:
        return replace(
            real.save_deps(ui),
            backup_path=str(tmp_path / 'backups'),
            eject=_no_device,
            sw_reset=_no_device,
            show_profile=_no_device,
            msc_drive=_no_device,
        )

    return replace(real, connect_deps=connect_deps, save_deps=save_deps, msc_wait=_no_device)


def test_push_to_a_folder_makes_it_equal_to_the_source(tmp_path: Path) -> None:
    source = shutil.copytree(TREES / 'pro_typical', tmp_path / 'source')
    target = shutil.copytree(TREES / 'pro_typical', tmp_path / 'target')
    (source / 'profile_Media' / 'key2.txt').write_text('STRING from push\n', encoding='utf-8')

    argv = ['push', str(source), '--to-folder', str(target), '--model', 'pro', '--profile', 'Media']
    assert cli.run(argv, _folder_only_adapters(tmp_path)) == cli.EXIT_DONE

    assert (target / 'profile_Media' / 'key2.txt').read_text(encoding='utf-8') == 'STRING from push\n'
    assert (target / 'profile_Media' / 'key2.dsb').is_file()


def test_push_to_a_folder_without_its_profile_list_completes_it(tmp_path: Path) -> None:
    """dpc-3tz: a stopped push leaves such a folder; the app refuses to open it, the next push finishes it."""
    source = shutil.copytree(TREES / 'pro_typical', tmp_path / 'source')
    target = shutil.copytree(TREES / 'pro_typical', tmp_path / 'target')
    (target / 'profile_info.txt').unlink()

    argv = ['push', str(source), '--to-folder', str(target), '--model', 'pro', '--yes']
    assert cli.run(argv, _folder_only_adapters(tmp_path)) == cli.EXIT_DONE

    assert (target / 'profile_info.txt').read_text() == (source / 'profile_info.txt').read_text()


def test_push_asks_no_save_preview() -> None:
    """F21: ``push`` wires no Save preview, so its Save asks what it asked before."""
    real = PushAdapters.real(AppConfig.from_env(os.environ), lambda: FakeLock(held_elsewhere=False, calls=[]))
    assert real.save_deps(device_wiring.SaveUi(msc_drive=_no_device, progress=_no_device)).preview is None


def test_push_to_a_folder_makes_no_network_call(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Offline push: the cached stdlib, no firmware check, no network call."""
    attempts: list[str] = []

    def no_network(*args: object, **kwargs: object) -> None:
        attempts.append(f'{args} {kwargs}')
        raise AssertionError(f'a push to a folder made a network call: {args} {kwargs}')

    monkeypatch.setattr(socket.socket, 'connect', no_network)
    monkeypatch.setattr(socket, 'create_connection', no_network)
    monkeypatch.setattr(urllib.request, 'urlopen', no_network)
    source = shutil.copytree(TREES / 'pro_typical', tmp_path / 'source')
    target = shutil.copytree(TREES / 'pro_typical', tmp_path / 'target')

    argv = ['push', str(source), '--to-folder', str(target), '--model', 'pro']
    assert cli.run(argv, _folder_only_adapters(tmp_path)) == cli.EXIT_DONE
    assert attempts == []


def test_a_refused_question_exits_1_and_names_it(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = shutil.copytree(TREES / 'pro_typical', tmp_path / 'source')
    target = shutil.copytree(TREES / 'pro_typical', tmp_path / 'target')
    shutil.rmtree(source / 'profile_Gaming')
    (source / 'profile_info.txt').write_text('1 Coding\n2 Media\n', encoding='utf-8')

    argv = ['push', str(source), '--to-folder', str(target), '--model', 'pro']
    assert cli.run(argv, _folder_only_adapters(tmp_path)) == cli.EXIT_STOPPED

    assert (target / 'profile_Gaming').is_dir()
    assert 'push stopped at: Delete profiles? (run again with --yes to accept)' in capsys.readouterr().out


def test_a_request_that_cannot_start_exits_2(tmp_path: Path) -> None:
    pad = FakePad(tmp_path=tmp_path, card=tmp_path / 'card')
    assert cli.run(['push', str(tmp_path / 'gone')], pad.adapters()) == cli.EXIT_BAD_REQUEST
    assert pad.calls == []


def test_a_bad_command_line_exits_2() -> None:
    with pytest.raises(SystemExit) as stop:
        cli.parse_request(['push', 'folder', '--model', 'pad'])
    assert stop.value.code == cli.EXIT_BAD_REQUEST


def test_folder_items_the_app_does_not_read_are_named_as_not_pushed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = shutil.copytree(TREES / 'pro_typical', tmp_path / 'source')
    target = shutil.copytree(TREES / 'pro_typical', tmp_path / 'target')
    (source / 'profile_Coding' / 'keyboard.txt').write_text('mine\n', encoding='utf-8')

    argv = ['push', str(source), '--to-folder', str(target), '--model', 'pro']
    assert cli.run(argv, _folder_only_adapters(tmp_path)) == cli.EXIT_DONE

    assert 'not pushed (not a file this app reads):' in capsys.readouterr().out
    assert not (target / 'profile_Coding' / 'keyboard.txt').exists()
