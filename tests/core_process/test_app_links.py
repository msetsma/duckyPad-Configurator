"""F2 slice 4.7: the links and the app-data folders (``open_link``, ``open_app_folder``).

The core runs in this process behind a fake peer, over the rig of ``test_flush_close_transfer``;
the browser and the file browser are recorders, so no test opens a window or reaches the network.
"""

from collections.abc import Callable
from dataclasses import dataclass, fields, replace
from pathlib import Path

import pytest

from core_process.core_support import Peer
from core_process.test_flush_close_transfer import Rig, _build
from core_process.test_operations import SCENARIOS, Side, _side
from dpconfig.adapters.shared import backup_path, ext_lib_path
from dpconfig.entrypoints.common import log_setup, web_links
from dpconfig.entrypoints.core_process import operations
from dpconfig.entrypoints.core_process.operations import BACKUPS_TEXT, BACKUPS_TITLE, LINKS, Adapters
from dpconfig.service_layer.app_config import AppConfig
from dpconfig.service_layer.session import Session


@pytest.fixture
def rig(tmp_path: Path, make_peer: Callable[..., Peer]) -> Rig:
    side = _side(tmp_path, 'core', SCENARIOS['open_with_unsaved_edits'])
    peer = make_peer(build=_build(side, []))
    peer.hello()
    return Rig(side, peer)


def _urls_of(link: Callable[[web_links.OpenUrl], None]) -> list[str]:
    urls: list[str] = []
    link(urls.append)
    return urls


def test_every_link_opens_its_web_links_page_before_a_load(rig: Rig) -> None:
    for name, link in LINKS.items():
        rig.ok({'name': 'open_link', 'link': name})
        assert rig.side.opened_urls[-1:] == _urls_of(link)
    assert rig.asked == []
    assert len(set(rig.side.opened_urls)) == len(LINKS)
    assert web_links.stdlib_readme_url in rig.side.opened_urls


def test_an_unknown_link_is_a_bad_message(rig: Rig) -> None:
    reply = rig.run({'name': 'open_link', 'link': 'https://example.com'})
    assert reply['error']['code'] == 'bad_message'
    assert rig.side.opened_urls == []


def test_backups_shows_tks_info_then_the_backup_folder(rig: Rig) -> None:
    rig.ok({'name': 'open_app_folder', 'folder': 'backups'})
    assert rig.asked == [('showinfo', BACKUPS_TITLE, BACKUPS_TEXT)]
    assert BACKUPS_TEXT == 'All your backups are here!\n\nCopy back to SD card to restore'
    assert rig.side.opened_folders == [backup_path]


def test_the_stdlib_folder_opens_without_a_question(rig: Rig) -> None:
    rig.ok({'name': 'open_app_folder', 'folder': 'stdlib'})
    assert rig.asked == []
    assert rig.side.opened_folders == [ext_lib_path]


def test_the_log_folder_opens_without_a_question(rig: Rig) -> None:
    rig.ok({'name': 'open_app_folder', 'folder': 'logs'})
    assert rig.asked == []
    assert rig.side.opened_folders == [str(log_setup.LOG_DIR)]


def test_an_unknown_app_folder_is_a_bad_message(rig: Rig) -> None:
    reply = rig.run({'name': 'open_app_folder', 'folder': 'dumps'})
    assert reply['error']['code'] == 'bad_message'
    assert rig.side.opened_folders == []


@dataclass(frozen=True)
class _RootSide(Side):
    """A side whose browser call finds the app running as root on Linux: it shows the notice instead."""

    def adapters(self, session: Session) -> Adapters:
        def open_url(url: str, notice: Callable[[], object]) -> None:
            del url
            notice()

        return replace(super().adapters(session), open_url=open_url)


def test_a_link_as_root_on_linux_shows_the_notice(tmp_path: Path, make_peer: Callable[..., Peer]) -> None:
    plain = _side(tmp_path, 'core', SCENARIOS['open_with_unsaved_edits'])
    side = _RootSide(**{f.name: getattr(plain, f.name) for f in fields(plain)})
    peer = make_peer(build=_build(side, []))
    peer.hello()
    rig = Rig(side, peer)
    rig.ok({'name': 'open_link', 'link': 'discord'})
    assert rig.asked == [('showinfo', 'Info', web_links.ROOT_BROWSER_NOTICE)]


def test_the_real_folder_opener_is_the_backup_buttons(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, str, object]] = []
    monkeypatch.setattr(
        operations.backup_folder,
        'open_backup_folder',
        lambda path, platform, open_url: calls.append((path, platform, open_url)),
    )
    Adapters.real(AppConfig(ui_scale=1.0, msc_mountpoint=None, msc_timeout_s=20)).open_folder('/some/folder')
    assert calls == [('/some/folder', operations.sys.platform, operations.webbrowser.open)]
