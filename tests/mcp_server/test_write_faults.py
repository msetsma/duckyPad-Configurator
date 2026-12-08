"""A tool call that changes several files changes all of them or none (docs/mcp-server.md §3, "One change").

Every disk change ``tree_change`` makes goes through one of its five seams. These tests fail each call in turn
and check what ``profile_store.load_tree`` reads afterwards: the tree as the call found it, byte for byte, or,
for a fault in deleting the server's own hidden files once every change is in, the finished tree. Two faults,
the second in taking a change back, give ``PartialChangeError``: it names what each change left, and every byte
the call found is still in the tree, so the load reads it without loss.
"""

import errno
import os
import re
import stat
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from dpconfig.adapters import profile_store
from dpconfig.adapters.load_report import SkippedPath, SkipReason
from dpconfig.entrypoints.mcp_server import tree_change, tree_tools
from dpconfig.entrypoints.mcp_server.tree_change import PartialChangeError
from dpconfig.entrypoints.mcp_server.tree_tools import KeyEdit, ProfileEdit, Target, Workspace
from mcp_server.mcp_support import make_workspace, snapshot


SEAMS = ('_new_file', '_rename', '_delete', '_make_folder', '_delete_folder')
PRO = Target('pad')
DP20 = Target('pad', '2020')
INJECTED = 'injected fault'

Call = tuple[str, tuple[Path, ...]]
Rule = Callable[[Sequence[Call]], bool]


class Faults:
    """Records every disk change ``tree_change`` makes (seam, paths) and fails those ``rule`` picks.

    ``rule`` sees every call so far, the current one last.
    """

    def __init__(self, rule: Rule) -> None:
        self.rule = rule
        self.calls: list[Call] = []

    def wrap(self, seam: str, real: Callable[..., Any]) -> Callable[..., Any]:
        def call(*args: Any) -> Any:
            self.calls.append((seam, tuple(a for a in args if isinstance(a, Path))))
            if self.rule(self.calls):
                raise OSError(errno.EIO, INJECTED, str(self.calls[-1][1][0]))
            return real(*args)

        return call


def _inject(monkeypatch: pytest.MonkeyPatch, rule: Rule) -> Faults:
    faults = Faults(rule)
    for seam in SEAMS:
        monkeypatch.setattr(tree_change, seam, faults.wrap(seam, getattr(tree_change, seam)))
    return faults


def _never(calls: Sequence[Call]) -> bool:
    return False


def _at(n: int) -> Rule:
    """Fail call ``n`` (0-based) only."""
    return lambda calls: len(calls) - 1 == n


def _nth(seam: str, name: str, occurrence: int) -> Rule:
    """Fail the ``occurrence``-th call (1-based) of ``seam`` whose last path is named ``name``."""

    def rule(calls: Sequence[Call]) -> bool:
        hits = [c for c in calls if c[0] == seam and c[1][-1].name == name]
        return calls[-1] in hits and len(hits) == occurrence

    return rule


def _from(seam: str, name: str) -> Rule:
    """Fail every call of ``seam`` whose first path is named ``name`` (a move aside starts at the entry)."""
    return lambda calls: calls[-1][0] == seam and calls[-1][1][0].name == name


def _either(*rules: Rule) -> Rule:
    return lambda calls: any(rule(calls) for rule in rules)


@dataclass(frozen=True)
class Scenario:
    target: Target
    setup: Callable[[Workspace], object]
    call: Callable[[Workspace], object]


def _work(ws: Workspace, target: Target = PRO) -> None:
    """Profile Work: key 1 (press and release), key 2."""
    tree_tools.create_profile(ws, 'Work', target)
    tree_tools.write_key(ws, 'Work', 1, KeyEdit('CTRL c', 'STRING up', name='Copy'), target)
    tree_tools.write_key(ws, 'Work', 2, KeyEdit('CTRL v', name='Paste'), target)


def _nothing(ws: Workspace) -> None:
    """No tree yet."""


