"""Step L1d: ``sync_plan.plan_sync_ops`` plans from a hand-built ``TreeScan`` with no file system.

The device and backup roots below do not exist; the planner must not read them.
``sync_scan.scan_trees`` builds the same record from real trees, which the
characterization goldens cover through ``sync_scan.get_file_sync_ops``.
"""

from collections.abc import Mapping, Sequence
from pathlib import Path
from types import MappingProxyType

import pytest

from dpconfig.adapters import sync_scan
from dpconfig.domain import sync_plan
from dpconfig.domain.file_op import DpFileOp
from dpconfig.domain.sync_plan import DirDiff, DirEntry, TreeScan


DEVICE = str(Path('/nonexistent-device'))
BACKUP = str(Path('/nonexistent-backup'))
EMPTY: tuple[str, ...] = ()


def _diff(orig: str, new: str, **fields: tuple[str, ...]) -> DirDiff:
    names = ('files_to_add', 'files_to_delete', 'dirs_to_create', 'dirs_to_delete', 'dir_in_both_not_checked')
    return DirDiff(orig_path=orig, new_path=new, **{name: fields.get(name, EMPTY) for name in names})


def _scan(
    top: DirDiff,
    protected: frozenset[str] = frozenset(),
    *,
    kept_dirs: Mapping[str, DirDiff] = MappingProxyType({}),
    new_dir_files: Mapping[str, tuple[str, ...]] = MappingProxyType({}),
    device_dirs: Mapping[str, tuple[DirEntry, ...]] = MappingProxyType({}),
    unfinished_dirs: frozenset[str] = frozenset(),
) -> TreeScan:
    return TreeScan(
        top=top,
        kept_dirs=MappingProxyType(dict(kept_dirs)),
        unfinished_dirs=unfinished_dirs,
        new_dir_files=MappingProxyType(dict(new_dir_files)),
        device_dirs=MappingProxyType(dict(device_dirs)),
        protected=protected,
    )


def _view(ops: Sequence[DpFileOp]) -> list[tuple[object, ...]]:
    return [(op.action, op.local_dir, op.source_path) for op in ops]


def test_empty_scan_plans_nothing() -> None:
    assert sync_plan.plan_sync_ops(_scan(_diff(DEVICE, BACKUP))) == []


def test_new_folder_files_and_kept_folder_diff_come_from_the_scan() -> None:
    kept = _diff(str(Path(DEVICE) / 'profile_A'), str(Path(BACKUP) / 'profile_A'), files_to_add=('key2.dsb',))
    scan = _scan(
        _diff(DEVICE, BACKUP, dirs_to_create=('profile_N',), dir_in_both_not_checked=('profile_A',)),
        kept_dirs={'profile_A': kept},
        new_dir_files={'profile_N': ('config.txt', 'key1.dsb')},
    )
    assert _view(sync_plan.plan_sync_ops(scan)) == [
        ('mkdir', '', 'profile_N'),
        ('cpf', '', str(Path('profile_N') / 'key1.dsb')),
        ('cpf', '', str(Path('profile_N') / 'config.txt')),
        ('rmf', 'profile_A', 'state_dpp.sps'),
        ('cpf', 'profile_A', 'key2.dsb'),
    ]


def test_rest_of_a_stopped_save_is_written_before_the_profile_list() -> None:
    def kept(name: str) -> DirDiff:
        return _diff(str(Path(DEVICE) / name), str(Path(BACKUP) / name), files_to_add=('config.txt', 'key1.dsb'))

    scan = _scan(
        _diff(DEVICE, BACKUP, files_to_add=('profile_info.txt',), dir_in_both_not_checked=('profile_A', 'profile_N')),
        kept_dirs={'profile_A': kept('profile_A'), 'profile_N': kept('profile_N')},
        unfinished_dirs=frozenset({'profile_N'}),
    )
    assert _view(sync_plan.plan_sync_ops(scan)) == [
        ('rmf', 'profile_N', 'state_dpp.sps'),
        ('cpf', 'profile_N', 'key1.dsb'),
        ('cpf', 'profile_N', 'config.txt'),
        ('cpf', '', 'profile_info.txt'),
        ('rmf', 'profile_A', 'state_dpp.sps'),
        ('cpf', 'profile_A', 'config.txt'),
        ('cpf', 'profile_A', 'key1.dsb'),
    ]


