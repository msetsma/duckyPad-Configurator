"""B4, B114: Save over a profile folder that a stopped Save left, after a Connect and another edit.

The load does not list such a folder, so the sync protects its files. The
firmware runs every ``key<N>.dsb`` in a listed profile, so Save asks about the
key files the model does not write. The first Save is the real plan, cut
short; the second is a push (Deploy) through the real ``save_flow.save_click`` over
the port fakes: a plain Save refuses such a folder (dpc-lrz).
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

import pytest
from app_state_support import make_session
from save_fakes import RecordingGui, make_save_run

from dpconfig.adapters import profile_store, sync_exec, sync_scan
from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.domain.sync_plan import op_rel_path
from dpconfig.service_layer import load_notice, save_flow, stale_key_files
from dpconfig.service_layer.save_flow import SaveSteps


Tree = Mapping[str, bytes]
INFO = 'profile_info.txt'


def _profile(name: str, keys: int) -> dict[str, bytes]:
    files = {f'profile_{name}/config.txt': b''.join(b'z%d K\n' % n for n in range(1, keys + 1))}
    for n in range(1, keys + 1):
        files |= {f'profile_{name}/key{n}.txt': b'STRING x', f'profile_{name}/key{n}.dsb': b'\xff%d' % n}
    return files


@dataclass(frozen=True)
class StoppedSave:
    """``old`` on the device, ``new`` written until the op on path ``stop``, then the edit ``then``."""

    old: Tree
    new: Tree
    stop: str
    then: Tree
    abandoned: str


_A = _profile('A', 1)
CASES = {
    'recreated_profile': StoppedSave(
        old={INFO: b'1 A\n', **_A},
        new={INFO: b'1 A\n2 N1\n3 N2\n', **_A, **_profile('N1', 2), **_profile('N2', 1)},
        stop='profile_N2/key1.dsb',
        then={INFO: b'1 A\n2 N1\n', **_A, **_profile('N1', 1)},
        abandoned='profile_N1',
    ),
    'renamed_back': StoppedSave(
        old={INFO: b'1 A\n2 Two\n', **_A, **_profile('Two', 2)},
        new={INFO: b'1 A\n2 New\n', **_A, **_profile('New', 2)},
        stop='profile_Two',
        then={INFO: b'1 A\n2 Two\n', **_A, **_profile('Two', 1)},
        abandoned='profile_Two',
    ),
    'renamed_again': StoppedSave(
        old={INFO: b'1 A\n2 Two\n', **_A, **_profile('Two', 2)},
        new={INFO: b'1 A\n2 New\n', **_A, **_profile('New', 2)},
        stop=INFO,
        then={INFO: b'1 A\n2 New\n', **_A, **_profile('New', 1)},
        abandoned='profile_New',
    ),
}


@dataclass(frozen=True)
class AnsweringGui(RecordingGui):
    """Answers the old-key-files question with ``delete`` and every other question with Yes."""

    delete: bool = True
    questions: list[str] = field(default_factory=list)

    def askyesno_warning(self, title: str, message: str, *, buttons: object = None) -> bool:
        if title != stale_key_files.STALE_TITLE:
            return True
        self.questions.append(message)
        return self.delete


def _write(root: Path, files: Tree) -> Path:
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    return root


def _files(root: Path) -> set[str]:
    return {p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}


@pytest.mark.parametrize('delete', [True, False], ids=['yes', 'no'])
@pytest.mark.parametrize('name', CASES)
def test_abandoned_key_is_asked_about(name: str, delete: bool, tmp_path: Path) -> None:
    case = CASES[name]
    device_root = _write(tmp_path / 'device', case.old)
    first = sync_scan.get_file_sync_ops(str(device_root), str(_write(tmp_path / 'first', case.new)))
    sync_exec.apply_ops_msc(first[: [op_rel_path(op) for op in first].index(case.stop)])
    skipped = load_notice.SkippedOnLoad()
    skipped.loaded(profile_store.load_tree(str(device_root), is_dir_for_dp24=True).report)
    assert case.abandoned in skipped.report.protected_paths

    device = DuckyPadDevice()
    device.connection_type = device.local_dir
    gui = AnsweringGui(delete=delete)
    run = make_save_run(
        tmp_path,
        gui,
        make_session(device=device, root_path=str(device_root), skipped_on_load=skipped),
        steps=SaveSteps(
            save_everything=lambda state, ports, path, dp_obj: bool(_write(Path(path), case.then)),
            backup_dir_name=lambda state, ports: 'second',
        ),
        apply_sync=lambda plan, dp_device, progress: sync_exec.apply_ops_msc(plan.ops),
    )
    save_flow.save_click(run.state, run.ports, run.steps, is_push=True)

    old_key = {f'{case.abandoned}/key2.txt', f'{case.abandoned}/key2.dsb'}
    profile = case.abandoned.removeprefix('profile_')
    assert [f'- Profile {profile}, key 2: old macro (key2.dsb, key2.txt)' in text for text in gui.questions] == [True]
    left = {path for path in _files(device_root) if path.startswith(f'{case.abandoned}/')}
    written = {path for path in case.then if path.startswith(f'{case.abandoned}/')}
    assert left == (written if delete else written | old_key)
