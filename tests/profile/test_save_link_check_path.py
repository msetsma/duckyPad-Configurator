"""dpc-khg (fixed): Save checks for links (B108, B110) on the folder it then writes to.

A Pro's drive can come back at another path (B18, B175), so its check runs on the path that the lookup by label
returns, after the new backup. A local folder and a 2020's HID mirror do not move: their check runs first.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from app_state_support import make_session
from link_support import make_symlink
from save_fakes import GuiStub, SaveRun, make_save_run

from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.domain.duck_objs import dp_profile
from dpconfig.domain.save_scope import SaveScope
from dpconfig.domain.sync_plan import SyncPlan
from dpconfig.service_layer import file_sync, save_flow


LINKED = ('profile_Main',)


@dataclass(frozen=True)
class Trace:
    """Save's link checks, drive lookups, plans and syncs, in order; ``links`` maps a checked path to its answer."""

    links: dict[str, Any] = field(default_factory=dict)
    steps: list[tuple[str, str]] = field(default_factory=list)

    def linked_profiles(self, root: str) -> tuple[str, ...]:
        self.steps.append(('folders', root))
        answer = self.links.get(root, ())
        if isinstance(answer, OSError):
            raise answer
        return answer

    def linked_files(self, root: str, scope: SaveScope) -> tuple[str, ...]:
        del scope
        self.steps.append(('files', root))
        return ()

    def finds(self, path: Path | None) -> Callable[[object], str | None]:
        def msc_drive(info: object) -> str | None:
            del info
            self.steps.append(('lookup', str(path)))
            return None if path is None else str(path)

        return msc_drive

    def plan_sync(self, orig: str, model: str, protected: frozenset[str]) -> SyncPlan:
        self.steps.append(('plan', orig))
        return file_sync.plan_sync(orig, model, protected)

    def apply_sync(self, plan: SyncPlan, device: object, progress: object) -> None:
        del device, progress
        self.steps.append(('sync', str(plan.device_root)))


def _run(tmp_path: Path, gui: GuiStub, trace: Trace, connection: str, root: Path) -> SaveRun:
    profile = dp_profile()
    profile.name = 'Main'
    device = DuckyPadDevice()
    device.device_type = device.dp20 if connection == 'hidmsg' else device.dp24
    device.connection_type = getattr(device, connection)
    device.info_dict = {'hid_path': b'x'}
    return make_save_run(
        tmp_path,
        gui,
        make_session(device=device, profiles=[profile], root_path=str(root)),
        linked_profiles=trace.linked_profiles,
        linked_files=trace.linked_files,
        plan_sync=trace.plan_sync,
        apply_sync=trace.apply_sync,
    )


@pytest.fixture
def old(tmp_path: Path) -> Path:
    return tmp_path / 'old_letter'


@pytest.fixture
def new(tmp_path: Path) -> Path:
    folder = tmp_path / 'new_letter'
    folder.mkdir()
    return folder


@pytest.mark.parametrize(
    'old_answer',
    [OSError(22, 'The parameter is incorrect'), LINKED, ()],
    ids=['old path fails', 'another drive with a link', 'old path gone'],
)
def test_a_moved_pro_is_checked_at_its_new_path_only(tmp_path: Path, old: Path, new: Path, old_answer: object) -> None:
    gui, trace = GuiStub(), Trace(links={str(old): old_answer})
    _run(tmp_path, gui, trace, 'usbmsc', old).with_deps(msc_drive=trace.finds(new)).save_click()
    drive = str(new)
    expected = ['lookup', 'folders', 'files', 'plan', 'lookup', 'sync']
    assert trace.steps == [(step, drive) for step in expected]
    assert gui.errors == []
    assert gui.events[-1] == 'Done!'


def test_a_link_on_the_drive_the_lookup_finds_refuses(tmp_path: Path, old: Path, new: Path) -> None:
    gui, trace = GuiStub(), Trace(links={str(new): LINKED})
    _run(tmp_path, gui, trace, 'usbmsc', old).with_deps(msc_drive=trace.finds(new)).save_click()
    text = save_flow.linked_profiles_text(LINKED, 'duckyPad')
    assert gui.errors == [text]
    assert 'Nothing was written to the duckyPad.' in text
    assert gui.events[-1] == 'Save cancelled'
    assert [step for step, _ in trace.steps] == ['lookup', 'folders', 'files']
    assert list(new.iterdir()) == []


def test_a_real_linked_file_on_the_moved_drive_refuses(tmp_path: Path, old: Path, new: Path) -> None:
    outside = tmp_path / 'mine.txt'
    outside.write_bytes(b'mine')
    make_symlink(new / 'profile_info.txt', outside)
    gui, trace = GuiStub(), Trace()
    run = make_save_run(tmp_path, gui, _run(tmp_path, gui, trace, 'usbmsc', old).state)
    run.with_deps(msc_drive=trace.finds(new), apply_sync=file_sync.apply_sync).save_click()
    assert gui.errors == [save_flow.linked_profiles_text((), 'duckyPad', ('profile_info.txt',))]
    assert outside.read_bytes() == b'mine'


def test_a_found_drive_that_cannot_be_checked_refuses(tmp_path: Path, old: Path, new: Path) -> None:
    gui, trace = GuiStub(), Trace(links={str(new): PermissionError(13, 'Access is denied')})
    _run(tmp_path, gui, trace, 'usbmsc', old).with_deps(msc_drive=trace.finds(new)).save_click()
    assert len(gui.errors) == 1
    assert 'Access is denied' in gui.errors[0]
    assert 'Nothing was written to the duckyPad.' in gui.errors[0]
    assert gui.events[-1] == 'Save cancelled'
    assert [step for step, _ in trace.steps] == ['lookup', 'folders']


def test_a_pro_that_is_gone_is_not_checked(tmp_path: Path, old: Path) -> None:
    gui, trace = GuiStub(), Trace()
    _run(tmp_path, gui, trace, 'usbmsc', old).with_deps(msc_drive=trace.finds(None)).save_click()
    assert gui.errors == [save_flow.DRIVE_TIMEOUT_TEXT]
    assert [step for step, _ in trace.steps] == ['lookup']


@pytest.mark.parametrize('connection', ['hidmsg', 'local_dir'])
def test_a_folder_that_does_not_move_is_checked_once_and_first(tmp_path: Path, new: Path, connection: str) -> None:
    gui, trace = GuiStub(), Trace()
    run = _run(tmp_path, gui, trace, connection, new)
    run.save_click()
    assert trace.steps == [(step, str(new)) for step in ('folders', 'files', 'plan', 'sync')]
    trace.links[str(new)] = LINKED
    backups = sorted((tmp_path / 'backups').iterdir())
    run.save_click()
    assert gui.errors == [save_flow.linked_profiles_text(LINKED, 'folder' if connection == 'local_dir' else 'duckyPad')]
    assert sorted((tmp_path / 'backups').iterdir()) == backups
