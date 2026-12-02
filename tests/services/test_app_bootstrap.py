"""Step L1b: ``app_bootstrap.configure_process`` does what importing ``shared`` used to do."""

import os

import certifi
import pytest

from app_bootstrap import DSVM_REMINDER, configure_process


def test_configure_process_points_ssl_at_certifi_and_prints_the_reminder(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Frozen builds without system CAs verify HTTPS with certifi's bundle; the NOTE line is printed once."""
    # setenv first so monkeypatch records the variable and teardown restores the
    # absent state; delenv(raising=False) on an absent name records no undo.
    monkeypatch.setenv('SSL_CERT_FILE', 'sentinel')
    monkeypatch.delenv('SSL_CERT_FILE')
    configure_process()
    assert os.environ['SSL_CERT_FILE'] == certifi.where()
    assert capsys.readouterr().out == DSVM_REMINDER + '\n'


def test_reminder_text_is_unchanged() -> None:
    assert DSVM_REMINDER == "NOTE TO MYSELF: Don't forget to include latest DSVM compiler! Copy and replace."
