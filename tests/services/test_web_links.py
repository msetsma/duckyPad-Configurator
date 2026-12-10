"""Characterize web_links.open_url_safe, with webbrowser and the UI's root notice faked.

The ``os.geteuid`` patch targets ``web_links.os`` on purpose: ``shared`` still
imports ``os`` too, so a stale ``shared.os`` patch would pass silently.
"""

import pytest

from dpconfig.entrypoints.common import web_links


URL = 'https://example.invalid/page'


@pytest.fixture
def opened(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Collect URLs passed to webbrowser.open instead of opening a browser."""
    urls: list[str] = []
    monkeypatch.setattr(web_links.webbrowser, 'open', urls.append)
    return urls


def _set_platform(monkeypatch: pytest.MonkeyPatch, platform: str, euid: int | None) -> None:
    monkeypatch.setattr(web_links.sys, 'platform', platform)
    if euid is not None:
        monkeypatch.setattr(web_links.os, 'geteuid', lambda: euid, raising=False)


@pytest.mark.parametrize(('platform', 'euid'), [('win32', None), ('darwin', 0), ('linux', 1000), ('Linux2', 1000)])
def test_opens_browser(monkeypatch: pytest.MonkeyPatch, opened: list[str], platform: str, euid: int | None) -> None:
    notices: list[str] = []
    _set_platform(monkeypatch, platform, euid)
    web_links.open_url_safe(URL, show_root_notice=lambda: notices.append('notice'))
    assert (opened, notices) == ([URL], [])


def test_linux_root_shows_the_notice_instead(
    monkeypatch: pytest.MonkeyPatch, opened: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    notices: list[str] = []
    _set_platform(monkeypatch, 'linux', 0)
    web_links.open_url_safe(URL, show_root_notice=lambda: notices.append('notice'))
    assert (opened, notices) == ([], ['notice'])
    assert f'\nOpen this URL manually ------>   {URL}\n' in capsys.readouterr().out


def test_open_stdlib_doc_url() -> None:
    opened: list[str] = []
    web_links.open_stdlib_doc_url(opened.append)
    assert opened == ['https://github.com/duckyPad/DPDS-Standard-Library/blob/master/README.md']
