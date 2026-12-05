"""F10: which old Save backups ``backup_retention`` deletes, and how it deletes them.

The plan is pure (``plan_prune``); ``prune_backups`` runs it over a real folder.
"""

import os
from pathlib import Path

import pytest
from link_support import LINK_IDS, LINK_MAKERS, MakeLink, make_symlink

from dpconfig.adapters import backup_retention, scan_md5
from dpconfig.adapters.backup_retention import MIN_KEPT_PER_MODEL, plan_prune, prune_backups
from dpconfig.adapters.device_backup import device_backup_path, free_device_backup_path
from dpconfig.domain.domain_errors import SyncDeleteError
from dpconfig.service_layer.app_config import DEFAULT_BACKUP_KEEP, AppConfig, parse_backup_keep


def _dp20(day: int, hour: int = 10) -> str:
    return f'duckyPad_backup_2026-01-{day:02d}T{hour:02d}-00-00'


def _pro(day: int, hour: int = 10) -> str:
    return f'duckyPad_Pro_backup_2026-01-{day:02d}T{hour:02d}-00-00'


def _device(model: str, n: int = 1) -> str:
    return device_backup_path(model) if n == 1 else f'{model}_{n}_device_before_save'


def test_keeps_the_newest_n_and_deletes_the_rest_oldest_first() -> None:
    names = [_pro(day) for day in range(1, 11)]
    assert plan_prune(reversed(names), keep=7) == tuple(names[:3])


def test_orders_by_the_time_in_the_name_not_by_the_listing() -> None:
    names = [_pro(3), _pro(1, hour=23), _pro(2, hour=1), _pro(1, hour=9), *[_pro(day) for day in range(4, 9)]]
    assert plan_prune(names, keep=6) == (_pro(1, hour=9), _pro(1, hour=23), _pro(2, hour=1))


def test_nothing_to_delete_at_or_under_the_kept_count() -> None:
    names = [_pro(day) for day in range(1, 21)] + [_dp20(day) for day in range(1, 6)]
    assert plan_prune(names, keep=25) == ()
    assert plan_prune([], keep=1) == ()


def test_n_counts_both_pad_types_together() -> None:
    names = [_dp20(day, hour=1) for day in range(1, 9)] + [_pro(day, hour=2) for day in range(1, 9)]
    kept = set(names) - set(plan_prune(names, keep=12))
    assert sorted(kept) == sorted(
        [_dp20(day, hour=1) for day in range(3, 9)] + [_pro(day, hour=2) for day in range(3, 9)]
    )


@pytest.mark.parametrize('keep', [0, 1, 3, MIN_KEPT_PER_MODEL])
def test_never_deletes_the_newest_five_of_each_pad_type(keep: int) -> None:
    """``scan_md5`` reads the newest five of each type as the 2020 dump's MD5 cache."""
    dp20 = [_dp20(day) for day in range(1, 9)]
    pro = [_pro(day, hour=12) for day in range(1, 9)]
    assert set(plan_prune(dp20 + pro, keep)) == set(dp20[:3] + pro[:3])


def test_the_floor_holds_for_a_pad_type_with_only_old_backups() -> None:
    old_2020 = [_dp20(day) for day in range(1, 7)]
    new_pro = [_pro(day) for day in range(10, 30)]
    assert plan_prune(old_2020 + new_pro, keep=20) == (old_2020[0],)


def test_keeps_more_than_n_when_n_is_configured_high() -> None:
    names = [_pro(day) for day in range(1, 31)]
    assert plan_prune(names, keep=29) == (names[0],)
    assert plan_prune(names, keep=30) == ()


def test_always_keeps_the_backups_in_use() -> None:
    """The backup this Save wrote, and a backup opened as the local folder."""
    names = [_pro(day) for day in range(1, 11)]
    assert plan_prune(names, keep=5, in_use=[names[0]]) == tuple(names[1:5])
    assert plan_prune(names, keep=5, in_use=[names[0], names[2]]) == (names[1], names[3], names[4])


def test_a_device_copy_in_use_keeps_its_model_backup_and_copies() -> None:
    names = [_pro(day) for day in range(1, 11)] + [_device(_pro(1)), _device(_pro(1), 2)]
    assert plan_prune(names, keep=5, in_use=[_device(_pro(1), 2)]) == tuple(_pro(day) for day in range(2, 6))


def test_also_keeps_the_newest_n_by_folder_time() -> None:
    """A clock set back or a time zone change gives the newest Saves the oldest names."""
    later_names = [_pro(day) for day in range(20, 30)]
    newest_saves = [_pro(day) for day in range(1, 4)]
    mtimes = {name: float(i) for i, name in enumerate(later_names + newest_saves)}
    planned = plan_prune(later_names + newest_saves, keep=8, mtimes=mtimes)
    assert planned == tuple(later_names[:2])
    assert set(plan_prune(later_names + newest_saves, keep=8)) == {*newest_saves, *later_names[:2]}


