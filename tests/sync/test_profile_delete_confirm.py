"""Guardrail: Save asks before a sync deletes profile folders from the device.

``file_sync.plan_sync`` plans without touching either tree and
``file_sync.apply_sync`` runs that plan with the same executors as
``duckypad_file_sync``. ``profile_delete_confirm`` finds the profile folders a
plan removes (and the ones it creates, so a rename reads as one) and builds the
dialog text. Trees are small hand-built folders in ``tmp_path``.
"""

from pathlib import Path

import pytest

import device_model
import file_sync
import profile_delete_confirm
import sync_exec
import sync_plan
from profile_delete_confirm import ProfileChanges, confirm_delete_text, profile_changes


KEY = b'STRING hi\n'


def _write(root: Path, files: dict[str, bytes]) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    return root


def _trees(tmp_path: Path, device: dict[str, bytes], model: dict[str, bytes]) -> tuple[str, str]:
    return str(_write(tmp_path / 'device', device)), str(_write(tmp_path / 'model', model))


def _changes(
    tmp_path: Path, device: dict[str, bytes], model: dict[str, bytes], protected: frozenset[str] = frozenset()
) -> ProfileChanges:
    plan = file_sync.plan_sync(*_trees(tmp_path, device, model), protected)
    return profile_changes(plan.ops, plan.model_root)


def test_deleted_profile_is_listed(tmp_path: Path) -> None:
    changes = _changes(
        tmp_path,
        {'profile_A/key1.txt': KEY, 'profile_B/key1.txt': KEY, 'profile_info.txt': b'1 A\n2 B\n'},
        {'profile_A/key1.txt': KEY, 'profile_info.txt': b'1 A\n'},
    )
    assert changes == ProfileChanges(removed=('B',), added=())


def test_renamed_profile_is_removed_plus_added(tmp_path: Path) -> None:
    changes = _changes(tmp_path, {'profile_Old/key1.txt': KEY}, {'profile_New/key1.txt': KEY})
    assert changes == ProfileChanges(removed=('Old',), added=('New',))


def test_edits_inside_kept_profiles_are_not_listed(tmp_path: Path) -> None:
    changes = _changes(
        tmp_path,
        {'profile_A/key1.txt': KEY, 'profile_A/key2.txt': KEY, 'profile_A/state.sps': b'x'},
        {'profile_A/key1.txt': b'STRING changed\n', 'profile_New/key1.txt': KEY},
    )
    # Adding a profile deletes nothing: no dialog.
    assert changes == ProfileChanges(removed=(), added=('New',))
    assert not changes.needs_confirm


def test_prefix_is_case_insensitive_and_other_folders_are_ignored(tmp_path: Path) -> None:
    changes = _changes(
        tmp_path,
        {'PROFILE_Up/key1.txt': KEY, 'dpkm_x/key1.txt': KEY, 'profile1_legacy/key1.txt': KEY},
        {'config.txt': b''},
    )
    # dpkm_ folders are not profiles; legacy profile<k>_ folders are never synced.
    assert changes.removed == ('Up',)


def test_profile_emptied_around_a_protected_file_is_listed(tmp_path: Path) -> None:
    changes = _changes(
        tmp_path,
        {'profile_B/key1.txt': KEY, 'profile_B/notes.bin': b'x'},
        {'profile_A/key1.txt': KEY},
        protected=frozenset({'profile_B/notes.bin'}),
    )
    # The folder stays (it holds the protected file) but its keys are deleted.
    assert changes.removed == ('B',)


def test_wholly_protected_profile_is_not_listed(tmp_path: Path) -> None:
    changes = _changes(
        tmp_path,
        {'profile_Unlisted/key1.txt': KEY},
        {'profile_A/key1.txt': KEY},
        protected=frozenset({'profile_Unlisted'}),
    )
    assert changes.removed == ()


def test_root_files_with_the_prefix_are_not_profiles(tmp_path: Path) -> None:
    # The device's PROFILE_INFO.TXT is replaced by the model's profile_info.txt
    # (delete + copy): a root file, not a profile folder, so no question.
    changes = _changes(
        tmp_path,
        {'PROFILE_INFO.TXT': b'1 A\n', 'profile_stray.txt': b'x', 'profile_A/key1.txt': KEY},
        {'profile_info.txt': b'1 A\n', 'profile_A/key1.txt': KEY},
    )
    assert changes == ProfileChanges(removed=(), added=())


def test_removed_names_are_sorted_and_unique(tmp_path: Path) -> None:
    changes = _changes(
        tmp_path, {'profile_b/key1.txt': KEY, 'profile_b/key2.txt': KEY, 'profile_a/key1.txt': KEY}, {'config.txt': b''}
    )
    assert changes.removed == ('a', 'b')


