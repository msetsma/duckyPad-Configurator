"""Characterize shared.open_url_safe with webbrowser and the Tk dialog mocked.

This module needs tkinter (the Linux-root branch imports tkinter.messagebox);
the URL wrappers live in test_shared_url_wrappers.py so they run without it.
"""

import pytest

import shared


tkinter_messagebox = pytest.importorskip('tkinter.messagebox')

URL = 'https://example.invalid/page'


@pytest.fixture
def opened(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Collect URLs passed to webbrowser.open instead of opening a browser."""
    urls: list[str] = []
    monkeypatch.setattr(shared.webbrowser, 'open', urls.append)
    return urls


@pytest.fixture
def dialogs(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, object]]:
    """Collect messagebox.showinfo calls instead of showing a dialog."""
    calls: list[dict[str, object]] = []

    def fake_showinfo(**kwargs: object) -> None:
        calls.append(kwargs)

    monkeypatch.setattr(tkinter_messagebox, 'showinfo', fake_showinfo)
    return calls


def _set_platform(monkeypatch: pytest.MonkeyPatch, platform: str, euid: int | None) -> None:
    monkeypatch.setattr(shared.sys, 'platform', platform)
    if euid is not None:
        monkeypatch.setattr(shared.os, 'geteuid', lambda: euid, raising=False)


@pytest.mark.parametrize(('platform', 'euid'), [('win32', None), ('darwin', 0), ('linux', 1000), ('Linux2', 1000)])
def test_opens_browser(monkeypatch: pytest.MonkeyPatch, opened: list[str], platform: str, euid: int | None) -> None:
    # macOS root still opens the browser; only Linux root is special-cased.
    _set_platform(monkeypatch, platform, euid)
    shared.open_url_safe(URL)
    assert opened == [URL]


def test_linux_root_shows_dialog_instead(
    monkeypatch: pytest.MonkeyPatch,
    opened: list[str],
    dialogs: list[dict[str, object]],
    capsys: pytest.CaptureFixture[str],
) -> None:
    _set_platform(monkeypatch, 'linux', 0)
    shared.open_url_safe(URL)
    assert opened == []
    assert dialogs == [
        {
            'title': 'Info',
            'message': 'Cannot open webbrowser as root.\n\nPlease click the link printed in your terminal manually.',
        }
    ]
    assert f'\nOpen this URL manually ------>   {URL}\n' in capsys.readouterr().out


def test_linux_root_dialog_failure_is_swallowed(
    monkeypatch: pytest.MonkeyPatch, opened: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    def broken_showinfo(**kwargs: object) -> None:
        raise RuntimeError(f'no display {sorted(kwargs)}')

    monkeypatch.setattr(tkinter_messagebox, 'showinfo', broken_showinfo)
    _set_platform(monkeypatch, 'linux', 0)
    shared.open_url_safe(URL)
    assert opened == []
    assert "no display ['message', 'title']" in capsys.readouterr().out
