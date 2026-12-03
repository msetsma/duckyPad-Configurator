"""Step L1b: ``app_bootstrap.configure_process`` sets ``SSL_CERT_FILE``, which importing ``shared`` used to do."""

import os

import certifi
import pytest

from dpconfig.entrypoints.common.app_bootstrap import configure_process


def test_configure_process_points_ssl_at_certifi_and_prints_nothing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Frozen builds without system CAs verify HTTPS with certifi's bundle."""
    # delenv(raising=False) on an absent name records no undo, so setenv first.
    monkeypatch.setenv('SSL_CERT_FILE', 'sentinel')
    monkeypatch.delenv('SSL_CERT_FILE')
    configure_process()
    assert os.environ['SSL_CERT_FILE'] == certifi.where()
    assert capsys.readouterr().out == ''
