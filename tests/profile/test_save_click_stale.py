"""B4 in the GUI's Save: ask before keeping old key files that a reassigned key would pick up.

The device holds ``key3-release.*`` for a key 3 with no ``z3`` line, so the
load skips and protects them. The user then assigns key 3 (no release script).
The real ``save_click`` and its helpers are lifted out of
``src/duckypad_config.py`` (``gui_glue_extract``); ``plan_sync`` plans for real
and the stubbed ``apply_sync`` runs the plan as a file copy on the tree in
``tmp_path`` for every connection type. Nothing talks to a device.
"""

from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest
from gui_glue_extract import load_save_click_module, make_app_state, set_globals, skipped_global

import device_backup
import file_sync
import load_notice
import profile_delete_confirm
import profile_store
import stale_key_files
import sync_exec
from hid_common import dp_type


KEY = b'STRING hi\n'
DSB = b'\xff\x02\x00\x0b'
CONNECTIONS = ['usbmsc', 'hidmsg', 'local_dir']
BACKING_UP = f'status:{device_backup.BACKUP_STATUS}'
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
class StaleGui:
    """Dialogs, status line, sync and device calls, in order; ``answers`` maps a dialog title to its reply."""

    answers: dict[str, bool]
    calls: list[str] = field(default_factory=list)
    questions: list[tuple[str, str]] = field(default_factory=list)
    mirrored: list[frozenset[str]] = field(default_factory=list)

    WARNING = 'warning'
    NO = 'no'

    def askyesno(self, title: str, message: str, *, icon: str, default: str) -> bool:
        # A warning, and No as the default button: Enter must not delete anything.
        assert (icon, default) == (self.WARNING, self.NO)
        self.calls.append(f'ask:{title}')
        self.questions.append((title, message))
        return self.answers[title]

    def showwarning(self, title: str, message: str) -> None:
        del message
        self.calls.append(f'warning:{title}')

    def showerror(self, title: str, message: str) -> None:
        del title
        self.calls.append(f'error:{message}')

    def showinfo(self, title: str, message: str) -> None:
        del title
        self.calls.append(f'info:{message}')

    def set(self, text: str) -> None:
        self.calls.append(f'status:{text}')

    def update(self) -> None:
        return

    def apply_sync(self, plan: file_sync.SyncPlan, device: object, progress: object) -> None:
        del device, progress
        # The device copy is complete, stale files included, before the first device write.
        backup = Path(device_backup.device_backup_path(plan.model_root))
        assert {p.relative_to(backup).as_posix() for p in backup.rglob('*') if p.is_file()} >= STALE
        sync_exec.apply_ops_msc(plan.ops)
        self.calls.append('sync')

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


def _prepare(tmp_path: Path, gui: StaleGui, connection: str, model: dict[str, bytes]) -> ModuleType:
    device_root = tmp_path / 'device'
    _write(device_root, DEVICE_TREE)
    device = dp_type()
    device.connection_type = getattr(device, connection)
    device.info_dict = {'hid_path': b'x'}
    names = iter(['b1', 'b2', 'b3'])

    def save_everything(path: str, dp_obj: object) -> bool:
        del dp_obj
        _write(Path(path), model)
        return True

    glue = load_save_click_module(tmp_path)
    set_globals(
        glue,
        messagebox=gui,
        root=gui,
        dp_root_folder_display=gui,
        file_sync=SimpleNamespace(
            plan_sync=file_sync.plan_sync, apply_sync=gui.apply_sync, refresh_hid_mirror=gui.refresh_hid_mirror
        ),
        hid_op=SimpleNamespace(eject_drive=lambda path: None, duckypad_hid_sw_reset=lambda info: None),
        APP_STATE=make_app_state(device=device, root_path=str(device_root), skipped_on_load=_load(device_root)),
        backup_path=str(tmp_path / 'backups'),
        hid_dump_path=str(tmp_path / 'hid_dump'),
        make_backup_dir_name=lambda: next(names),
        save_everything=save_everything,
        show_device_progress=None,
        put_duckypad_in_msc_mode_and_get_drive_path=lambda info: None,
    )
    return glue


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
    # Deleted files are no longer protected, and the HID mirror does not get them back.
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
    # A new load forgets the answer. (After this Save the card has z3, so a real load
    # would read the files as key 3's release script; put the old config.txt back.)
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
