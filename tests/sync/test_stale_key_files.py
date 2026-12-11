"""B4: old key files the load skipped that a reassigned key would pick up, and the question about them.

``stale_key_files.find_stale`` compares the protected paths with the device
tree and the new model tree; ``release`` drops the files the user agreed to
delete from the protected set, and a new ``file_sync.plan_sync`` then deletes
them and nothing else. Trees are small hand-built folders in ``tmp_path``.
"""

import dataclasses
from pathlib import Path

import pytest

from dpconfig.adapters import stopped_save, sync_exec
from dpconfig.service_layer import file_sync, stale_key_files
from dpconfig.service_layer.stale_key_files import StaleKeyFile, find_stale, release, stale_question_text


KEY = b'STRING hi\n'
DSB = b'\xff\x02\x00\x0b'
DEVICE = {
    'profile_A/config.txt': b'z1 One\n',
    'profile_A/key1.txt': KEY,
    'profile_A/key1.dsb': DSB,
    'profile_A/key3-release.txt': KEY,
    'profile_A/key3-release.dsb': DSB,
}
ORPHANS = frozenset({'profile_A/key3-release.txt', 'profile_A/key3-release.dsb'})
MODEL = {
    'profile_A/config.txt': b'z1 One\nz3 Three\n',
    'profile_A/key1.txt': KEY,
    'profile_A/key1.dsb': DSB,
    'profile_A/key3.txt': KEY,
    'profile_A/key3.dsb': DSB,
}
RELEASE_3 = (
    StaleKeyFile('profile_A/key3-release.dsb', 'A', 3, is_release=True),
    StaleKeyFile('profile_A/key3-release.txt', 'A', 3, is_release=True),
)


def _write(root: Path, files: dict[str, bytes]) -> str:
    root.mkdir(parents=True, exist_ok=True)
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    return str(root)


def _trees(tmp_path: Path, device: dict[str, bytes], model: dict[str, bytes]) -> tuple[str, str]:
    return _write(tmp_path / 'device', device), _write(tmp_path / 'model', model)


def _files(root: str) -> set[str]:
    return {p.relative_to(root).as_posix() for p in Path(root).rglob('*') if p.is_file()}


def test_release_files_of_a_reassigned_key_are_stale(tmp_path: Path) -> None:
    device, model = _trees(tmp_path, DEVICE, MODEL)
    assert find_stale(ORPHANS, device, model) == RELEASE_3


def test_key_not_in_the_model_is_not_stale(tmp_path: Path) -> None:
    model_without_3 = {k: v for k, v in MODEL.items() if 'key3' not in k}
    device, model = _trees(tmp_path, DEVICE, model_without_3)
    assert find_stale(ORPHANS, device, model) == ()


def test_files_the_model_writes_are_not_stale(tmp_path: Path) -> None:
    model_with_release = {**MODEL, 'profile_A/key3-release.txt': KEY, 'profile_A/key3-release.dsb': DSB}
    device, model = _trees(tmp_path, DEVICE, model_with_release)
    assert find_stale(ORPHANS, device, model) == ()


def test_only_the_file_the_model_does_not_write_is_stale(tmp_path: Path) -> None:
    device, model = _trees(
        tmp_path, {'profile_A/key5.dsb': DSB, 'profile_A/key5.txt': KEY}, {'profile_A/key5.txt': KEY}
    )
    protected = frozenset({'profile_A/key5.dsb', 'profile_A/key5.txt'})
    assert find_stale(protected, device, model) == (StaleKeyFile('profile_A/key5.dsb', 'A', 5, is_release=False),)


def test_file_gone_from_the_device_is_not_stale(tmp_path: Path) -> None:
    device_without = {k: v for k, v in DEVICE.items() if 'release' not in k}
    device, model = _trees(tmp_path, device_without, MODEL)
    assert find_stale(ORPHANS, device, model) == ()


def test_missing_model_tree_finds_nothing(tmp_path: Path) -> None:
    device = _write(tmp_path / 'device', DEVICE)
    assert find_stale(ORPHANS, device, str(tmp_path / 'missing')) == ()


def test_other_protected_paths_are_ignored(tmp_path: Path) -> None:
    device_extra = {**DEVICE, 'profile_A/key99.txt': KEY, 'profile_A/config.txt.bak': KEY, 'key3.txt': KEY}
    device, model = _trees(tmp_path, device_extra, MODEL)
    protected = ORPHANS | {'profile_A/key99.txt', 'profile_A/config.txt.bak', 'key3.txt', 'dpkm_x.txt'}
    assert find_stale(protected, device, model) == RELEASE_3


def test_files_inside_a_protected_folder_the_model_now_has(tmp_path: Path) -> None:
    device_b = {'profile_B/config.txt': b'z2 Old\n', 'profile_B/key2-release.dsb': DSB, 'profile_B/key4.txt': KEY}
    model_b = {'profile_B/config.txt': b'z2 New\n', 'profile_B/key2.txt': KEY, 'profile_B/key2.dsb': DSB}
    device, model = _trees(tmp_path, device_b, model_b)
    stale = find_stale(frozenset({'profile_B'}), device, model)
    assert stale == (
        StaleKeyFile('profile_B/key2-release.dsb', 'B', 2, is_release=True),
        StaleKeyFile('profile_B/key4.txt', 'B', 4, is_release=False),  # The model has no key 4: B114 follow-up.
    )


def test_release_drops_protected_files(tmp_path: Path) -> None:
    device = _write(tmp_path / 'device', DEVICE)
    protected = ORPHANS | {'profile_A/key99.txt'}
    assert release(protected, ORPHANS, device) == {'profile_A/key99.txt'}


