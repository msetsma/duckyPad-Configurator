"""Characterize the stdlib call sequences the GUI runs.

Startup (``startup_checks.load_stdlib``): ensure_dpds_stdlib, fetch_update,
get_latest_stdlib_lines. The "Update StdLib" button (duckypad_config.py:1191-1193):
fetch_update(force_fetch=True), then get_latest_stdlib_lines.
"""

from pathlib import Path

import pytest

from dpconfig.adapters import ds_stdlib
from services.fakes import FakeRequestsResponse, Recorder


NOW = 1_800_000_000
HOUR = 3600
R = ds_stdlib.stdlib_fetch_result
REMOTE_LINES = ['FUN REMOTE()', '    RETURN 7', 'END_FUN']


def _setup(monkeypatch: pytest.MonkeyPatch, now: int, text: str) -> Recorder:
    fake = Recorder(result=FakeRequestsResponse(text=text))
    monkeypatch.setattr(ds_stdlib.time, 'time', lambda: now)
    monkeypatch.setattr(ds_stdlib.requests, 'get', fake)
    return fake


def _startup(lib_dir: Path) -> tuple[int, list[str]]:
    ds_stdlib.ensure_dpds_stdlib(str(lib_dir))
    result = ds_stdlib.fetch_update(str(lib_dir))
    return result, ds_stdlib.get_latest_stdlib_lines(str(lib_dir))


def test_first_startup_downloads(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _setup(monkeypatch, NOW, '\n'.join(REMOTE_LINES))
    lib_dir = tmp_path / 'dpds_libs'
    result, lines = _startup(lib_dir)
    assert result == R.SUCCESS  # B111: the embedded copy does not count as a download
    assert len(fake.calls) == 1
    assert lines == REMOTE_LINES
    assert sorted(p.name for p in lib_dir.iterdir()) == [f'dpds_stdlib_{NOW}.txt']


def test_first_startup_offline_uses_the_embedded_stdlib_and_tries_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    offline = Recorder(error=ds_stdlib.requests.exceptions.ConnectionError('x'))
    monkeypatch.setattr(ds_stdlib.requests, 'get', offline)
    for _ in range(2):
        assert _startup(tmp_path) == (R.NETWORK_ERROR, ds_stdlib.default_stdlib_code.splitlines())
    assert len(offline.calls) == 2


def test_startup_after_interval_downloads_and_loads(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / f'dpds_stdlib_{NOW - 12 * HOUR}.txt').write_bytes(b'OLD\n')
    fake = _setup(monkeypatch, NOW, '\n'.join(REMOTE_LINES) + '\n')
    result, lines = _startup(tmp_path)
    assert result == R.SUCCESS
    assert len(fake.calls) == 1
    assert lines == REMOTE_LINES
    assert sorted(p.name for p in tmp_path.iterdir()) == [f'dpds_stdlib_{NOW}.txt']


def test_startup_offline_keeps_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / f'dpds_stdlib_{NOW - 20 * HOUR}.txt').write_bytes(b'CACHED\n')
    monkeypatch.setattr(ds_stdlib.time, 'time', lambda: NOW)
    monkeypatch.setattr(ds_stdlib.requests, 'get', Recorder(error=ds_stdlib.requests.exceptions.ConnectionError('x')))
    assert _startup(tmp_path) == (R.NETWORK_ERROR, ['CACHED'])


def test_update_button_replaces_fresh_default(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _setup(monkeypatch, NOW, '\n'.join(REMOTE_LINES))
    ds_stdlib.ensure_dpds_stdlib(str(tmp_path))
    assert ds_stdlib.fetch_update(str(tmp_path), force_fetch=True) == R.SUCCESS
    assert ds_stdlib.get_latest_stdlib_lines(str(tmp_path)) == REMOTE_LINES
    assert sorted(p.name for p in tmp_path.iterdir()) == [f'dpds_stdlib_{NOW}.txt']
    assert len(fake.calls) == 1


def test_zero_or_negative_stamp_counts_as_no_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _setup(monkeypatch, NOW, 'X')
    (tmp_path / 'dpds_stdlib_0.txt').write_bytes(b'a')
    (tmp_path / 'dpds_stdlib_-9.txt').write_bytes(b'b')
    assert ds_stdlib.fetch_update(str(tmp_path)) == R.SUCCESS
    assert len(fake.calls) == 1
    assert sorted(p.name for p in tmp_path.iterdir()) == [f'dpds_stdlib_{NOW}.txt']


def test_crlf_download_round_trip_is_platform_independent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _setup(monkeypatch, NOW, 'A\r\nB\r\n')
    assert ds_stdlib.fetch_update(str(tmp_path), force_fetch=True) == R.SUCCESS
    on_disk = (tmp_path / f'dpds_stdlib_{NOW}.txt').read_bytes()
    lines = ds_stdlib.get_latest_stdlib_lines(str(tmp_path))
    assert (on_disk, lines) == (b'A\r\nB\r\n', ['A', 'B'])