SCENARIOS = {
    'write_key_new_key': Scenario(
        PRO, _work, lambda ws: tree_tools.write_key(ws, 'Work', 3, KeyEdit('ENTER', 'STRING x', name='New'), PRO)
    ),
    'write_key_change': Scenario(
        PRO,
        _work,
        lambda ws: tree_tools.write_key(
            ws, 'Work', 1, KeyEdit('CTRL x', 'STRING down', name='Cut', color='#102030'), PRO
        ),
    ),
    'write_key_2020': Scenario(
        DP20,
        lambda ws: _work(ws, DP20),
        lambda ws: tree_tools.write_key(ws, 'Work', 15, KeyEdit('ENTER', name='Last'), DP20),
    ),
    'clear_key': Scenario(PRO, _work, lambda ws: tree_tools.clear_key(ws, 'Work', 1, PRO)),
    'clear_key_2020': Scenario(DP20, lambda ws: _work(ws, DP20), lambda ws: tree_tools.clear_key(ws, 'Work', 1, DP20)),
    'create_profile': Scenario(PRO, _work, lambda ws: tree_tools.create_profile(ws, 'Home', PRO)),
    'create_profile_new_tree': Scenario(
        Target('pad/sub'), _nothing, lambda ws: tree_tools.create_profile(ws, 'Work', Target('pad/sub'))
    ),
    'write_profile_config': Scenario(
        PRO, _work, lambda ws: tree_tools.write_profile_config(ws, 'Work', ProfileEdit(bg_color='#010203'), PRO)
    ),
}


def _workspace(base: Path) -> Workspace:
    base.mkdir()
    return make_workspace(base)


def _loaded(ws: Workspace, target: Target) -> object:
    """What ``profile_store.load_tree`` reads from the tree: every profile, setting, key and the load report."""
    tree = ws.root / target.tree
    if not tree.is_dir():
        return None
    loaded = profile_store.load_tree(str(tree), is_dir_for_dp24=target.model == 'pro')
    profiles = [
        (
            Path(str(p.path)).name,
            p.name,
            (p.bg_color, p.kd_color, p.dim_unused, p.is_landscape, p.is_upper_re_halfstep, p.is_lower_re_halfstep),
            p.unparsed_config_lines,
            [
                (slot, k.name, k.name_line2, k.color, k.allow_abort, k.dont_repeat, k.script, k.script_on_release)
                for slot, k in enumerate(p.keylist)
                if k is not None
            ],
        )
        for p in loaded.profiles
    ]
    return profiles, loaded.user_header, loaded.report


def _hidden(files: dict[str, bytes | None]) -> dict[str, bytes | None]:
    return {path: data for path, data in files.items() if Path(path).name.startswith('.')}


def _visible(files: dict[str, bytes | None]) -> dict[str, bytes | None]:
    return {path: data for path, data in files.items() if not Path(path).name.startswith('.')}


def _outcome(scenario: Scenario, ws: Workspace) -> OSError | None:
    try:
        scenario.call(ws)
    except OSError as e:
        return e
    return None


@dataclass(frozen=True)
class CleanRun:
    before: dict[str, bytes | None]
    loaded_before: object
    after: dict[str, bytes | None]
    loaded_after: object
    calls: tuple[Call, ...]


def _clean_run(scenario: Scenario, base: Path, monkeypatch: pytest.MonkeyPatch) -> CleanRun:
    ws = _workspace(base)
    scenario.setup(ws)
    before, loaded_before = snapshot(ws.root), _loaded(ws, scenario.target)
    with monkeypatch.context() as m:
        faults = _inject(m, _never)
        scenario.call(ws)
    return CleanRun(before, loaded_before, snapshot(ws.root), _loaded(ws, scenario.target), tuple(faults.calls))


