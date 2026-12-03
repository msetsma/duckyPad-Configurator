"""ds_stdlib.fetch_update with an injected HTTP GET and clock, and the B20 startup timeout.

B20: the automatic startup fetch gives up after
STARTUP_FETCH_TIMEOUT_S (5 s); the "Fetch Latest" button keeps 30 s.
"""

import ast
import threading
from pathlib import Path

import pytest
from src_paths import module_paths

from dpconfig.adapters import ds_stdlib
from dpconfig.adapters.http_fetch import HttpGet
from dpconfig.domain.domain_errors import NetworkError
from services.fakes import FakeFetch, FakeRequestsResponse, Recorder


NOW = 1_800_000_000
HOUR = 3600
R = ds_stdlib.stdlib_fetch_result
GUI_SOURCES: tuple[Path, ...] = module_paths(('startup_checks', 'tk_gui', 'ui_header_editor'))


def _clock() -> float:
    return NOW + 0.5


def test_injected_fetch_and_clock(tmp_path: Path) -> None:
    fetch = FakeFetch(text='FUN X()\nEND_FUN\n')
    (tmp_path / f'dpds_stdlib_{NOW - 13 * HOUR}.txt').write_bytes(b'old')
    assert ds_stdlib.fetch_update(str(tmp_path), fetch=fetch, clock=_clock) == R.SUCCESS
    assert fetch.calls == [(ds_stdlib.stdlib_url, 30)]
    assert sorted(p.name for p in tmp_path.iterdir()) == [f'dpds_stdlib_{NOW}.txt']
    assert (tmp_path / f'dpds_stdlib_{NOW}.txt').read_bytes() == b'FUN X()\nEND_FUN\n'


def test_injected_clock_decides_too_soon(tmp_path: Path) -> None:
    fetch = FakeFetch(text='X')
    (tmp_path / f'dpds_stdlib_{NOW - HOUR}.txt').write_bytes(b'old')
    assert ds_stdlib.fetch_update(str(tmp_path), fetch=fetch, clock=_clock) == R.TOO_SOON
    assert fetch.calls == []


def test_injected_network_error_keeps_cache(tmp_path: Path) -> None:
    old = f'dpds_stdlib_{NOW - 13 * HOUR}.txt'
    (tmp_path / old).write_bytes(b'old')
    fetch = FakeFetch(error=NetworkError('offline'))
    assert ds_stdlib.fetch_update(str(tmp_path), fetch=fetch, clock=_clock) == R.NETWORK_ERROR
    assert [p.name for p in tmp_path.iterdir()] == [old]


def test_startup_timeout_reaches_requests(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = Recorder(result=FakeRequestsResponse(text='X'))
    monkeypatch.setattr(ds_stdlib.requests, 'get', fake)
    monkeypatch.setattr(ds_stdlib.time, 'time', _clock)
    result = ds_stdlib.fetch_update(str(tmp_path), timeout_s=ds_stdlib.STARTUP_FETCH_TIMEOUT_S)
    assert result == R.SUCCESS
    assert [(c.args, c.kwargs) for c in fake.calls] == [((ds_stdlib.stdlib_url,), {'timeout': 5})]


def test_force_fetch_keeps_30s(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = Recorder(result=FakeRequestsResponse(text='X'))
    monkeypatch.setattr(ds_stdlib.requests, 'get', fake)
    monkeypatch.setattr(ds_stdlib.time, 'time', _clock)
    assert ds_stdlib.fetch_update(str(tmp_path), force_fetch=True) == R.SUCCESS
    assert [c.kwargs for c in fake.calls] == [{'timeout': 30}]


def test_two_fetches_never_overlap(tmp_path: Path) -> None:
    """B20: "Fetch Latest" may start while the startup fetch still runs; then it waits, and downloads after it."""
    started, release = threading.Event(), threading.Event()
    events: list[str] = []

    def slow(url: str, timeout_s: float) -> str:
        del url, timeout_s
        started.set()
        assert release.wait(10)
        events.append('slow ended')
        return 'SLOW'

    def forced(url: str, timeout_s: float) -> str:
        del url, timeout_s
        events.append('forced began')
        return 'FORCED'

    def run(get: HttpGet, stamp: int) -> threading.Thread:
        thread = threading.Thread(
            target=lambda: ds_stdlib.fetch_update(str(tmp_path), True, fetch=get, clock=lambda: stamp), daemon=True
        )
        thread.start()
        return thread

    first = run(slow, NOW)
    assert started.wait(10)
    second = run(forced, NOW + 1)
    second.join(0.2)
    assert events == []
    release.set()
    for thread in (first, second):
        thread.join(10)
    assert events == ['slow ended', 'forced began']
    assert [(p.name, p.read_text(encoding='utf-8')) for p in tmp_path.iterdir()] == [
        (f'dpds_stdlib_{NOW + 1}.txt', 'FORCED')
    ]


def _fetch_update_calls() -> list[ast.Call]:
    trees = [ast.parse(source.read_text(encoding='utf-8')) for source in GUI_SOURCES]
    return [
        node
        for tree in trees
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'fetch_update'
    ]


def _keywords(call: ast.Call) -> dict[str, str]:
    return {kw.arg or '**': ast.unparse(kw.value) for kw in call.keywords}


def test_gui_startup_fetch_uses_short_timeout() -> None:
    calls = sorted((_keywords(call) for call in _fetch_update_calls()), key=lambda kw: 'force_fetch' in kw)
    assert calls == [{'timeout_s': 'ds_stdlib.STARTUP_FETCH_TIMEOUT_S'}, {'force_fetch': 'True'}]
