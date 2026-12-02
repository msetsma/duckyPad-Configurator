"""Characterize progress_report.ui_print and shared.open_directory_in_file_browser."""

from dataclasses import dataclass, field

import pytest

import shared
from progress_report import ui_print


@dataclass(frozen=True)
class _Calls:
    """Records the calls made on the fake Tk objects."""

    log: list[tuple[str, object]] = field(default_factory=list)


@dataclass(frozen=True)
class _FakeVar:
    calls: _Calls

    def set(self, value: object) -> None:
        self.calls.log.append(('set', value))


@dataclass(frozen=True)
class _FakeRoot:
    calls: _Calls

    def update(self) -> None:
        self.calls.log.append(('update', None))


def test_ui_print_sets_str_then_updates() -> None:
    calls = _Calls()
    ui_print(42, _FakeRoot(calls), _FakeVar(calls))
    assert calls.log == [('set', '42'), ('update', None)]


@pytest.mark.parametrize('which', ['root', 'var', 'both'])
def test_ui_print_noop_when_either_is_none(which: str) -> None:
    calls = _Calls()
    root = None if which in {'root', 'both'} else _FakeRoot(calls)
    var = None if which in {'var', 'both'} else _FakeVar(calls)
    ui_print('x', root, var)
    assert calls.log == []


@pytest.mark.parametrize(
    ('system', 'expected'),
    [
        ('Windows', [('startfile', 'P')]),
        ('Darwin', [('run', ['open', 'P'])]),
        ('Linux', [('run', ['xdg-open', 'P'])]),
        ('FreeBSD', []),
        ('linux', []),
    ],
)
def test_open_directory_dispatches_on_platform_system(
    monkeypatch: pytest.MonkeyPatch, system: str, expected: list[tuple[str, object]]
) -> None:
    # The match is exact and case-sensitive; other systems do nothing.
    calls: list[tuple[str, object]] = []

    def fake_run(argv: list[str]) -> None:
        calls.append(('run', argv))

    def fake_startfile(path: str) -> None:
        calls.append(('startfile', path))

    monkeypatch.setattr(shared.platform, 'system', lambda: system)
    monkeypatch.setattr(shared.subprocess, 'run', fake_run)
    monkeypatch.setattr(shared.os, 'startfile', fake_startfile, raising=False)
    shared.open_directory_in_file_browser('P')
    assert calls == expected