def test_release_inside_a_protected_folder_keeps_its_other_entries(tmp_path: Path) -> None:
    device_b = {'profile_B/config.txt': KEY, 'profile_B/key2-release.dsb': DSB, 'profile_B/sub/x.txt': KEY}
    device = _write(tmp_path / 'device', device_b)
    released = release(frozenset({'profile_B', 'key9.txt'}), {'profile_B/key2-release.dsb'}, device)
    assert released == {'key9.txt', 'profile_B/config.txt', 'profile_B/sub'}


def test_replanned_sync_deletes_the_released_files_only(tmp_path: Path) -> None:
    device_extra = {**DEVICE, 'profile_A/key99.txt': KEY}
    device, model = _trees(tmp_path, device_extra, MODEL)
    protected = ORPHANS | {'profile_A/key99.txt'}
    kept = file_sync.plan_sync(device, model, protected)
    sync_exec.apply_ops_msc(kept.ops)
    assert _files(device) >= ORPHANS
    stale = find_stale(protected, device, model)
    plan = file_sync.plan_sync(device, model, release(protected, (item.path for item in stale), device))
    sync_exec.apply_ops_msc(plan.ops)
    assert _files(device) == set(MODEL) | {'profile_A/key99.txt'}


def test_question_text() -> None:
    text = stale_question_text(RELEASE_3)
    assert text == (
        'The duckyPad still holds old key files that the app did not load, in profiles this Save writes. '
        'Save keeps them unless you say otherwise:\n'
        '- Profile A, key 3: old on-release macro (key3-release.dsb, key3-release.txt)\n\n'
        'If they stay, the duckyPad may run the old macro when that key is pressed or released.\n\n'
        'Delete old files: delete them from the duckyPad. They are in the copy of the duckyPad this Save makes first.\n'
        'Keep them: Save will not ask about these files again until the next load.'
    )


def test_question_text_names_the_folder_and_cuts_the_list() -> None:
    stale = [StaleKeyFile(f'profile_A/key{n}.dsb', 'A', n, is_release=False) for n in range(1, 6)]
    text = stale_question_text(stale, 'folder', limit=2)
    assert '- Profile A, key 1: old macro (key1.dsb)\n- Profile A, key 2: old macro (key2.dsb)\n...and 3 more' in text
    assert 'delete them from the folder. They are in the copy of the folder' in text


def test_question_text_when_a_stopped_save_left_no_content_to_copy() -> None:
    """B148: placeholders are in no copy, so the text names the older one."""
    unknown = [dataclasses.replace(item, is_unknown=True) for item in RELEASE_3]
    text = stale_question_text(unknown)
    assert text.partition('Delete old files: ')[2] == (
        'delete them from the duckyPad.\n'
        'Not in the copy of the duckyPad this Save makes first: '
        'profile_A/key3-release.dsb, profile_A/key3-release.txt. An earlier Save stopped while it changed them, '
        'so only the copy that Save made first can hold their old content: '
        'a backup folder whose name ends in "_device_before_save".\n'
        'Keep them: Save will not ask about these files again until the next load.'
    )


def test_question_text_tells_files_in_the_copy_from_the_others() -> None:
    text = stale_question_text([dataclasses.replace(RELEASE_3[0], is_unknown=True), RELEASE_3[1]])
    assert 'this Save makes first: profile_A/key3-release.dsb. An earlier' in text
    assert 'ends in "_device_before_save". The other files are in the copy this Save makes first.\nKeep them: ' in text
    assert 'They are in the copy' not in text


def test_question_text_cuts_the_files_without_a_copy() -> None:
    stale = [StaleKeyFile(f'profile_A/key{n}.dsb', 'A', n, is_release=False, is_unknown=True) for n in range(1, 6)]
    assert 'first: profile_A/key1.dsb, profile_A/key2.dsb and 3 more. An earlier' in stale_question_text(stale, limit=2)


def test_placeholder_of_a_stopped_save_is_unknown(tmp_path: Path) -> None:
    device, model = _trees(tmp_path, DEVICE, MODEL)
    stopped_save.mark_unknown(Path(device) / RELEASE_3[0].path)
    assert find_stale(ORPHANS, device, model) == (dataclasses.replace(RELEASE_3[0], is_unknown=True), RELEASE_3[1])


def test_protected_folder_gone_from_the_device_finds_nothing(tmp_path: Path) -> None:
    """A protected folder the model has but the device no longer holds is skipped, not listed."""
    device = _write(tmp_path / 'device', DEVICE)
    model = _write(tmp_path / 'model', {'profile_B/key2.txt': KEY, 'profile_B/key2.dsb': DSB})
    assert find_stale(frozenset({'profile_B'}), device, model) == ()


@pytest.mark.parametrize(('count', 'folded'), [(12, False), (13, True)])
def test_question_text_default_limit_is_12(count: int, *, folded: bool) -> None:
    """Twelve entries fold nothing; a 13th folds as '...and 1 more' and is not named."""
    stale = [StaleKeyFile(f'profile_A/key{n}.dsb', 'A', n, is_release=False) for n in range(1, count + 1)]
    text = stale_question_text(stale)
    assert '- Profile A, key 12: old macro (key12.dsb)\n' in text
    assert '- Profile A, key 13' not in text
    assert ('\n...and 1 more\n' in text) is folded
    assert ('more' in text) is folded


def test_title() -> None:
    assert stale_key_files.STALE_TITLE == 'Delete old key files?'