def test_text_for_a_delete() -> None:
    text = confirm_delete_text(ProfileChanges(removed=('Work', 'Games'), added=()))
    assert text == (
        'Save will delete these 2 profiles from the duckyPad:\n'
        '- Work\n'
        '- Games\n'
        '\n'
        'Yes: save and delete them.\n'
        'No: cancel the save. Nothing on the duckyPad changes; your edits stay in the app and in the new backup.'
    )


def test_text_for_a_rename_mentions_renames() -> None:
    text = confirm_delete_text(ProfileChanges(removed=('Old',), added=('New',)), target='folder')
    assert text == (
        'Save will delete this profile from the folder:\n'
        '- Old\n'
        '\n'
        'and add:\n'
        '- New\n'
        '\n'
        'A renamed profile is saved this way: the old name is removed and the new name added. '
        'If that is all you did, nothing is lost.\n'
        '\n'
        'Yes: save and delete them.\n'
        'No: cancel the save. Nothing on the folder changes; your edits stay in the app and in the new backup.'
    )


def test_long_lists_are_cut() -> None:
    names = tuple(f'p{i:02}' for i in range(15))
    text = confirm_delete_text(ProfileChanges(removed=names, added=()), limit=12)
    assert '- p11\n...and 3 more\n' in text
    assert '- p12' not in text


@pytest.mark.parametrize(
    ('count', 'limit', 'tail'),
    [
        (3, 2, '- p01\n...and 1 more\n'),
        (3, 3, '- p02\n\n'),
        (12, None, '- p11\n\n'),
        (13, None, '- p11\n...and 1 more\n'),
    ],
)
def test_lists_fold_only_past_the_limit(count: int, limit: int | None, tail: str) -> None:
    """Exactly ``limit`` names fold nothing, one more folds as '...and 1 more'; the default limit is 12."""
    names = tuple(f'p{i:02}' for i in range(count))
    changes = ProfileChanges(removed=names, added=names)
    text = confirm_delete_text(changes) if limit is None else confirm_delete_text(changes, limit=limit)
    assert text.count(tail) == 2
    assert text.count('more') == 2 * ('more' in tail)


def test_title() -> None:
    assert profile_delete_confirm.CONFIRM_TITLE == 'Delete profiles?'


def test_target_names() -> None:
    dp = device_model.DuckyPadDevice()
    dp.connection_type = dp.local_dir
    assert profile_delete_confirm.target_name(dp) == 'folder'
    for connection in (dp.usbmsc, dp.hidmsg):
        dp.connection_type = connection
        assert profile_delete_confirm.target_name(dp) == 'duckyPad'


# --- file_sync: plan, then apply -------------------------------------------------


def test_plan_sync_is_the_planner_output_and_touches_nothing(tmp_path: Path) -> None:
    device, model = _trees(tmp_path, {'profile_B/key1.txt': KEY}, {'profile_A/key1.txt': KEY})
    protected = frozenset({'profile_B/key1.txt'})
    plan = file_sync.plan_sync(device, model, protected)
    expected = sync_plan.get_file_sync_ops(device, model, protected)
    assert [str(op) for op in plan.ops] == [str(op) for op in expected]
    assert (plan.device_root, plan.model_root) == (device, model)
    assert sorted(p.name for p in Path(device).iterdir()) == ['profile_B']


def _dp(connection: str) -> device_model.DuckyPadDevice:
    dp = device_model.DuckyPadDevice()
    dp.connection_type = getattr(dp, connection)
    dp.info_dict = {'hid_path': b'fake'}
    return dp


@pytest.mark.parametrize('connection', ['usbmsc', 'local_dir'])
def test_apply_sync_msc_runs_the_plan(tmp_path: Path, connection: str) -> None:
    device, model = _trees(tmp_path, {'profile_B/key1.txt': KEY}, {'profile_A/key1.txt': KEY})
    file_sync.apply_sync(file_sync.plan_sync(device, model), _dp(connection))
    assert sorted(str(p.relative_to(device).as_posix()) for p in Path(device).rglob('*')) == [
        'profile_A',
        'profile_A/key1.txt',
    ]


def test_apply_sync_hid_sends_the_plan_ops(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    device, model = _trees(tmp_path, {'profile_B/key1.txt': KEY}, {'profile_A/key1.txt': KEY})
    calls: list[tuple[object, ...]] = []
    monkeypatch.setattr(sync_exec, 'apply_ops_hid', lambda *args: calls.append(args))
    plan = file_sync.plan_sync(device, model)
    progress = [].append
    file_sync.apply_sync(plan, _dp('hidmsg'), progress)
    assert calls == [(b'fake', plan.ops, progress)]


def test_apply_sync_hid_empty_plan_opens_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    device, model = _trees(tmp_path, {'profile_A/key1.txt': KEY}, {'profile_A/key1.txt': KEY})
    calls: list[tuple[object, ...]] = []
    monkeypatch.setattr(sync_exec, 'apply_ops_hid', lambda *args: calls.append(args))
    file_sync.apply_sync(file_sync.plan_sync(device, model), _dp('hidmsg'))
    assert calls == []
