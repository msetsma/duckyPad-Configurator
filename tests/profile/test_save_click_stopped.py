"""B148 and B152: a Save that stops part way, then another edit and a second Save without a Connect.

The card holds a ``key3`` without a ``z3`` line, so the load skips and protects it (B4).
The first Save writes a key 3 over it and stops; then the user removes key 3 again.
The real ``save_flow.save_click`` runs over the port fakes, the 2020 over the firmware model.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path

import hid
import pytest
from app_state_support import make_session
from device.fake_hid import FakeHidBus
from device.test_save_abort import SavingFirmware
from save_fakes import RecordingGui, SaveRun, make_save_run
from sync.abort_cases import INFO, read_tree, write_tree

from dpconfig.adapters import profile_store, shared, sync_exec
from dpconfig.adapters.hid_transport import Pacing
from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.domain.domain_errors import DeviceBackupError
from dpconfig.domain.file_op import FileAction
from dpconfig.domain.sync_plan import SyncPlan
from dpconfig.service_layer import file_sync, save_errors
from dpconfig.service_layer.save_flow import SaveSteps


Tree = Mapping[str, bytes]
ORPHANS = {'profile_A/key3.txt': b'STRING the old key 3', 'profile_A/key3.dsb': b'old' * 30}
NEW_KEY = {'profile_A/key3.txt': b'STRING a new key 3', 'profile_A/key3.dsb': b'new' * 30}
WITHOUT_KEY = {INFO: b'1 A\n', 'profile_A/config.txt': b'z1 a\n', 'profile_A/key1.txt': b'STRING a'}
WITH_KEY = {**WITHOUT_KEY, **NEW_KEY, 'profile_A/config.txt': b'z1 a\nz3 c\n'}
ON_CARD = {**WITHOUT_KEY, **ORPHANS}
OPEN_WRITE = 14
NO_WAIT = Pacing(busy_timeout_s=0)


@dataclass(frozen=True)
class Models:
    """The trees the Saves write, one per click; the last one stays."""

    trees: list[Tree]
    names: list[str] = field(default_factory=list)

    def save_everything(self, state: object, ports: object, path: str, dp_obj: object) -> bool:
        del state, ports, dp_obj
        write_tree(Path(path), self.trees[min(len(self.names), len(self.trees)) - 1])
        return True

    def name(self, state: object, ports: object) -> str:
        del state, ports
        self.names.append(f'b{len(self.names)}')
        return self.names[-1]


@dataclass(frozen=True)
class YesGui(RecordingGui):
    """Answers Yes to every question and keeps its text."""

    questions: list[str] = field(default_factory=list)

    def askyesno_warning(self, title: str, message: str, *, buttons: object = None) -> bool:
        del title
        self.questions.append(message)
        return True


def _run(root: Path, connection: str, trees: list[Tree], card: Tree = ON_CARD, **deps: object) -> SaveRun:
    """Saves of ``trees`` to ``root/device`` (the mirror of a 2020), loaded from ``card``."""
    target = write_tree(root / 'device', card)
    device = DuckyPadDevice()
    device.connection_type = getattr(device, connection)
    device.info_dict = SavingFirmware(card).info(b'dp20')
    state = make_session(device=device, root_path=str(target))
    state.skipped_on_load.loaded(profile_store.load_tree(str(target), is_dir_for_dp24=False).report)
    assert state.skipped_on_load.report.protected_paths == card.keys() - WITHOUT_KEY.keys()
    models = Models(trees)
    return make_save_run(
        root,
        YesGui(),
        state,
        steps=SaveSteps(save_everything=models.save_everything, backup_dir_name=models.name),
        hid_dump_path=str(target),
        **{'apply_sync': partial(file_sync.apply_sync, pacing=NO_WAIT), **deps},
    )


def _calls(run: SaveRun) -> list[str]:
    assert isinstance(run.ports.status, RecordingGui)
    return run.ports.status.calls


def _assert_second_save(run: SaveRun, before: Tree, after: Tree) -> None:
    """Nothing of the abandoned key 3 is left, and an old file that was still there stays (B4)."""
    assert _calls(run)[-1] == 'status:Done!'
    assert {path: content for path, content in after.items() if path not in ORPHANS} == WITHOUT_KEY
    for path, old in ORPHANS.items():
        if before[path] == old:
            assert after[path] == old
        else:
            # A truncated file whose answer was lost may stay; it holds no macro.
            assert after.get(path, b'') == b''


@pytest.fixture
def hid_bus(monkeypatch: pytest.MonkeyPatch) -> FakeHidBus:
    bus = FakeHidBus()
    monkeypatch.setattr(hid, 'enumerate', bus.enumerate)
    monkeypatch.setattr(hid, 'device', bus.device)
    return bus


def _hid_run(hid_bus: FakeHidBus, root: Path, trees: list[Tree]) -> tuple[SaveRun, SavingFirmware]:
    fw = SavingFirmware(ON_CARD)
    hid_bus.interfaces.clear()
    hid_bus.add_device(b'dp20', fw)
    hid_bus.transcript.clear()
    return _run(root, 'hidmsg', trees, refresh_hid_mirror=_refresh), fw


def _refresh(mirror: str, backup: str, protected: frozenset[str]) -> None:
    file_sync.refresh_hid_mirror(mirror, backup, protected, delete_path=shared.delete_path)


def _is_whole(files: Tree) -> bool:
    """Only content that was on the card or in a model, never a placeholder of the mirror."""
    known = {*ON_CARD.values(), *WITH_KEY.values(), b''}
    return set(files.values()) <= known


def _stop(run: SaveRun, fw: SavingFirmware, budget: int, *, is_last_run: bool) -> bool:
    """One Save that stops at request ``budget``; False when it needed fewer."""
    fw.handled, fw.budget, fw.is_last_run = 0, budget, is_last_run
    run.save_click()
    fw.budget = None
    if _calls(run)[-1] == 'status:Done!':
        return False
    assert save_errors.KEEP_EDITS_TEXT in _calls(run)[-1]
    return True


@pytest.mark.parametrize('is_last_run', [False, True], ids=['not_run', 'answer_lost'])
@pytest.mark.parametrize('restarted', [False, True], ids=['same_run', 'restarted'])
def test_key_of_a_stopped_2020_save_is_removed(
    hid_bus: FakeHidBus, tmp_path: Path, is_last_run: bool, restarted: bool
) -> None:
    for budget in range(100):
        run, fw = _hid_run(hid_bus, tmp_path / str(budget), [WITH_KEY, WITHOUT_KEY])
        if not _stop(run, fw, budget, is_last_run=is_last_run):
            assert budget > 8
            return
        if restarted:
            fw.restart()
        before = dict(fw.sd.files)
        run.save_click()
        _assert_second_save(run, before, dict(fw.sd.files))
        copies = [read_tree(path) for path in (tmp_path / str(budget) / 'backups').iterdir()]
        assert len(copies) == 4
        assert all(_is_whole(files) for files in copies)
        # A third Save, planned against the refreshed mirror, changes nothing and backs up no placeholder.
        run.save_click()
        assert _is_whole(read_tree(tmp_path / str(budget) / 'backups' / 'b2_device_before_save'))
    pytest.fail('the Save never finished')


@pytest.mark.slow  # one stop, at every request, stays in the fast run: the test above
def test_key_of_a_2020_save_stopped_twice_is_removed(hid_bus: FakeHidBus, tmp_path: Path) -> None:
    for first in range(100):
        for second in range(first + 6):
            for is_last_run in (False, True):
                run, fw = _hid_run(
                    hid_bus, tmp_path / f'{first}_{second}_{is_last_run}', [WITH_KEY, WITH_KEY, WITHOUT_KEY]
                )
                if not _stop(run, fw, first, is_last_run=is_last_run):
                    assert first > 8
                    return
                if not _stop(run, fw, second, is_last_run=is_last_run):
                    continue
                before = dict(fw.sd.files)
                run.save_click()
                _assert_second_save(run, before, dict(fw.sd.files))
    pytest.fail('the Save never finished')


def test_old_key_survives_a_busy_or_failing_open(hid_bus: FakeHidBus, tmp_path: Path) -> None:
    """The card answered that it did not open the file, so the user's file may be there and is not released."""
    run, fw = _hid_run(hid_bus, tmp_path, [WITH_KEY, WITHOUT_KEY])
    fw.status_override[OPEN_WRITE] = 1
    run.save_click()
    fw.status_override.clear()
    run.save_click()
    assert _calls(run)[-1] == 'status:Done!'
    assert {path: fw.sd.files[path] for path in ORPHANS} == ORPHANS
    assert run.state.skipped_on_load.report.protected_paths == frozenset(ORPHANS)


