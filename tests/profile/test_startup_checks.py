"""Step 8.5 (B20): the startup stdlib fetch and app update check run in the background, without Tk."""

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path

import pytest
from app_state_support import make_app_state

from dpconfig.adapters import check_update, ds_stdlib
from dpconfig.adapters.check_update import UpdateStatus
from dpconfig.entrypoints.tk import startup_checks
from dpconfig.entrypoints.tk.app_state import AppState


WAIT_S = 10
CACHED = 'FUN CACHED()\nEND_FUN\n'
FETCHED = 'FUN FETCHED()\nEND_FUN\n'
LISTING = ('USE_STDLIB', 'FETCHED()')
R = ds_stdlib.stdlib_fetch_result


class CheckFailedError(RuntimeError):
    """What the update check raises in the test."""


def _pump() -> None:
    return


@dataclass(frozen=True)
class _RecordedStatus:
    """A status line showing ``first``; ``texts`` is every text it got, ``painted`` the one shown at each update."""

    first: str
    on_update: Callable[[], object] = _pump
    later: list[str] = field(default_factory=list)
    painted: list[str] = field(default_factory=list)

    @property
    def texts(self) -> list[str]:
        return [self.first, *self.later]

    def set(self, text: str, /) -> None:
        self.later.append(text)

    def get(self) -> str:
        return self.texts[-1]

    def update(self) -> None:
        self.painted.append(self.get())
        self.on_update()


def _cache(lib_dir: Path, text: str, stamp: int) -> None:
    (lib_dir / f'dpds_stdlib_{stamp}.txt').write_text(text, encoding='utf-8', newline='')


def _checked_state() -> AppState:
    state = make_app_state()
    state.editor = replace(state.editor, last_edit=5.0, last_listing=LISTING)
    return state


