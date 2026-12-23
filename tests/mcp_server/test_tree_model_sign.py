"""dpc-7yv: the MCP tools refuse a tree whose name or ``pad.json`` says the other model than their ``model``."""

from collections.abc import Callable
from pathlib import Path

import pytest

from dpconfig.entrypoints.mcp_server import tree_tools
from dpconfig.entrypoints.mcp_server.tree_tools import KeyEdit, RefusedError, Target, Workspace
from mcp_server.mcp_support import make_workspace, snapshot


@pytest.fixture
def ws(tmp_path: Path) -> Workspace:
    return make_workspace(tmp_path)


def _refused(call: Callable[[], object], *, match: str) -> None:
    with pytest.raises(RefusedError, match=match):
        call()


def test_write_key_refuses_a_tree_whose_name_says_the_other_model(ws: Workspace) -> None:
    """dpc-7yv: a 2020 backup read as the default "pro" model is refused, and key 20 is never written there."""
    backup = Target('duckyPad_backup_2026-12-10T08-00-00', '2020')
    tree_tools.create_profile(ws, 'Work', backup)
    before = snapshot(ws.root)
    _refused(
        lambda: tree_tools.write_key(ws, 'Work', 20, KeyEdit('ENTER', name='k'), Target(backup.tree)),
        match='its name says so',
    )
    assert snapshot(ws.root) == before


@pytest.mark.parametrize(
    ('tree', 'record'),
    [
        ('duckyPad_backup_2026-12-10T08-00-00', None),
        ('copy', '{"schema": 1, "model": "2020", "serial": null, "name": "Desk", "last_deploy": null}'),
    ],
    ids=['name', 'pad.json'],
)
def test_create_profile_refuses_a_tree_that_says_the_other_model(ws: Workspace, tree: str, record: str | None) -> None:
    """dpc-7yv: create_profile checks the tree's model as every read does, and writes nothing when refused."""
    folder = ws.root / tree
    folder.mkdir()
    if record is not None:
        (folder / 'pad.json').write_text(record, encoding='utf-8')
    before = snapshot(ws.root)
    _refused(lambda: tree_tools.create_profile(ws, 'Work', Target(tree)), match='says so')
    assert snapshot(ws.root) == before


def test_create_profile_in_a_new_tree_and_a_tree_without_a_sign(ws: Workspace) -> None:
    (ws.root / 'plain').mkdir()
    for tree in ('fresh', 'plain', 'duckyPad_backup_mine'):
        assert tree_tools.create_profile(ws, 'Work', Target(tree))['number'] == 1