@pytest.mark.parametrize('name', sorted(SCENARIOS))
def test_a_fault_at_any_disk_change_leaves_the_tree_as_the_call_found_it(
    name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    scenario = SCENARIOS[name]
    clean = _clean_run(scenario, tmp_path / 'clean', monkeypatch)
    assert clean.after != clean.before
    assert not _hidden(clean.after)
    for n, (seam, found) in enumerate(clean.calls):
        where = f'fault at call {n}: {seam} {[p.name for p in found]}'
        ws = _workspace(tmp_path / f'fault{n}')
        scenario.setup(ws)
        with monkeypatch.context() as m:
            _inject(m, _at(n))
            error = _outcome(scenario, ws)
        files = snapshot(ws.root)
        if error is None:  # the fault hit the clean-up of a hidden file after every change was in
            assert seam == '_delete', where
            assert _visible(files) == clean.after, where
            assert len(_hidden(files)) == 1, where
            assert _loaded(ws, scenario.target) == clean.loaded_after, where
        else:
            assert error.strerror == INJECTED, where
            assert not isinstance(error, PartialChangeError), where
            assert files == clean.before, where
            assert _loaded(ws, scenario.target) == clean.loaded_before, where


def test_every_seam_kind_is_reached(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The scenarios between them fail every kind of disk change: new file, rename, delete, folder made."""
    kinds: set[str] = set()
    for name, scenario in SCENARIOS.items():
        kinds |= {seam for seam, _ in _clean_run(scenario, tmp_path / name, monkeypatch).calls}
    assert kinds == {'_new_file', '_rename', '_delete', '_make_folder'}


def _profile_folder(ws: Workspace) -> Path:
    return ws.root / 'pad' / 'profile_Work'


def _kept(message: str, ws: Workspace, name: str) -> Path:
    """The hidden file the message says holds the old content of ``name``."""
    found = re.search(rf'its old content is in (pad/profile_Work/\.{re.escape(name)}\.[^ )]+\.tmp)', message)
    assert found is not None, message
    return ws.root / found[1]


def test_clear_key_whose_undo_fails_names_what_it_left(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The move of key1-release.txt fails, then putting config.txt back fails: config.txt stays new (the old one is
    kept), the key's files are back, and the load reports them as not loaded, so nothing is lost without a word."""
    ws = _workspace(tmp_path / 'w')
    _work(ws)
    folder = _profile_folder(ws)
    before = snapshot(folder)
    with monkeypatch.context() as m:
        _inject(m, _either(_from('_rename', 'key1-release.txt'), _nth('_rename', 'config.txt', 2)))
        with pytest.raises(PartialChangeError) as caught:
            tree_tools.clear_key(ws, 'Work', 1, PRO)
    message = str(caught.value)
    assert message.startswith(f'Deleting pad/profile_Work/key1-release.txt failed ({INJECTED}')
    assert 'Left in the tree: pad/profile_Work/config.txt has the new content' in message
    assert _kept(message, ws, 'config.txt').read_bytes() == before['config.txt']
    after = snapshot(folder)
    assert {p: v for p, v in _visible(after).items() if p != 'config.txt'} == {
        p: v for p, v in before.items() if p != 'config.txt'
    }
    report = profile_store.load_tree(str(ws.root / 'pad'), is_dir_for_dp24=True).report
    assert {s.path for s in report.skipped if s.reason is SkipReason.KEY_NOT_LOADED} == {
        f'profile_Work/key1{part}' for part in ('.txt', '.dsb', '-release.txt', '-release.dsb')
    }


def test_clear_key_of_a_read_only_key_file_leaves_no_hidden_file(tmp_path: Path) -> None:
    """Windows refuses to delete a read-only file: the moved-aside key file must still go."""
    ws = _workspace(tmp_path / 'w')
    _work(ws)
    folder = _profile_folder(ws)
    (folder / 'key1.txt').chmod(stat.S_IREAD)
    tree_tools.clear_key(ws, 'Work', 1, PRO)
    assert _hidden(snapshot(folder)) == {}
    assert 'key1.txt' not in snapshot(folder)


@pytest.mark.skipif(sys.platform == 'win32', reason='Windows has no owner-only file mode')
def test_an_undone_write_gives_the_file_back_with_its_mode(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ws = _workspace(tmp_path / 'w')
    _work(ws)
    key_file = _profile_folder(ws) / 'key1.txt'
    key_file.chmod(0o600)
    with monkeypatch.context() as m:
        _inject(m, _nth('_rename', 'config.txt', 1))
        with pytest.raises(OSError, match=INJECTED):
            SCENARIOS['write_key_change'].call(ws)
    assert stat.S_IMODE(key_file.stat().st_mode) == 0o600


def test_write_key_whose_undo_fails_names_what_it_left(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """config.txt cannot be written and key1.txt cannot be put back: the load reads the new script with the old
    label, and the old script is in the file the message names."""
    ws = _workspace(tmp_path / 'w')
    _work(ws)
    before = snapshot(_profile_folder(ws))
    with monkeypatch.context() as m:
        _inject(m, _either(_nth('_rename', 'config.txt', 1), _nth('_rename', 'key1.txt', 2)))
        with pytest.raises(PartialChangeError) as caught:
            tree_tools.write_key(ws, 'Work', 1, KeyEdit('CTRL x', name='Cut'), PRO)
    message = str(caught.value)
    assert message.startswith(f'Writing pad/profile_Work/config.txt failed ({INJECTED}')
    assert 'Left in the tree: pad/profile_Work/key1.txt has the new content' in message
    assert 'key1.dsb' not in message
    assert _kept(message, ws, 'key1.txt').read_bytes() == before['key1.txt']
    (key1,) = [k for k in tree_tools.read_profile(ws, 'Work', PRO)['keys'] if k['number'] == 1]
    assert (key1['name'], key1['script']) == ('Copy', 'CTRL x')


def test_a_new_key_whose_undo_fails_is_reported_not_lost(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ws = _workspace(tmp_path / 'w')
    _work(ws)
    with monkeypatch.context() as m:
        _inject(m, _either(_nth('_rename', 'config.txt', 1), _nth('_delete', 'key3.txt', 1)))
        with pytest.raises(PartialChangeError, match=r'Left in the tree: pad/profile_Work/key3\.txt is a new file \('):
            tree_tools.write_key(ws, 'Work', 3, KeyEdit('ENTER', name='New'), PRO)
    report = profile_store.load_tree(str(ws.root / 'pad'), is_dir_for_dp24=True).report
    assert SkippedPath('profile_Work/key3.txt', SkipReason.KEY_NOT_LOADED) in report.skipped
    assert [s.path for s in report.skipped] == ['profile_Work/key3.txt']


def test_create_profile_whose_undo_fails_leaves_an_unlisted_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ws = _workspace(tmp_path / 'w')
    _work(ws)
    info = (ws.root / 'pad' / 'profile_info.txt').read_bytes()
    with monkeypatch.context() as m:
        _inject(m, _either(_nth('_rename', 'profile_info.txt', 1), _nth('_delete_folder', 'profile_Home', 1)))
        with pytest.raises(PartialChangeError, match=r'Left in the tree: pad/profile_Home is a new folder \('):
            tree_tools.create_profile(ws, 'Home', PRO)
    assert (ws.root / 'pad' / 'profile_info.txt').read_bytes() == info
    assert not (ws.root / 'pad' / 'profile_Home' / 'config.txt').exists()
    report = profile_store.load_tree(str(ws.root / 'pad'), is_dir_for_dp24=True).report
    assert report.skipped == (SkippedPath('profile_Home', SkipReason.UNLISTED_PROFILE),)


def test_a_file_is_on_disk_before_it_is_renamed_onto_its_target(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each file is flushed (fsync) before the rename, so a crash leaves the old file or the new one, whole."""
    ws = _workspace(tmp_path / 'w')
    _work(ws)
    before = snapshot(ws.root)

    def no_disk(fd: int) -> None:
        raise OSError(errno.EIO, INJECTED)

    with monkeypatch.context() as m:
        m.setattr(os, 'fsync', no_disk)
        error = _outcome(SCENARIOS['write_profile_config'], ws)
    assert error is not None
    assert error.strerror == INJECTED
    assert snapshot(ws.root) == before


def test_a_refused_path_stops_the_call_before_any_change(tmp_path: Path) -> None:
    """Every path is checked before the first change: a profile folder made into a link to a drive-named folder
    inside the root refuses the whole key write, so not even the key files are written."""
    ws = _workspace(tmp_path / 'w')
    _work(ws)
    folder = _profile_folder(ws)
    drive = ws.root / 'DP24_ABCD'
    drive.mkdir()
    config = folder / 'config.txt'
    target = drive / 'config.txt'
    target.write_bytes(config.read_bytes())
    config.unlink()
    try:
        config.symlink_to(target)
    except OSError:
        pytest.skip('this account cannot make symlinks')
    before = snapshot(ws.root)
    with pytest.raises(tree_tools.RefusedError, match='looks like a mounted duckyPad drive'):
        tree_tools.write_key(ws, 'Work', 3, KeyEdit('ENTER', name='New'), PRO)
    assert snapshot(ws.root) == before
