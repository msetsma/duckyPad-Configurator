"""ds_stdlib.fetch_update with an injected HTTP GET and clock, and the B20 startup timeout.

B20 (partly fixed in step 6): the automatic startup fetch gives up after
STARTUP_FETCH_TIMEOUT_S (5 s); the "Fetch Latest" button keeps 30 s.
"""

import ast
from pathlib import Path

import pytest
import requests

import ds_stdlib
from domain_errors import NetworkError
from services.fakes import FakeFetch, FakeRequestsResponse, Recorder


NOW = 1_800_000_000
HOUR = 3600
R = ds_stdlib.stdlib_fetch_result
# Every GUI file that may call ``ds_stdlib.fetch_update``; step-7 slices that
# move GUI code into new modules append them here.
GUI_SOURCES: tuple[Path, ...] = (Path(__file__).resolve().parents[2] / 'src' / 'duckypad_config.py',)


def _clock() -> float:
    return NOW + 0.5


def test_timeout_constants() -> None:
    assert ds_stdlib.STDLIB_FETCH_TIMEOUT_S == 30
    assert ds_stdlib.STARTUP_FETCH_TIMEOUT_S == 5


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


def test_startup_timeout_never_raises(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # A slow server at startup ends in NETWORK_ERROR and the cached copy still loads.
    (tmp_path / f'dpds_stdlib_{NOW - 20 * HOUR}.txt').write_bytes(b'CACHED\n')
    monkeypatch.setattr(ds_stdlib.requests, 'get', Recorder(error=requests.exceptions.ReadTimeout('slow')))
    monkeypatch.setattr(ds_stdlib.time, 'time', _clock)
    ds_stdlib.ensure_dpds_stdlib(str(tmp_path))
    result = ds_stdlib.fetch_update(str(tmp_path), timeout_s=ds_stdlib.STARTUP_FETCH_TIMEOUT_S)
    assert result == R.NETWORK_ERROR
    assert ds_stdlib.get_latest_stdlib_lines(str(tmp_path)) == ['CACHED']


def test_force_fetch_keeps_30s(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = Recorder(result=FakeRequestsResponse(text='X'))
    monkeypatch.setattr(ds_stdlib.requests, 'get', fake)
    monkeypatch.setattr(ds_stdlib.time, 'time', _clock)
    assert ds_stdlib.fetch_update(str(tmp_path), force_fetch=True) == R.SUCCESS
    assert [c.kwargs for c in fake.calls] == [{'timeout': 30}]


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
    # B20: the startup fetch passes the 5 s timeout; the button keeps the 30 s default.
    calls = sorted((_keywords(call) for call in _fetch_update_calls()), key=lambda kw: 'force_fetch' in kw)
    assert calls == [{'timeout_s': 'ds_stdlib.STARTUP_FETCH_TIMEOUT_S'}, {'force_fetch': 'True'}]