def test_a_device_copy_goes_with_its_model_backup_just_before_it() -> None:
    old, new = _pro(1), _pro(2)
    names = [old, _device(old), _device(old, 2), _device(old, 13), new, _device(new), _device(new, 2)]
    names += [_pro(day) for day in range(3, 8)]
    assert plan_prune(names, keep=6) == (_device(old, 13), _device(old, 2), _device(old), old)


def test_a_device_copy_whose_model_backup_is_kept_stays() -> None:
    names = [_pro(day) for day in range(1, 8)] + [_device(_pro(day)) for day in range(1, 8)]
    planned = plan_prune(names, keep=5)
    assert planned == (_device(_pro(1)), _pro(1), _device(_pro(2)), _pro(2))


def test_a_device_copy_whose_model_backup_is_gone_stays() -> None:
    names = [_device(_pro(1)), *[_pro(day) for day in range(2, 9)]]
    assert plan_prune(names, keep=5) == (_pro(2), _pro(3))


@pytest.mark.parametrize(
    'name',
    [
        'notes',
        'duckyPad_backup',
        'duckyPad_backup_old',
        'duckyPad_backup_2026-01-01T10-00-00 copy',
        'duckyPad_backup_2026-01-01T10-00-00_extra',
        'duckypad_backup_2026-01-01T10-00-00',
        'duckyPad_backup_2026-01-01 10-00-00',
        'duckyPad_Pro_backup_2026-1-1T10-00-00',
        'my_duckyPad_backup_2026-01-01T10-00-00',
        'duckyPad_backup_2026-01-01T10-00-00_0_device_before_save',
        'duckyPad_backup_2026-01-01T10-00-00_1_device_before_save',
        'duckyPad_backup_2026-01-01T10-00-00_02_device_before_save',
        'duckyPad_backup_2026-01-01T10-00-00_x_device_before_save',
        'duckyPad_backup_2026-01-01T10-00-00_device_before_save_old',
    ],
)
def test_leaves_names_the_app_does_not_make_alone(name: str) -> None:
    """The model backup these names look like is deleted; the names themselves are not."""
    names = [name, _dp20(1), *[_dp20(day, hour=11) for day in range(1, 9)]]
    planned = plan_prune(names, keep=1)
    assert name not in planned
    assert planned == (_dp20(1), _dp20(1, hour=11), _dp20(2, hour=11), _dp20(3, hour=11))


def test_non_ascii_digits_are_not_a_backup_name() -> None:
    odd = _dp20(1) + '_\u0662_device_before_save'
    assert odd not in plan_prune([odd, _dp20(1), *[_dp20(day, hour=11) for day in range(1, 9)]], keep=1)


def test_free_device_backup_path_names_are_paired(tmp_path: Path) -> None:
    model = tmp_path / _pro(1)
    names = []
    for _ in range(3):
        path = Path(free_device_backup_path(str(model)))
        path.mkdir()
        names.append(path.name)
    names += [model.name, *[_pro(day) for day in range(2, 8)]]
    assert set(plan_prune(names, keep=6)) == {model.name, *names[:3]}


def _make(root: Path, *names: str) -> None:
    """Each folder with one key file; its mtime follows the list order, as if each was a later Save."""
    for i, name in enumerate(names):
        (root / name / 'profile_A').mkdir(parents=True)
        (root / name / 'profile_A' / 'key1.txt').write_text('STRING a\n', encoding='utf-8')
        os.utime(root / name, (1_000_000 + i, 1_000_000 + i))


def test_prune_deletes_the_planned_folders_and_leaves_the_rest(tmp_path: Path) -> None:
    root = tmp_path / 'profile_backups'
    models = [_pro(day) for day in range(1, 9)]
    _make(root, *models, _device(models[0]), _device(models[0], 2), _device(models[7]), 'mine')
    (root / 'notes.txt').write_text('x', encoding='utf-8')
    deleted = prune_backups(str(root), [str(root / models[7])], keep=6)
    assert deleted == (_device(models[0], 2), _device(models[0]), models[0], models[1])
    expected = {*models[2:], _device(models[7]), 'mine', 'notes.txt'}
    assert {path.name for path in root.iterdir()} == expected


def test_prune_keeps_the_backup_opened_as_the_local_folder(tmp_path: Path) -> None:
    root = tmp_path / 'profile_backups'
    models = [_pro(day) for day in range(1, 9)]
    _make(root, *models, _device(models[0]), _device(models[1]))
    in_use = [str(root / models[-1]), str(root / models[0]), str(root / _device(models[1]) / 'profile_A'), '']
    assert prune_backups(str(root), in_use, keep=5) == (models[2],)


def test_prune_ignores_in_use_paths_outside_the_folder(tmp_path: Path) -> None:
    root = tmp_path / 'profile_backups'
    models = [_pro(day) for day in range(1, 8)]
    _make(root, *models)
    _make(tmp_path / 'drive', models[0])
    assert prune_backups(str(root), [str(tmp_path / 'drive' / models[0]), str(root)], keep=5) == tuple(models[:2])


