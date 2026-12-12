"""B4 in the GUI's Save: ask before keeping old key files that a reassigned key would pick up.

The device holds ``key3-release.*`` for a key 3 with no ``z3`` line, so the
load skips and protects them. The user then assigns key 3 (no release script).
The real ``save_flow.save_click`` and its helpers run over the port fakes in
``save_fakes`` (step 7.7); ``plan_sync`` plans for real
and the stubbed ``apply_sync`` runs the plan as a file copy on the tree in
``tmp_path`` for every connection type. Nothing talks to a device.
"""

from dataclasses import dataclass, field
from pathlib import Path

import pytest
from app_state_support import make_session
from save_fakes import RecordingGui, SaveRun, make_save_run

from dpconfig.adapters import device_backup, profile_store, sync_exec
from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.domain.sync_plan import SyncPlan
from dpconfig.service_layer import (
    file_sync,
    load_notice,
    profile_delete_confirm,
    save_changes,
    save_flow,
    stale_key_files,
)
from dpconfig.service_layer.save_flow import SaveSteps
from dpconfig.service_layer.session import Session
from dpconfig.service_layer.ui_ports import SavePorts


KEY = b'STRING hi\n'
DSB = b'\xff\x02\x00\x0b'
CONNECTIONS = ['usbmsc', 'hidmsg', 'local_dir']
BACKING_UP = f'status:{save_flow.BACKUP_STATUS}'
PREVIEW = 'preview'
STALE = frozenset({'profile_A/key3-release.txt', 'profile_A/key3-release.dsb'})
DEVICE_TREE = {
    'profile_info.txt': b'1 A\n',
    'profile_A/config.txt': b'z1 One\n',
    'profile_A/key1.txt': KEY,
    'profile_A/key1.dsb': DSB,
    'profile_A/key3-release.txt': KEY,
    'profile_A/key3-release.dsb': DSB,
}
MODEL_TREE = {
    'profile_info.txt': b'1 A\n',
    'profile_A/config.txt': b'z1 One\nz3 Three\n',
    'profile_A/key1.txt': KEY,
    'profile_A/key1.dsb': DSB,
    'profile_A/key3.txt': KEY,
    'profile_A/key3.dsb': DSB,
}


@dataclass(frozen=True)
class StaleGui(RecordingGui):
    """Dialogs, status line, sync and device calls, in order; ``answers`` maps a dialog title to its reply."""

    answers: dict[str, bool] = field(default_factory=dict)
    questions: list[tuple[str, str]] = field(default_factory=list)
    mirrored: list[frozenset[str]] = field(default_factory=list)
    previews: list[save_changes.SaveChanges] = field(default_factory=list)
    applied: list[save_changes.SaveChanges] = field(default_factory=list)

    def askyesno_warning(self, title: str, message: str, *, buttons: object = None) -> bool:
        self.calls.append(f'ask:{title}')
        self.questions.append((title, message))
        return self.answers[title]

    def showwarning(self, title: str | None = None, message: str | None = None, *, buttons: object = None) -> None:
        del message
        self.calls.append(f'warning:{title}')

    def apply_sync(self, plan: SyncPlan, device: object, progress: object) -> None:
        del device, progress
        backup = Path(device_backup.device_backup_path(plan.model_root))
        assert {p.relative_to(backup).as_posix() for p in backup.rglob('*') if p.is_file()} >= STALE
        self.applied.append(save_changes.save_changes(plan))
        sync_exec.apply_ops_msc(plan.ops)
        self.calls.append('sync')

    def preview(self, changes: save_changes.SaveChanges) -> bool:
        """F21: the Save preview, answered by ``answers[PREVIEW]``."""
        self.calls.append(PREVIEW)
        self.previews.append(changes)
        return self.answers[PREVIEW]

    def refresh_hid_mirror(self, mirror: str, backup: str, protected: frozenset[str]) -> None:
        del mirror, backup
        self.mirrored.append(protected)


def _write(root: Path, files: dict[str, bytes]) -> None:
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)


def _files(root: Path) -> set[str]:
    return {p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}


def _load(device_root: Path) -> load_notice.SkippedOnLoad:
    skipped = load_notice.SkippedOnLoad()
    skipped.loaded(profile_store.load_tree(str(device_root), is_dir_for_dp24=True).report)
    return skipped