@pytest.mark.parametrize('protected', [frozenset[str](), frozenset({'profile_\u00c9'})], ids=['loaded', 'skipped'])
def test_case_change_of_a_letter_that_is_not_ascii(protected: frozenset[str]) -> None:
    """B118, a limit: the folder is removed first, and then the list is written first, as an old profile is gone.

    A folder the load skipped is not removed (B4), so the list follows the new files (B114).
    A FAT card may take both names for one folder, so its state file goes first (B149).
    """
    top = _diff(
        DEVICE,
        BACKUP,
        files_to_add=('profile_info.txt',),
        files_to_delete=('profile_info.txt',),
        dirs_to_create=('profile_\u00e9',),
        dirs_to_delete=('profile_\u00c9',),
    )
    paired, renamed = sync_plan.pair_renamed_dirs(top, protected)
    assert renamed == {}
    scan = _scan(paired, protected, new_dir_files={'profile_\u00e9': ('config.txt', 'key1.dsb')})
    config, key = (str(Path('profile_\u00e9') / name) for name in ('config.txt', 'key1.dsb'))
    files = [('cpf', '', config), ('cpf', '', key)]
    info = ('cpf', '', 'profile_info.txt')
    mkdir = ('mkdir', '', 'profile_\u00e9')
    state = ('rmf', 'profile_\u00e9', 'state_dpp.sps')
    if protected:
        assert _view(sync_plan.plan_sync_ops(scan)) == [mkdir, state, *reversed(files), info]
    else:
        assert _view(sync_plan.plan_sync_ops(scan)) == [('rmdir', '', 'profile_\u00c9'), mkdir, info, *files]


def test_config_under_another_spelling_is_removed_right_before_its_copy() -> None:
    """B114, B118: in an unfinished folder too, where ``config.txt`` follows the other files."""
    kept = _diff(
        str(Path(DEVICE) / 'profile_N'),
        str(Path(BACKUP) / 'profile_N'),
        files_to_add=('config.txt', 'key1.dsb'),
        files_to_delete=('CONFIG.TXT',),
    )
    scan = _scan(
        _diff(DEVICE, BACKUP, dir_in_both_not_checked=('profile_N',)),
        kept_dirs={'profile_N': kept},
        unfinished_dirs=frozenset({'profile_N'}),
    )
    assert _view(sync_plan.plan_sync_ops(scan)) == [
        ('rmf', 'profile_N', 'state_dpp.sps'),
        ('cpf', 'profile_N', 'key1.dsb'),
        ('rmf', 'profile_N', 'CONFIG.TXT'),
        ('cpf', 'profile_N', 'config.txt'),
    ]


def test_removed_folder_is_emptied_around_a_protected_path_from_the_listing() -> None:
    protected = frozenset({'profile_X/keep/notes.bin'})
    scan = _scan(
        _diff(DEVICE, BACKUP, dirs_to_delete=('profile_X',)),
        protected,
        device_dirs={
            'profile_X': (DirEntry('key1.dsb', is_dir=False), DirEntry('keep', is_dir=True)),
            'profile_X/keep': (DirEntry('notes.bin', is_dir=False), DirEntry('old.txt', is_dir=False)),
        },
    )
    assert _view(sync_plan.plan_sync_ops(scan)) == [
        ('rmf', 'profile_X', 'state_dpp.sps'),
        ('rmf', 'profile_X', 'key1.dsb'),
        ('rmf', 'profile_X/keep', 'old.txt'),
    ]


def test_scan_trees_lists_only_folders_emptied_around_protected_paths(tmp_path: Path) -> None:
    device = tmp_path / 'device'
    backup = tmp_path / 'backup'
    (device / 'profile_X' / 'keep').mkdir(parents=True)
    (device / 'profile_X' / 'drop').mkdir()
    (device / 'profile_Y').mkdir()
    (device / 'profile_X' / 'keep' / 'notes.bin').write_bytes(b'x')
    backup.mkdir()
    scan = sync_scan.scan_trees(str(device), str(backup), {'profile_X/keep/notes.bin'})
    assert set(scan.device_dirs) == {'profile_X', 'profile_X/keep'}
    assert scan.protected == frozenset({'profile_X/keep/notes.bin'})
    assert sync_plan.plan_sync_ops(scan) == sync_scan.get_file_sync_ops(
        str(device), str(backup), {'profile_X/keep/notes.bin'}
    )
