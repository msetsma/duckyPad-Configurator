"""ds_stdlib.fetch_update deletes the temporary files of a cache write that the end of the app cut off.

Only a regular file with the exact name ``_write_whole`` gives one, and unchanged for
``STALE_TEMP_HOURS``, goes: a second running instance may be writing a younger one.
"""

import os
import threading
from pathlib import Path

import pytest

from dpconfig.adapters import ds_stdlib
from services.fakes import FakeFetch


NOW = 1_800_000_000
HOUR = 3600
R = ds_stdlib.stdlib_fetch_result
OLD = ds_stdlib.STALE_TEMP_HOURS * HOUR
LEFTOVER = 'dpds_stdlib_1700000000.txt.4321.140234567890.tmp'
FRESH_CACHE = f'dpds_stdlib_{NOW - HOUR}.txt'


def _file(folder: Path, name: str, age_s: int) -> Path:
    path = folder / name
    path.write_bytes(b'cut off')
    os.utime(path, (NOW - age_s, NOW - age_s))
    return path


def _startup(folder: Path, fetch: FakeFetch | None = None) -> ds_stdlib.stdlib_fetch_result:
    return ds_stdlib.fetch_update(str(folder), fetch=fetch or FakeFetch(text='NEW'), clock=lambda: NOW)


def _names(folder: Path) -> list[str]:
    return sorted(path.name for path in folder.iterdir())


def test_old_leftover_goes_without_a_download(tmp_path: Path) -> None:
    _file(tmp_path, FRESH_CACHE, HOUR)
    _file(tmp_path, LEFTOVER, OLD)
    assert _startup(tmp_path) == R.TOO_SOON
    assert _names(tmp_path) == [FRESH_CACHE]


def test_old_leftover_goes_when_the_download_fails(tmp_path: Path) -> None:
    _file(tmp_path, LEFTOVER, OLD)
    assert _startup(tmp_path, FakeFetch(error=ValueError('x'))) == R.OTHER_ERROR
    assert _names(tmp_path) == []


@pytest.mark.parametrize('age_s', [0, HOUR, OLD - 1, -OLD])
def test_a_file_another_instance_may_be_writing_stays(tmp_path: Path, age_s: int) -> None:
    _file(tmp_path, LEFTOVER, age_s)
    assert _startup(tmp_path) == R.SUCCESS
    assert _names(tmp_path) == sorted([LEFTOVER, f'dpds_stdlib_{NOW}.txt'])


@pytest.mark.parametrize(
    'name',
    [
        'dpds_stdlib_1.tmp',
        'dpds_stdlib_1.txt.tmp',
        'dpds_stdlib_1.txt.2.tmp',
        'dpds_stdlib_1.txt.2.3.tmp.bak',
        'dpds_stdlib_1.txt.2.3.4.tmp',
        'dpds_stdlib_x.txt.2.3.tmp',
        'dpds_stdlib_1.txt.2.x.tmp',
        'dpds_stdlib_1.txt.٢.3.tmp',
        'my_dpds_stdlib_1.txt.2.3.tmp',
        'notes.tmp',
    ],
)
def test_old_files_with_other_names_stay(tmp_path: Path, name: str) -> None:
    _file(tmp_path, FRESH_CACHE, HOUR)
    _file(tmp_path, name, OLD)
    assert _startup(tmp_path) == R.TOO_SOON
    assert _names(tmp_path) == sorted([FRESH_CACHE, name])


def test_a_folder_with_a_leftover_name_stays(tmp_path: Path) -> None:
    (tmp_path / LEFTOVER).mkdir()
    os.utime(tmp_path / LEFTOVER, (NOW - OLD, NOW - OLD))
    assert _startup(tmp_path) == R.SUCCESS
    assert _names(tmp_path) == sorted([LEFTOVER, f'dpds_stdlib_{NOW}.txt'])


@pytest.mark.parametrize('failing', ['unlink', 'lstat'])
def test_a_failed_delete_does_not_stop_the_fetch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failing: str) -> None:
    _file(tmp_path, LEFTOVER, OLD)
    real = getattr(Path, failing)

    def fail(path: Path, *args: object, **kwargs: object) -> object:
        if path.name == LEFTOVER:
            raise PermissionError(path.name)
        return real(path, *args, **kwargs)

    monkeypatch.setattr(Path, failing, fail)
    assert _startup(tmp_path) == R.SUCCESS
    assert (tmp_path / f'dpds_stdlib_{NOW}.txt').read_bytes() == b'NEW'
    assert LEFTOVER in _names(tmp_path)


def test_one_failed_delete_does_not_keep_the_others(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _file(tmp_path, FRESH_CACHE, HOUR)
    names = [f'dpds_stdlib_{stamp}.txt.1.2.tmp' for stamp in (1, 2, 3)]
    for name in names:
        _file(tmp_path, name, OLD)
    real_unlink = Path.unlink

    def unlink(path: Path, missing_ok: bool = False) -> None:
        if path.name == names[1]:
            raise PermissionError(path.name)
        real_unlink(path, missing_ok)

    monkeypatch.setattr(Path, 'unlink', unlink)
    assert _startup(tmp_path) == R.TOO_SOON
    assert _names(tmp_path) == sorted([names[1], FRESH_CACHE])


def test_the_file_a_cut_off_write_leaves_is_found_a_day_later(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The real writer's name matches. ``SystemExit`` stands for the end of the app: no cleanup runs."""

    def end_app(*args: object) -> None:
        raise SystemExit(len(args))

    with monkeypatch.context() as patch:
        patch.setattr(Path, 'replace', end_app)
        with pytest.raises(SystemExit):
            _startup(tmp_path)
    [leftover] = tmp_path.iterdir()
    assert leftover.name == f'dpds_stdlib_{NOW}.txt.{os.getpid()}.{threading.get_ident()}.tmp'
    os.utime(leftover, (NOW - OLD, NOW - OLD))
    assert _startup(tmp_path) == R.SUCCESS
    assert _names(tmp_path) == [f'dpds_stdlib_{NOW}.txt']