def _prepare(
    tmp_path: Path, gui: StaleGui, connection: str, model: dict[str, bytes], *, preview: bool = False
) -> SaveRun:
    device_root = tmp_path / 'device'
    _write(device_root, DEVICE_TREE)
    device = DuckyPadDevice()
    device.connection_type = getattr(device, connection)
    device.info_dict = {'hid_path': b'x'}
    names = iter(['b1', 'b2', 'b3'])

    def save_everything(state: Session, ports: SavePorts, path: str, dp_obj: object) -> bool:
        del state, ports, dp_obj
        _write(Path(path), model)
        return True

    return make_save_run(
        tmp_path,
        gui,
        make_session(device=device, root_path=str(device_root), skipped_on_load=_load(device_root)),
        steps=SaveSteps(save_everything=save_everything, backup_dir_name=lambda state, ports: next(names)),
        apply_sync=gui.apply_sync,
        refresh_hid_mirror=gui.refresh_hid_mirror,
        eject=lambda path: None,
        sw_reset=lambda info: None,
        preview=gui.preview if preview else None,
    )


def skipped_global(run: SaveRun) -> load_notice.SkippedOnLoad:
    """``state.skipped_on_load`` (changed in place by Save)."""
    return run.state.skipped_on_load


def _without_notice(calls: list[str]) -> list[str]:
    return [c for c in calls if c != f'warning:{load_notice.NOTICE_TITLE}']


def _stale_asks(gui: StaleGui) -> int:
    return gui.calls.count(f'ask:{stale_key_files.STALE_TITLE}')


def test_load_protects_the_old_release_files(tmp_path: Path) -> None:
    _write(tmp_path, DEVICE_TREE)
    assert _load(tmp_path).report.protected_paths == STALE


@pytest.mark.parametrize('connection', CONNECTIONS)
def test_yes_deletes_the_old_files_after_the_device_backup(tmp_path: Path, connection: str) -> None:
    gui = StaleGui(answers={stale_key_files.STALE_TITLE: True})
    glue = _prepare(tmp_path, gui, connection, MODEL_TREE)
    glue.save_click()
    ask = f'ask:{stale_key_files.STALE_TITLE}'
    assert gui.calls[gui.calls.index(ask) :][:3] == [ask, BACKING_UP, 'sync']
    assert gui.calls[-1] == 'status:Done!'
    _, text = gui.questions[0]
    target = 'folder' if connection == 'local_dir' else 'duckyPad'
    stale = stale_key_files.find_stale(
        STALE, str(tmp_path / 'backups' / 'b1_device_before_save'), str(tmp_path / 'backups' / 'b1')
    )
    assert text == stale_key_files.stale_question_text(stale, target)
    assert _files(tmp_path / 'device') == set(MODEL_TREE)
    assert _files(tmp_path / 'backups' / 'b1_device_before_save') >= STALE
    assert skipped_global(glue).report.protected_paths == frozenset()
    assert gui.mirrored == ([frozenset()] if connection == 'hidmsg' else [])


@pytest.mark.parametrize('connection', CONNECTIONS)
def test_no_keeps_the_files_and_does_not_ask_again_until_the_next_load(tmp_path: Path, connection: str) -> None:
    gui = StaleGui(answers={stale_key_files.STALE_TITLE: False})
    glue = _prepare(tmp_path, gui, connection, MODEL_TREE)
    glue.save_click()
    glue.save_click()
    assert _stale_asks(gui) == 1
    assert gui.calls.count('sync') == 2
    assert _files(tmp_path / 'device') >= STALE
    assert gui.mirrored == ([STALE, STALE] if connection == 'hidmsg' else [])
    _write(tmp_path / 'device', {'profile_A/config.txt': DEVICE_TREE['profile_A/config.txt']})
    skipped_global(glue).loaded(profile_store.load_tree(str(tmp_path / 'device'), is_dir_for_dp24=True).report)
    glue.save_click()
    assert _stale_asks(gui) == 2


def test_no_prompt_when_no_key_is_reassigned(tmp_path: Path) -> None:
    gui = StaleGui(answers={})
    model = {k: v for k, v in MODEL_TREE.items() if 'key3' not in k}
    model['profile_A/config.txt'] = b'z1 One\n'
    glue = _prepare(tmp_path, gui, 'usbmsc', model)
    glue.save_click()
    assert not [c for c in gui.calls if c.startswith('ask:')]
    assert _files(tmp_path / 'device') >= STALE


def test_no_prompt_when_the_model_writes_the_release_files(tmp_path: Path) -> None:
    gui = StaleGui(answers={})
    model = {**MODEL_TREE, 'profile_A/key3-release.txt': b'STRING new\n', 'profile_A/key3-release.dsb': DSB}
    glue = _prepare(tmp_path, gui, 'usbmsc', model)
    glue.save_click()
    assert not [c for c in gui.calls if c.startswith('ask:')]
    assert (tmp_path / 'device' / 'profile_A' / 'key3-release.txt').read_bytes() == b'STRING new\n'
    assert skipped_global(glue).report.protected_paths == frozenset()


