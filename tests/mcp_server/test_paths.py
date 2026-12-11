"""The MCP server's write guard keeps writes out of the app data folder by identity, not by path text (B193)."""

import sys
from pathlib import Path

import pytest

from dpconfig.entrypoints.mcp_server import paths
from dpconfig.entrypoints.mcp_server.paths import RefusedError, Workspace


def _workspace(root: Path, app_data: Path) -> Workspace:
    return Workspace(root=root, app_data=str(app_data), stdlib_dir=str(app_data / 'dpds_libs'), label_of=lambda _: None)


def _app_data(tmp_path: Path) -> Path:
    app_data = tmp_path / 'Library' / 'Application Support' / 'dpconfig'
    app_data.mkdir(parents=True)
    return app_data


def _admin_share(path: Path) -> Path:
    """``path`` through the local admin share: ``C:\\x`` is ``\\\\localhost\\C$\\x``."""
    return Path(f'//localhost/{path.drive[0]}$/{path.relative_to(path.anchor).as_posix()}')


@pytest.fixture(autouse=True)
def _no_mountpoint(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(paths.ENV_MSC_MOUNTPOINT, raising=False)


def test_app_data_written_in_another_case_is_refused_b193(tmp_path: Path) -> None:
    app_data = _app_data(tmp_path)
    if not (tmp_path / 'library').exists():
        pytest.skip('this file system tells names apart by letter case')
    ws = _workspace(tmp_path, app_data)
    given = 'library/application support/DPCONFIG/profile_a'
    with pytest.raises(RefusedError, match='data folder'):
        paths.writable(ws, tmp_path / given, given)


@pytest.mark.skipif(sys.platform != 'win32', reason='the admin share is a Windows path')
def test_app_data_reached_through_another_path_text_is_refused_b193(tmp_path: Path) -> None:
    app_data = _app_data(tmp_path)
    root = _admin_share(tmp_path)
    if not root.is_dir():
        pytest.skip('the local admin share is not reachable')
    ws = _workspace(root, app_data)
    given = 'Library/Application Support/dpconfig/new/profile_a'
    with pytest.raises(RefusedError, match='data folder'):
        paths.writable(ws, root / given, given)


def test_a_folder_beside_app_data_is_writable(tmp_path: Path) -> None:
    app_data = _app_data(tmp_path)
    ws = _workspace(tmp_path, app_data)
    given = 'Library/Application Support/dpconfig-trees/profile_a'
    assert paths.writable(ws, tmp_path / given, given) == (tmp_path / given).resolve()
