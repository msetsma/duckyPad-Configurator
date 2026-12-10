"""Characterize shared.open_directory_in_file_browser."""

import pytest

from dpconfig.adapters import shared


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