def test_profile_delete_no_cancels_before_the_stale_question(tmp_path: Path) -> None:
    gui = StaleGui(answers={profile_delete_confirm.CONFIRM_TITLE: False, stale_key_files.STALE_TITLE: True})
    glue = _prepare(tmp_path, gui, 'usbmsc', MODEL_TREE)
    _write(tmp_path / 'device', {'profile_Gone/key1.txt': KEY})
    glue.save_click()
    assert _without_notice(gui.calls) == [f'ask:{profile_delete_confirm.CONFIRM_TITLE}', 'status:Save cancelled']
    assert _files(tmp_path / 'device') >= STALE
    assert skipped_global(glue).kept == frozenset()


def test_both_questions_come_before_any_device_write(tmp_path: Path) -> None:
    gui = StaleGui(answers={profile_delete_confirm.CONFIRM_TITLE: True, stale_key_files.STALE_TITLE: True})
    glue = _prepare(tmp_path, gui, 'usbmsc', MODEL_TREE)
    _write(tmp_path / 'device', {'profile_Gone/key1.txt': KEY})
    glue.save_click()
    assert _without_notice(gui.calls)[:4] == [
        f'ask:{profile_delete_confirm.CONFIRM_TITLE}',
        f'ask:{stale_key_files.STALE_TITLE}',
        BACKING_UP,
        'sync',
    ]
    assert _files(tmp_path / 'device') == set(MODEL_TREE)


def _tree(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob('*') if p.is_file()}


def test_the_preview_comes_after_both_questions_and_sees_the_plan_save_applies(tmp_path: Path) -> None:
    """F21: the preview gets ``save_changes`` of the plan made again after the stale-key Yes, before any write."""
    answers = {profile_delete_confirm.CONFIRM_TITLE: True, stale_key_files.STALE_TITLE: True, PREVIEW: True}
    gui = StaleGui(answers=answers)
    glue = _prepare(tmp_path, gui, 'usbmsc', MODEL_TREE, preview=True)

    def plan_sync(device_root: str, model_root: str, protected: frozenset[str]) -> SyncPlan:
        gui.calls.append('plan')
        return file_sync.plan_sync(device_root, model_root, protected)

    glue = glue.with_deps(plan_sync=plan_sync)
    _write(tmp_path / 'device', {'profile_Gone/key1.txt': KEY})
    glue.save_click()
    assert _without_notice(gui.calls)[:7] == [
        'plan',
        f'ask:{profile_delete_confirm.CONFIRM_TITLE}',
        f'ask:{stale_key_files.STALE_TITLE}',
        'plan',
        PREVIEW,
        BACKING_UP,
        'sync',
    ]
    assert gui.previews == gui.applied
    assert gui.previews == [save_changes.SaveChanges(added=(), changed=('A',), removed=('Gone',), other=False)]
    assert _files(tmp_path / 'device') == set(MODEL_TREE)


@pytest.mark.parametrize('connection', CONNECTIONS)
def test_a_preview_no_writes_nothing_and_backs_up_nothing(tmp_path: Path, connection: str) -> None:
    """F21: Cancel at the preview leaves the target as it was, with no device backup, sync, eject or reboot."""
    answers = {stale_key_files.STALE_TITLE: True, PREVIEW: False}
    gui = StaleGui(answers=answers)
    glue = _prepare(tmp_path, gui, connection, MODEL_TREE, preview=True)
    device = tmp_path / 'device'
    before = _tree(device)
    unsaved = glue.state.has_unsaved_changes()
    glue.save_click()
    assert _without_notice(gui.calls) == [f'ask:{stale_key_files.STALE_TITLE}', PREVIEW, 'status:Save cancelled']
    assert _tree(device) == before
    assert sorted(p.name for p in (tmp_path / 'backups').iterdir()) == ['b1']
    assert gui.mirrored == []
    assert glue.state.has_unsaved_changes() == unsaved


@pytest.mark.parametrize('connection', CONNECTIONS)
def test_an_accepting_preview_changes_no_question_and_no_write(tmp_path: Path, connection: str) -> None:
    """F21: with a preview that accepts, Save asks and writes as it does with none, the preview aside."""
    answers = {profile_delete_confirm.CONFIRM_TITLE: True, stale_key_files.STALE_TITLE: True, PREVIEW: True}
    runs = []
    for preview in (False, True):
        root = tmp_path / str(preview)
        gui = StaleGui(answers=answers)
        glue = _prepare(root, gui, connection, MODEL_TREE, preview=preview)
        _write(root / 'device', {'profile_Gone/key1.txt': KEY})
        glue.save_click()
        runs.append(([c for c in gui.calls if c != PREVIEW], gui.questions, _tree(root / 'device'), gui.mirrored))
    assert runs[0] == runs[1]
