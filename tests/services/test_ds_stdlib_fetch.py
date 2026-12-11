"""Characterize ds_stdlib.fetch_update: 12 h interval, download, cleanup, errors."""

from pathlib import Path

import pytest
import requests

from dpconfig.adapters import ds_stdlib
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
        (-1, R.SUCCESS),
        (-5 * HOUR, R.SUCCESS),
    ],
)
def test_interval(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, age_seconds: int, expected: int) -> None:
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


def test_a_cache_stamped_in_the_future_is_fetched_again_b194(tmp_path: Path) -> None:
    """A clock that was once ahead left a stamp after now: the automatic fetch must still run."""
    urls: list[str] = []

    def fetch(url: str, timeout_s: float, /) -> str:
        assert timeout_s > 0
        urls.append(url)
        return NEW_TEXT

    (tmp_path / f'dpds_stdlib_{NOW + 10 * 24 * HOUR}.txt').write_bytes(b'old')
    assert ds_stdlib.fetch_update(str(tmp_path), fetch=fetch, clock=lambda: NOW) == R.SUCCESS
    assert urls == [ds_stdlib.stdlib_url]
    assert _listing(tmp_path) == [f'dpds_stdlib_{NOW}.txt']


def test_force_fetch_ignores_interval(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _setup(monkeypatch, _ok())
    (tmp_path / f'dpds_stdlib_{NOW}.txt').write_bytes(b'a')
    assert ds_stdlib.fetch_update(str(tmp_path), force_fetch=True) == R.SUCCESS
    assert len(fake.calls) == 1


def test_success_replaces_all_prefixed_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _setup(monkeypatch, _ok())
    for name in ['dpds_stdlib_1.txt', 'dpds_stdlib.txt', 'dpds_stdlib_x.txt', 'dpds_stdlibZ.txt', 'keep.txt']:
        (tmp_path / name).write_bytes(b'old')
    assert ds_stdlib.fetch_update(str(tmp_path)) == R.SUCCESS
    assert _listing(tmp_path) == sorted(['keep.txt', f'dpds_stdlib_{NOW}.txt'])
    written = (tmp_path / f'dpds_stdlib_{NOW}.txt').read_bytes()
    assert written == NEW_TEXT.encode('utf-8')
    assert [(c.args, c.kwargs) for c in fake.calls] == [((ds_stdlib.stdlib_url,), {'timeout': 30})]


def test_only_untimestamped_files_triggers_download(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _setup(monkeypatch, _ok())
    (tmp_path / 'dpds_stdlib.txt').write_bytes(b'old')
    assert ds_stdlib.fetch_update(str(tmp_path)) == R.SUCCESS
    assert _listing(tmp_path) == [f'dpds_stdlib_{NOW}.txt']


def test_missing_dir_downloads_then_fails_to_write(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _setup(monkeypatch, _ok())
    missing = tmp_path / 'nope'
    assert ds_stdlib.fetch_update(str(missing)) == R.OTHER_ERROR
    assert len(fake.calls) == 1
    assert not missing.exists()


@pytest.mark.parametrize('failing', ['write_text', 'replace'])
def test_failed_write_keeps_the_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failing: str) -> None:
    _setup(monkeypatch, _ok())

    def fail(*args: object) -> None:
        raise PermissionError(len(args))

    monkeypatch.setattr(ds_stdlib if failing == 'write_text' else Path, failing, fail)
    (tmp_path / 'dpds_stdlib_1.txt').write_bytes(b'old')
    assert ds_stdlib.fetch_update(str(tmp_path)) == R.OTHER_ERROR
    assert _listing(tmp_path) == ['dpds_stdlib_1.txt']
    assert (tmp_path / 'dpds_stdlib_1.txt').read_bytes() == b'old'


def test_old_copy_is_there_until_the_new_one_is_whole(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The app can end during the fetch's write: no loader may find a missing or cut-off cache."""
    _setup(monkeypatch, _ok())
    (tmp_path / 'dpds_stdlib_1.txt').write_bytes(b'old')
    seen: list[list[str]] = []
    real_write = ds_stdlib.write_text

    def write(path: Path, text: str) -> None:
        real_write(path, text[:3])
        seen.append(ds_stdlib.get_latest_stdlib_lines(str(tmp_path)))
        real_write(path, text)

    monkeypatch.setattr(ds_stdlib, 'write_text', write)
    assert ds_stdlib.fetch_update(str(tmp_path)) == R.SUCCESS
    assert seen == [['old']]
    assert ds_stdlib.get_latest_stdlib_lines(str(tmp_path)) == NEW_TEXT.splitlines()


def test_fetched_file_has_normal_permissions(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """After a run under sudo the next normal run must be able to read the cache."""
    _setup(monkeypatch, _ok())
    plain = tmp_path / 'plain.txt'
    plain.write_bytes(b'')
    assert ds_stdlib.fetch_update(str(tmp_path)) == R.SUCCESS
    assert (tmp_path / f'dpds_stdlib_{NOW}.txt').stat().st_mode == plain.stat().st_mode


def test_force_fetch_in_the_same_second_keeps_the_new_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _setup(monkeypatch, _ok())
    (tmp_path / f'dpds_stdlib_{NOW}.txt').write_bytes(b'old')
    assert ds_stdlib.fetch_update(str(tmp_path), force_fetch=True) == R.SUCCESS
    assert (tmp_path / f'dpds_stdlib_{NOW}.txt').read_bytes() == NEW_TEXT.encode('utf-8')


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
