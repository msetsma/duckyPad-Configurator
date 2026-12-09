"""F17 ``flash`` from the command line: the options and the exit codes, over the record fakes."""

from pathlib import Path

import pytest

from cli.firmware_files import pro_image, pro_name
from cli.flash_fakes import FakeFlashPad
from cli.push_fakes import FakePad
from dpconfig.entrypoints.cli import __main__ as cli


def _run(argv: list[str], pad: FakeFlashPad) -> int:
    return cli.run(argv, FakePad(tmp_path=pad.tmp_path, card=pad.card).adapters(), pad.adapters())


def test_flash_latest_exits_done_after_the_new_version_answers(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path)
    assert _run(['flash', '--latest'], pad) == cli.EXIT_DONE
    assert pad.card_tree()


def test_a_dry_run_exits_done_and_writes_nothing(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path)
    assert _run(['flash', '--latest', '--dry-run', '--model', 'pro', '--serial', 'AB12'], pad) == cli.EXIT_DONE
    assert pad.writes() == []


def test_a_local_file_needs_yes(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path)
    data = pro_image()
    path = pad.local_file(pro_name('3.3.6', data), data)
    assert _run(['flash', '--file', path], pad) == cli.EXIT_STOPPED
    assert _run(['flash', '--file', path, '--yes'], pad) == cli.EXIT_DONE


def test_a_check_that_refuses_exits_bad_request(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path, scan_result=[])
    assert _run(['flash', '--latest'], pad) == cli.EXIT_BAD_REQUEST


@pytest.mark.parametrize(
    'argv', [['flash'], ['flash', '--latest', '--file', 'x'], ['flash', '--latest', '--model', '2021']]
)
def test_a_bad_command_line_exits_2(tmp_path: Path, argv: list[str]) -> None:
    pad = FakeFlashPad(tmp_path)
    with pytest.raises(SystemExit) as stop:
        _run(argv, pad)
    assert stop.value.code == cli.EXIT_BAD_REQUEST
    assert pad.calls == []


def test_flash_without_adapters_exits_bad_request(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path)
    assert cli.run(['flash', '--latest'], FakePad(tmp_path=tmp_path, card=pad.card).adapters()) == cli.EXIT_BAD_REQUEST


def test_log_lines_name_the_command_that_runs() -> None:
    assert cli.operation_of(['flash', '--latest']) == 'flash'
    assert cli.operation_of(['push', 'folder']) == 'push'
    assert cli.operation_of(['--help']) is None
    assert cli.operation_of([]) is None
