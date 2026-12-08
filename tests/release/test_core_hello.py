"""``tools/release/core_hello.py``: the smoke check the release workflow runs on each built core."""

import sys
from pathlib import Path

import pytest
from core_hello import HandshakeError, check, main
from src_paths import SRC


# The source core imports ``dpconfig`` from the folder of its entry file, so it needs no PYTHONPATH.
SOURCE_CORE = [sys.executable, str(SRC / 'duckypad_core.py')]


def test_the_source_core_passes() -> None:
    check(SOURCE_CORE, frozen=False)


def test_the_source_core_is_not_a_frozen_build() -> None:
    with pytest.raises(HandshakeError, match='not a frozen build'):
        check(SOURCE_CORE, frozen=True)


def test_a_core_that_writes_nothing_fails() -> None:
    with pytest.raises(HandshakeError, match='no accepted hello'):
        check([sys.executable, '-c', 'pass'], frozen=False)


def test_a_core_that_exits_with_an_error_fails() -> None:
    with pytest.raises(HandshakeError, match='exited with 3'):
        check([sys.executable, '-c', 'raise SystemExit(3)'], frozen=False)


def test_a_line_that_is_not_json_fails() -> None:
    with pytest.raises(HandshakeError, match='not JSON'):
        check([sys.executable, '-c', 'print("hello")'], frozen=False)


def test_main_reports_a_missing_core(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main([str(tmp_path / 'no_core')]) == 1
    assert 'core check failed' in capsys.readouterr().err


def test_main_reports_a_pass(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(SOURCE_CORE) == 0
    assert 'core check passed' in capsys.readouterr().out