def test_prune_matches_an_in_use_path_through_a_link_to_the_folder(tmp_path: Path) -> None:
    """Another spelling of the open target (here a symlink to ``profile_backups``) still keeps it."""
    root = tmp_path / 'profile_backups'
    models = [_pro(day) for day in range(1, 8)]
    _make(root, *models)
    make_symlink(tmp_path / 'other_spelling', root)
    in_use = [str(root / models[-1]), str(tmp_path / 'other_spelling' / models[0] / 'profile_A')]
    assert prune_backups(str(root), in_use, keep=5) == (models[1],)


def test_prune_matches_an_in_use_path_spelled_in_another_case(tmp_path: Path) -> None:
    root = tmp_path / 'profile_backups'
    models = [_pro(day) for day in range(1, 8)]
    _make(root, *models)
    other_case = tmp_path / 'PROFILE_BACKUPS' / models[0].upper()
    if not other_case.exists():
        pytest.skip('this file system tells names apart by case')
    assert prune_backups(str(root), [str(root / models[-1]), str(other_case)], keep=5) == (models[1],)


def test_prune_checks_the_ancestors_of_an_in_use_path_that_is_gone(tmp_path: Path) -> None:
    """An ejected drive is gone; a gone path inside a backup still keeps that backup."""
    root = tmp_path / 'profile_backups'
    models = [_pro(day) for day in range(1, 8)]
    _make(root, *models)
    in_use = [str(tmp_path / 'ejected_drive'), str(root / models[0] / 'gone' / 'deeper')]
    assert prune_backups(str(root), in_use, keep=5) == (models[1],)


def test_prune_deletes_nothing_when_an_in_use_path_cannot_be_checked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    root = tmp_path / 'profile_backups'
    models = [_pro(day) for day in range(1, 8)]
    _make(root, *models)
    blocked = tmp_path / 'blocked'
    real_stat = Path.stat

    def stat(self: Path, *, follow_symlinks: bool = True) -> os.stat_result:
        if self == blocked:
            raise PermissionError('denied')
        return real_stat(self, follow_symlinks=follow_symlinks)

    monkeypatch.setattr(Path, 'stat', stat)
    with caplog.at_level('INFO'):
        assert prune_backups(str(root), [str(blocked)], keep=5) == ()
    assert {path.name for path in root.iterdir()} == set(models)
    assert 'nothing pruned' in caplog.text


def test_prune_keeps_what_scan_md5_reads(tmp_path: Path) -> None:
    root = tmp_path / 'profile_backups'
    _make(root, *[_dp20(day) for day in range(1, 10)], *[_pro(day, hour=3) for day in range(1, 10)])
    before = set(scan_md5.get_md5_dict(str(root)).values())
    prune_backups(str(root), [str(root / _pro(9, hour=3))], keep=1)
    assert set(scan_md5.get_md5_dict(str(root)).values()) == before
    assert len(list(root.iterdir())) == 2 * MIN_KEPT_PER_MODEL


@pytest.mark.parametrize('make_link', LINK_MAKERS, ids=LINK_IDS)
def test_prune_never_follows_a_link(tmp_path: Path, make_link: MakeLink) -> None:
    root = tmp_path / 'profile_backups'
    outside = tmp_path / 'outside'
    _make(outside, 'target')
    models = [_pro(day) for day in range(2, 9)]
    _make(root, *models)
    make_link(root / _pro(1), outside / 'target')
    make_link(root / models[0] / 'profile_B', outside / 'target')
    os.utime(root / models[0], (1, 1))
    prune_backups(str(root), [str(root / models[-1])], keep=5)
    assert (outside / 'target' / 'profile_A' / 'key1.txt').is_file()
    assert os.path.lexists(root / _pro(1))
    assert not os.path.lexists(root / models[0])


def test_a_failed_delete_is_logged_and_spares_that_model_backup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    root = tmp_path / 'profile_backups'
    models = [_pro(day) for day in range(1, 9)]
    _make(root, *models, _device(models[0]))
    real_delete = backup_retention.delete_tree

    def delete_tree(path: Path) -> None:
        if path.name == _device(models[0]):
            raise SyncDeleteError('locked')
        real_delete(path)

    monkeypatch.setattr(backup_retention, 'delete_tree', delete_tree)
    with caplog.at_level('INFO'):
        deleted = prune_backups(str(root), [str(root / models[-1])], keep=6)
    assert deleted == (models[1],)
    assert (root / models[0]).is_dir()
    assert 'locked' in caplog.text


def test_prune_raises_when_the_folder_cannot_be_listed(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        prune_backups(str(tmp_path / 'missing'), [], keep=5)


def test_the_kept_count_is_a_setting() -> None:
    assert DEFAULT_BACKUP_KEEP == 20
    assert AppConfig.from_env({}).backup_keep == DEFAULT_BACKUP_KEEP
    assert AppConfig.from_env({'DUCKYPAD_BACKUP_KEEP': '7'}).backup_keep == 7


@pytest.mark.parametrize('text', ['', 'x', '0', '-2', '2.5', ' '])
def test_a_bad_kept_count_falls_back_to_the_default(text: str, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level('WARNING'):
        assert parse_backup_keep(text) == DEFAULT_BACKUP_KEEP
    assert 'DUCKYPAD_BACKUP_KEEP' in caplog.text