class RefusingFirmware(SavingFirmware):
    """Answers ERROR to an open for writing of the file named ``refused``."""

    refused = b''

    def handle(self, packet: Sequence[int]) -> list[int] | None:
        is_refused = packet[2] == OPEN_WRITE and bool(self.refused) and self.refused in bytes(packet)
        self.status_override = {OPEN_WRITE: 1} if is_refused else {}
        return super().handle(packet)


def test_question_about_a_file_that_this_save_cannot_copy(hid_bus: FakeHidBus, tmp_path: Path) -> None:
    """The refused open left a placeholder in the mirror: only the stopped Save's copy holds the old release macro."""
    old = {'profile_A/key3-release.dsb': b'old' * 30}
    with_release = {**WITH_KEY, 'profile_A/key3-release.dsb': b'new' * 30}
    fw = RefusingFirmware({**WITHOUT_KEY, **old})
    hid_bus.add_device(b'dp20', fw)
    run = _run(tmp_path, 'hidmsg', [with_release, WITH_KEY], {**WITHOUT_KEY, **old}, refresh_hid_mirror=_refresh)
    gui = run.ports.status
    assert isinstance(gui, YesGui)
    fw.refused = b'key3-release.dsb'
    run.save_click()
    fw.refused = b''
    assert not gui.questions
    run.save_click()
    assert _calls(run)[-1] == 'status:Done!'
    assert dict(fw.sd.files) == WITH_KEY
    (question,) = gui.questions
    assert 'this Save makes first: profile_A/key3-release.dsb. An earlier Save stopped' in question
    backups = tmp_path / 'backups'
    assert old.items() <= read_tree(backups / 'b0_device_before_save').items()
    assert not old.keys() & read_tree(backups / 'b1_device_before_save').keys()