def test_cached_stdlib_is_loaded_before_the_fetch_ends(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _cache(tmp_path, CACHED, 1)
    state, release = _checked_state(), threading.Event()
    seen: list[tuple[str, float]] = []

    def fetch(path: str, *, timeout_s: float) -> ds_stdlib.stdlib_fetch_result:
        seen.append((path, timeout_s))
        assert release.wait(WAIT_S)
        _cache(tmp_path, FETCHED, 2)
        return R.SUCCESS

    monkeypatch.setattr(ds_stdlib, 'fetch_update', fetch)
    startup_checks.load_stdlib(state, str(tmp_path))
    state.background.apply_finished()
    assert state.session.settings.stdlib_line_list == CACHED.splitlines()
    assert state.editor.last_listing == LISTING

    status = _RecordedStatus('/old', on_update=release.set)
    startup_checks.finish_stdlib_fetch(state, status)
    assert status.texts == ['/old', startup_checks.STDLIB_WAIT_STATUS, '/old']
    assert set(status.painted) == {startup_checks.STDLIB_WAIT_STATUS}
    assert state.session.settings.stdlib_line_list == FETCHED.splitlines()
    assert (state.editor.last_edit, state.editor.last_listing) == (5.0, ())
    assert seen == [(str(tmp_path), ds_stdlib.STARTUP_FETCH_TIMEOUT_S)]


@pytest.mark.parametrize('result', [R.TOO_SOON, R.NETWORK_ERROR, R.OTHER_ERROR])
def test_other_results_keep_the_cached_stdlib(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, result: ds_stdlib.stdlib_fetch_result
) -> None:
    _cache(tmp_path, CACHED, 1)
    monkeypatch.setattr(ds_stdlib, 'fetch_update', lambda path, **kwargs: result)
    state = _checked_state()
    startup_checks.load_stdlib(state, str(tmp_path))
    startup_checks.finish_stdlib_fetch(state, _RecordedStatus('/old'))
    assert state.session.settings.stdlib_line_list == CACHED.splitlines()
    assert state.editor.last_listing == LISTING


@pytest.mark.parametrize('result', [R.TOO_SOON, R.NETWORK_ERROR, R.OTHER_ERROR])
def test_a_cache_another_instance_replaced_is_used(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, result: ds_stdlib.stdlib_fetch_result
) -> None:
    _cache(tmp_path, CACHED, 1)

    def fetch(path: str, *, timeout_s: float) -> ds_stdlib.stdlib_fetch_result:
        del path, timeout_s
        _cache(tmp_path, FETCHED, 2)
        return result

    monkeypatch.setattr(ds_stdlib, 'fetch_update', fetch)
    state = _checked_state()
    startup_checks.load_stdlib(state, str(tmp_path))
    startup_checks.finish_stdlib_fetch(state, _RecordedStatus('/old'))
    assert state.session.settings.stdlib_line_list == FETCHED.splitlines()
    assert state.editor.last_listing == ()


def test_an_ended_fetch_shows_no_wait_text(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fetch(path: str, *, timeout_s: float) -> ds_stdlib.stdlib_fetch_result:
        del path, timeout_s
        _cache(tmp_path, FETCHED, 2)
        return R.SUCCESS

    _cache(tmp_path, CACHED, 1)
    monkeypatch.setattr(ds_stdlib, 'fetch_update', fetch)
    state, status = _checked_state(), _RecordedStatus('/old')
    startup_checks.load_stdlib(state, str(tmp_path))
    deadline = time.monotonic() + WAIT_S
    while state.background.is_running(startup_checks.STDLIB_FETCH):
        assert time.monotonic() < deadline
        time.sleep(0.01)
    startup_checks.finish_stdlib_fetch(state, status)
    assert status.texts == ['/old']
    assert state.session.settings.stdlib_line_list == FETCHED.splitlines()


@pytest.mark.parametrize('is_failing', [False, True])
def test_fetch_latest_returns_at_once_and_save_waits_for_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, is_failing: bool
) -> None:
    """B20: "Fetch Latest" runs on a daemon thread; its result is used and shown on this one."""
    monkeypatch.setattr(threading, 'excepthook', lambda args: None)
    _cache(tmp_path, CACHED, 1)
    state, release = _checked_state(), threading.Event()
    seen: list[tuple[str, bool, bool]] = []
    shown: list[tuple[ds_stdlib.stdlib_fetch_result, list[str], threading.Thread]] = []

    def fetch(path: str, *, force_fetch: bool) -> ds_stdlib.stdlib_fetch_result:
        seen.append((path, force_fetch, threading.current_thread().daemon))
        assert release.wait(WAIT_S)
        _cache(tmp_path, FETCHED, 2)
        if is_failing:
            raise CheckFailedError
        return R.SUCCESS

    monkeypatch.setattr(ds_stdlib, 'fetch_update', fetch)
    startup_checks.fetch_latest_stdlib(
        state,
        str(tmp_path),
        lambda result: shown.append((result, state.session.settings.stdlib_line_list, threading.current_thread())),
    )
    state.background.apply_finished()
    assert shown == []

    status = _RecordedStatus('/old', on_update=release.set)
    startup_checks.finish_stdlib_fetch(state, status)
    expected = R.OTHER_ERROR if is_failing else R.SUCCESS
    assert shown == [(expected, FETCHED.splitlines(), threading.current_thread())]
    assert seen == [(str(tmp_path), True, True)]
    assert status.texts == ['/old', startup_checks.STDLIB_WAIT_STATUS, '/old']
    assert state.editor.last_listing == ()


def test_save_waits_for_the_startup_fetch_and_fetch_latest(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _cache(tmp_path, CACHED, 1)
    state, release = _checked_state(), threading.Event()
    ended: list[bool] = []

    def fetch(path: str, **kwargs: object) -> ds_stdlib.stdlib_fetch_result:
        del path
        assert release.wait(WAIT_S)
        ended.append('force_fetch' in kwargs)
        return R.SUCCESS

    monkeypatch.setattr(ds_stdlib, 'fetch_update', fetch)
    startup_checks.load_stdlib(state, str(tmp_path))
    startup_checks.fetch_latest_stdlib(state, str(tmp_path), lambda result: None)
    startup_checks.finish_stdlib_fetch(state, _RecordedStatus('/old', on_update=release.set))
    assert sorted(ended) == [False, True]


@pytest.mark.parametrize('is_failing', [False, True])
def test_app_update_status_reaches_show_on_this_thread(monkeypatch: pytest.MonkeyPatch, is_failing: bool) -> None:
    monkeypatch.setattr(threading, 'excepthook', lambda args: None)
    versions: list[str] = []

    def check(version: str) -> UpdateStatus:
        versions.append(version)
        if is_failing:
            raise CheckFailedError
        return UpdateStatus.UPDATE_AVAILABLE

    monkeypatch.setattr(check_update, 'get_pc_app_update_status', check)
    shown: list[tuple[UpdateStatus, threading.Thread]] = []
    state = make_app_state()
    startup_checks.start_app_update_check(
        state, '1.2.3', lambda status: shown.append((status, threading.current_thread()))
    )
    state.background.finish(startup_checks.APP_UPDATE_CHECK, state.jobs, _pump)
    expected = UpdateStatus.UNKNOWN if is_failing else UpdateStatus.UPDATE_AVAILABLE
    assert shown == [(expected, threading.current_thread())]
    assert versions == ['1.2.3']
