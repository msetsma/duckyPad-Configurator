"""Characterize ds_stdlib.fetch_update: 12 h interval, download, cleanup, errors."""

from pathlib import Path

import pytest
import requests

import ds_stdlib
from services.fakes import FakeRequestsResponse, Recorder


NOW = 1_800_000_000
HOUR = 3600
R = ds_stdlib.stdlib_fetch_result
NEW_TEXT = 'FUN NEW()\n    RETURN 1\nEND_FUN\n'


def _setup(monkeypatch: pytest.MonkeyPatch, fake: Recorder) -> Recorder:
    monkeypatch.setattr(ds_stdlib.time, 'time', lambda: NOW + 0.9)
    monkeypatch.setattr(ds_stdlib.requests, 'get', fake)
    return fake


def _ok() -> Recorder:
    return Recorder(result=FakeRequestsResponse(text=NEW_TEXT))


def _listing(path: Path) -> list[str]:
    return sorted(p.name for p in path.iterdir())


@pytest.mark.parametrize(
    ('age_seconds', 'expected'),
    [
        (0, R.TOO_SOON),
        (12 * HOUR - 1, R.TOO_SOON),
        (12 * HOUR, R.SUCCESS),
        (12 * HOUR + 1, R.SUCCESS),
        (-5 * HOUR, R.TOO_SOON),
    ],
)
def test_interval(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, age_seconds: int, expected: int) -> None:
    # A cached file from the future (clock skew) also counts as too soon.
    fake = _setup(monkeypatch, _ok())
    (tmp_path / f'dpds_stdlib_{NOW - age_seconds}.txt').write_bytes(b'old')
    assert ds_stdlib.fetch_update(str(tmp_path)) == expected
    assert len(fake.calls) == (1 if expected == R.SUCCESS else 0)


def test_interval_uses_newest_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _setup(monkeypatch, _ok())
    (tmp_path / f'dpds_stdlib_{NOW - 100 * HOUR}.txt').write_bytes(b'a')
    (tmp_path / f'dpds_stdlib_{NOW - HOUR}.txt').write_bytes(b'b')
    assert ds_stdlib.fetch_update(str(tmp_path)) == R.TOO_SOON
    assert fake.calls == []


def test_force_fetch_ignores_interval(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _setup(monkeypatch, _ok())
    (tmp_path / f'dpds_stdlib_{NOW}.txt').write_bytes(b'a')
    assert ds_stdlib.fetch_update(str(tmp_path), force_fetch=True) == R.SUCCESS
    assert len(fake.calls) == 1


def test_success_replaces_all_prefixed_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Every 'dpds_stdlib*.txt' is deleted, including names without a timestamp.
    fake = _setup(monkeypatch, _ok())
    for name in ['dpds_stdlib_1.txt', 'dpds_stdlib.txt', 'dpds_stdlib_x.txt', 'dpds_stdlibZ.txt', 'keep.txt']:
        (tmp_path / name).write_bytes(b'old')
    assert ds_stdlib.fetch_update(str(tmp_path)) == R.SUCCESS
    assert _listing(tmp_path) == sorted(['keep.txt', f'dpds_stdlib_{NOW}.txt'])
    written = (tmp_path / f'dpds_stdlib_{NOW}.txt').read_bytes()
    # B54: the download is written as received on every OS (was os.linesep).
    assert written == NEW_TEXT.encode('utf-8')
    assert [(c.args, c.kwargs) for c in fake.calls] == [((ds_stdlib.stdlib_url,), {'timeout': 30})]


def test_only_untimestamped_files_triggers_download(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _setup(monkeypatch, _ok())
    (tmp_path / 'dpds_stdlib.txt').write_bytes(b'old')
    assert ds_stdlib.fetch_update(str(tmp_path)) == R.SUCCESS
    assert _listing(tmp_path) == [f'dpds_stdlib_{NOW}.txt']


def test_missing_dir_downloads_then_fails_to_write(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # fetch_update does not create the folder; the open() fails -> OTHER_ERROR.
    fake = _setup(monkeypatch, _ok())
    missing = tmp_path / 'nope'
    assert ds_stdlib.fetch_update(str(missing)) == R.OTHER_ERROR
    assert len(fake.calls) == 1
    assert not missing.exists()


@pytest.mark.parametrize(
    'fake',
    [
        Recorder(error=requests.exceptions.Timeout('slow')),
        Recorder(error=requests.exceptions.ConnectionError('offline')),
        Recorder(result=FakeRequestsResponse(text='', error=requests.exceptions.HTTPError('404'))),
    ],
    ids=['timeout', 'connection', 'http-error'],
)
def test_network_errors_keep_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake: Recorder) -> None:
    _setup(monkeypatch, Recorder(result=fake.result, error=fake.error))
    old = f'dpds_stdlib_{NOW - 13 * HOUR}.txt'
    (tmp_path / old).write_bytes(b'old')
    assert ds_stdlib.fetch_update(str(tmp_path)) == R.NETWORK_ERROR
    assert _listing(tmp_path) == [old]


def test_non_request_error_is_other_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _setup(monkeypatch, Recorder(error=ValueError('boom')))
    assert ds_stdlib.fetch_update(str(tmp_path)) == R.OTHER_ERROR