def _apply_until(plan: SyncPlan, stop: tuple[int, int | None]) -> None:
    """Run the ops before ``stop[0]``, and with ``stop[1]`` that many bytes of the copy there; then the drive is gone."""
    index, size = stop
    sync_exec.apply_ops_msc(plan.ops[:index])
    op = plan.ops[index] if index < len(plan.ops) else None
    if op is not None and size is not None and op.action == FileAction.COPY_FILE:
        data = (Path(op.source_parent) / op.source_path).read_bytes()
        (Path(op.device_parent) / op.device_path).write_bytes(data[:size])
    if op is not None:
        raise OSError('drive gone')


def _stopping(stops: list[tuple[int, int | None]]) -> Callable[..., None]:
    left = list(stops)

    def apply_sync(plan: SyncPlan, device: object, progress: object) -> None:
        del device, progress
        if left:
            _apply_until(plan, left.pop(0))
        else:
            sync_exec.apply_ops_msc(plan.ops)

    return apply_sync


@pytest.mark.parametrize('size', [None, 0, 5], ids=['between_ops', 'empty_file', 'part_of_a_file'])
@pytest.mark.parametrize('connection', ['usbmsc', 'local_dir'])
def test_key_of_a_stopped_file_save_is_removed(tmp_path: Path, connection: str, size: int | None) -> None:
    for index in range(20):
        run = _run(tmp_path / str(index), connection, [WITH_KEY, WITHOUT_KEY], apply_sync=_stopping([(index, size)]))
        target = tmp_path / str(index) / 'device'
        run.save_click()
        if _calls(run)[-1] == 'status:Done!':
            assert index == 4
            return
        before = read_tree(target)
        run.save_click()
        _assert_second_save(run, before, read_tree(target))
        assert not set(NEW_KEY.values()) & set(read_tree(target).values())
    pytest.fail('the Save never finished')


@pytest.mark.parametrize('content', [b'made by the user', ORPHANS['profile_A/key3.txt']], ids=['new', 'put_back'])
def test_file_the_user_put_there_after_the_stop_is_kept(tmp_path: Path, content: bytes) -> None:
    """B4: only the app's own content, or the start of it, is released."""
    run = _run(tmp_path, 'local_dir', [WITH_KEY, WITHOUT_KEY], apply_sync=_stopping([(2, 5)]))
    run.save_click()
    target = tmp_path / 'device'
    (target / 'profile_A/key3.txt').write_bytes(content)
    run.save_click()
    assert (target / 'profile_A/key3.txt').read_bytes() == content


@pytest.mark.parametrize('put_back', [True, False])
def test_cancelled_save_releases_nothing(tmp_path: Path, put_back: bool) -> None:
    """The next Save looks at the target again: the user may have put the old file back meanwhile."""
    run = _run(tmp_path, 'local_dir', [WITH_KEY, WITHOUT_KEY], apply_sync=_stopping([(3, 5)]))
    run.save_click()

    def no_copy(*args: object) -> None:
        del args
        raise DeviceBackupError('no copy')

    run.with_deps(back_up_tree=no_copy).save_click()
    assert _calls(run)[-1] == 'status:Save cancelled'
    target = tmp_path / 'device'
    if put_back:
        write_tree(target, ORPHANS)
    run.save_click()
    assert _calls(run)[-1] == 'status:Done!'
    assert read_tree(target) == (ON_CARD if put_back else WITHOUT_KEY)


def test_old_file_that_equals_the_start_of_the_new_one_is_kept(tmp_path: Path) -> None:
    """An empty or cut old file proves nothing: the Save may not have reached it."""
    card = {**ON_CARD, 'profile_A/key3.txt': b'STRING a', 'profile_A/key3.dsb': b''}
    run = _run(tmp_path, 'local_dir', [WITH_KEY, WITHOUT_KEY], card, apply_sync=_stopping([(0, None)]))
    run.save_click()
    run.save_click()
    assert _calls(run)[-1] == 'status:Done!'
    assert read_tree(tmp_path / 'device') == card


def test_connect_forgets_the_stopped_save(tmp_path: Path) -> None:
    """After a Connect the file is one that the load skipped, and the user was told that it is kept."""
    unlisted_key = {**WITHOUT_KEY, **NEW_KEY}
    run = _run(tmp_path, 'local_dir', [unlisted_key, WITHOUT_KEY], apply_sync=_stopping([(2, 5)]))
    run.save_click()
    target = tmp_path / 'device'
    report = profile_store.load_tree(str(target), is_dir_for_dp24=False).report
    assert report.protected_paths == frozenset(ORPHANS)
    run.state.skipped_on_load.loaded(report)
    before = read_tree(target)
    run.save_click()
    assert {path: read_tree(target)[path] for path in report.protected_paths} == {
        path: before[path] for path in report.protected_paths
    }
