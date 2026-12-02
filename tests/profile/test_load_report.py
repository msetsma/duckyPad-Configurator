"""B4: the load reports everything on the card it left out, so Save can keep it.

B4 (fixed in the data-loss pass): Save makes the device equal to the model,
and the loader skips profile folders missing from ``profile_info.txt``, key
files with no ``z<N>`` line, unparsable ``config.txt`` lines (and every line
after the first bad one), unknown ``config.txt`` words and names it does not
know. ``profile_store.load_tree`` now returns a ``load_report.LoadReport``
listing them; the model itself is unchanged (the load goldens still pass).
Each fixture tree's report is pinned in ``goldens/load_report/<tree>.json``.
"""

from pathlib import Path

import pytest
from profile_services import service_save
from profile_support import TREE_SOURCES, TREES, check_golden, make_setting

import load_notice
import profile_store
import sync_plan
from device_model import DP_MODEL_DUCKYPAD_PRO
from load_report import LoadReport, LostLine, SkippedPath, SkipReason


REPORT_TREES = {**TREE_SOURCES, 'skipped_items': True}


def _report(root: Path, *, is_dir_for_dp24: bool = True) -> LoadReport:
    return profile_store.load_tree(str(root), is_dir_for_dp24=is_dir_for_dp24).report


def _snapshot(report: LoadReport) -> dict[str, object]:
    return {
        'skipped': [[item.path, item.reason.name] for item in report.skipped],
        'lost_lines': [[line.file, line.line_number, line.text] for line in report.lost_lines],
    }


def _write(root: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode('utf-8'))
    return root


@pytest.mark.parametrize('tree', sorted(REPORT_TREES))
def test_report_matches_golden(tree: str) -> None:
    report = _report(TREES / tree, is_dir_for_dp24=REPORT_TREES[tree])
    check_golden(f'load_report/{tree}.json', _snapshot(report))


@pytest.mark.parametrize('tree', ['pro_typical', 'dp20_typical', 'many_profiles_64', 'empty_card'])
def test_trees_the_app_writes_report_nothing(tree: str) -> None:
    assert _report(TREES / tree, is_dir_for_dp24=REPORT_TREES[tree]).is_empty


def test_saved_tree_reports_nothing(tmp_path: Path) -> None:
    """A tree Save wrote loads back with an empty report: nothing is protected by mistake."""
    loaded = profile_store.load_tree(str(TREES / 'skipped_items'), is_dir_for_dp24=True)
    out = tmp_path / 'out'
    service_save(loaded.profiles, str(out), DP_MODEL_DUCKYPAD_PRO, make_setting())
    assert _report(out).is_empty


def test_unlisted_profile_folder_and_ignored_profile_info_lines(tmp_path: Path) -> None:
    root = _write(
        tmp_path,
        {
            'profile_info.txt': '1 Main\nnope Bad\n70 TooHigh\n\n',
            'profile_Main/config.txt': 'z1 A\n',
            'profile_Main/key1.txt': '',
            'profile_Other/config.txt': 'z1 B\n',
            'profile_TooHigh/config.txt': '',
        },
    )
    report = _report(root)
    assert report.skipped == (
        SkippedPath('profile_Other', SkipReason.UNLISTED_PROFILE),
        SkippedPath('profile_TooHigh', SkipReason.UNLISTED_PROFILE),
    )
    assert report.lost_lines == (
        LostLine('profile_info.txt', 2, 'nope Bad'),
        LostLine('profile_info.txt', 3, '70 TooHigh'),
    )
    assert report.protected_paths == frozenset({'profile_Other', 'profile_TooHigh'})


def test_key_files_without_z_line(tmp_path: Path) -> None:
    root = _write(
        tmp_path,
        {
            'profile_info.txt': '1 P\n',
            'profile_P/config.txt': 'z1 A\n',
            'profile_P/key1.txt': '',
            'profile_P/key1.dsb': '',
            'profile_P/key1-release.txt': '',
            'profile_P/key4.txt': '',
            'profile_P/key4-release.txt': '',
            'profile_P/key4.dsb': '',
            'profile_P/key4-release.dsb': '',
        },
    )
    paths = [item.path for item in _report(root).skipped]
    assert paths == [
        'profile_P/key4-release.dsb',
        'profile_P/key4-release.txt',
        'profile_P/key4.dsb',
        'profile_P/key4.txt',
    ]
    assert {item.reason for item in _report(root).skipped} == {SkipReason.KEY_NOT_LOADED}


def test_bad_config_line_loses_it_and_every_later_line(tmp_path: Path) -> None:
    root = _write(
        tmp_path,
        {
            'profile_info.txt': '1 P\n',
            'profile_P/config.txt': 'z1 A\nBG_COLOR 1 2\nz2 B\nSWCOLOR_1 1 2 3\n',
            'profile_P/key1.txt': '',
            'profile_P/key2.txt': '',
        },
    )
    report = _report(root)
    assert report.lost_lines == (
        LostLine('profile_P/config.txt', 2, 'BG_COLOR 1 2'),
        LostLine('profile_P/config.txt', 3, 'z2 B'),
        LostLine('profile_P/config.txt', 4, 'SWCOLOR_1 1 2 3'),
    )
    # z2 was never read, so key2.txt is kept on the card.
    assert report.skipped == (SkippedPath('profile_P/key2.txt', SkipReason.KEY_NOT_LOADED),)


def test_unknown_config_words_are_lost_lines_but_default_values_are_not(tmp_path: Path) -> None:
    root = _write(
        tmp_path,
        {
            'profile_info.txt': '1 P\n',
            'profile_P/config.txt': 'NEW_FEATURE 1\n\nDIM_UNUSED_KEYS 1\nIS_LANDSCAPE 0\nz1  Spaced  name\n',
            'profile_P/key1.txt': '',
        },
    )
    assert _report(root).lost_lines == (LostLine('profile_P/config.txt', 1, 'NEW_FEATURE 1'),)


def test_unrecognized_names_at_root_and_in_profiles() -> None:
    """Only names the sync would delete (its whitelist) are listed; sub-folders of a profile never are."""
    report = _report(TREES / 'skipped_items')
    assert report.protected_paths == frozenset(
        {
            'config.txt',
            'dpkm_Custom.txt',
            'key9.txt',
            'profile_Extra',
            'profile_Main/config.txt.bak',
            'profile_Main/key7.dsb',
            'profile_Main/key7.txt',
            'profile_Main/key99.txt',
            'profile_Main/keyboard.txt',
            'profile_Main/profile_notes.txt',
        }
    )


def test_sub_folder_does_not_end_the_profile_scan(tmp_path: Path) -> None:
    """A sub-folder that sorts before later files is skipped; the files after it are still protected."""
    root = _write(
        tmp_path,
        {
            'profile_info.txt': '1 P\n',
            'profile_P/config.txt': 'z1 A\n',
            'profile_P/key1.txt': '',
            'profile_P/a_dir/x.txt': '',
            'profile_P/key7.txt': '',
        },
    )
    assert _report(root).protected_paths == frozenset({'profile_P/key7.txt'})


def test_2020_tree_keys_dropped_by_the_layout_conversion_are_kept(tmp_path: Path) -> None:
    """A 2020 tree's key 16 has no Pro slot: it is not in the model, so its files are protected."""
    root = _write(
        tmp_path,
        {
            'profile_info.txt': '1 P\n',
            'profile_P/config.txt': 'z15 Last\nz16 Extra\n',
            'profile_P/key15.txt': '',
            'profile_P/key16.txt': '',
        },
    )
    assert _report(root, is_dir_for_dp24=False).skipped == (
        SkippedPath('profile_P/key16.txt', SkipReason.KEY_NOT_LOADED),
    )
    assert _report(root, is_dir_for_dp24=True).is_empty


def test_legacy_layout_keeps_unloaded_profile_named_folder() -> None:
    """Without profile_info.txt only profile<N>_<name> folders load; profile_named is kept."""
    assert _report(TREES / 'legacy_layout').protected_paths == frozenset({'profile_named'})


def test_legacy_bare_profile_dir_is_kept() -> None:
    """B34 fixed: the skipped 'profile' folder needs no report: the sync never touches it."""
    assert _report(TREES / 'legacy_bare_profile_dir').is_empty
    assert not sync_plan.is_duckypad_file('profile')


# ---------------------------------------------------------------- notice


def test_notice_lists_items_and_lines() -> None:
    text = load_notice.skipped_notice_text(_report(TREES / 'orphan_keys'))
    assert text == (
        'These files and folders on the duckyPad were not loaded. Save keeps them on the device untouched:\n'
        '- profile_Orphans/key3-release.txt (key file with no key in config.txt)\n'
        '- profile_Orphans/key3.txt (key file with no key in config.txt)\n'
        '- profile_Orphans/key5.dsb (key file with no key in config.txt)\n'
        '\n'
        'Backups made by Save hold only what was loaded.'
    )


def test_notice_truncates_long_lists_with_a_count() -> None:
    report = LoadReport(
        skipped=tuple(SkippedPath(f'profile_{n}', SkipReason.UNLISTED_PROFILE) for n in range(5)),
        lost_lines=(LostLine('profile_info.txt', 1, 'x'),),
    )
    text = load_notice.skipped_notice_text(report, limit=2)
    assert '- profile_0 (profile folder not loaded)\n- profile_1 (profile folder not loaded)\n...and 3 more' in text
    assert '- profile_info.txt line 1: x\n\nBackups' in text
    assert 'profile_2' not in text


def test_notice_lists_lost_lines() -> None:
    report = LoadReport(lost_lines=(LostLine('profile_info.txt', 1, 'x'), LostLine('config.txt', 2, 'y')))
    assert load_notice.skipped_notice_text(report) == (
        'These lines could not be read. Save rewrites config.txt and profile_info.txt, '
        'so they will not be written back:\n'
        '- profile_info.txt line 1: x\n'
        '- config.txt line 2: y\n'
        '\n'
        'Backups made by Save hold only what was loaded.'
    )


@pytest.mark.parametrize(('count', 'limit', 'folded'), [(2, 2, ''), (3, 2, '1'), (12, None, ''), (13, None, '1')])
def test_notice_folds_only_past_the_limit(count: int, limit: int | None, folded: str) -> None:
    """Exactly ``limit`` entries fold nothing, one more folds as '...and 1 more'; the default limit is 12."""
    report = LoadReport(skipped=tuple(SkippedPath(f'profile_{n}', SkipReason.UNLISTED_PROFILE) for n in range(count)))
    text = load_notice.skipped_notice_text(report) if limit is None else load_notice.skipped_notice_text(report, limit)
    assert ('more' in text) is bool(folded)
    if folded:
        assert f'\n...and {folded} more\n' in text


def test_notice_title() -> None:
    assert load_notice.NOTICE_TITLE == 'Some files were not loaded'


def test_notice_names_the_reason_for_unrecognized_files() -> None:
    text = load_notice.skipped_notice_text(_report(TREES / 'skipped_items'), limit=100)
    assert '\n- profile_Main/keyboard.txt (not a file this app reads)\n' in text


def test_notice_empty_for_empty_report() -> None:
    assert load_notice.skipped_notice_text(LoadReport()) == ''


def test_notice_is_owed_once_per_load() -> None:
    state = load_notice.SkippedOnLoad()
    assert state.take_notice() == ''
    report = _report(TREES / 'orphan_keys')
    state.loaded(report)
    assert state.take_notice() == load_notice.skipped_notice_text(report)
    assert state.take_notice() == ''
    assert state.report is report
    state.loaded(report)
    assert state.take_notice() != ''
    state.loaded(LoadReport())
    assert state.take_notice() == ''


def test_save_releases_files_the_model_wrote_but_keeps_the_notice_state(tmp_path: Path) -> None:
    state = load_notice.SkippedOnLoad()
    report = LoadReport(
        skipped=(
            SkippedPath('profile_A/key3.txt', SkipReason.KEY_NOT_LOADED),
            SkippedPath('profile_A/key3-release.txt', SkipReason.KEY_NOT_LOADED),
        )
    )
    state.loaded(report)
    backup = _write(tmp_path / 'backup', {'profile_A/key3.txt': 'STRING mine\n'})
    state.synced(str(backup))
    assert state.report.protected_paths == {'profile_A/key3-release.txt'}
    # The notice is still owed: a save without one (the GUI takes it first) does not use it up.
    assert state.take_notice() != ''


def test_save_releases_the_files_it_deleted(tmp_path: Path) -> None:
    # Old key files of a reassigned key that the user agreed to delete (stale_key_files).
    state = load_notice.SkippedOnLoad()
    state.loaded(
        LoadReport(
            skipped=(
                SkippedPath('profile_A/key3-release.txt', SkipReason.KEY_NOT_LOADED),
                SkippedPath('profile_B', SkipReason.UNLISTED_PROFILE),
            )
        )
    )
    state.synced(str(tmp_path), deleted={'profile_A/key3-release.txt'})
    assert state.report.protected_paths == {'profile_B'}


def test_kept_old_key_files_are_forgotten_on_the_next_load() -> None:
    state = load_notice.SkippedOnLoad()
    assert state.kept == frozenset()
    state.keep({'profile_A/key3-release.txt'})
    state.keep({'profile_A/key3-release.dsb'})
    assert state.kept == {'profile_A/key3-release.txt', 'profile_A/key3-release.dsb'}
    state.loaded(LoadReport())
    assert state.kept == frozenset()


def test_unreadable_key_file_is_kept_and_its_config_lines_reported(tmp_path: Path) -> None:
    """B57 fixed: a key file that cannot be read keeps its key out of the model.

    The file is reported as unreadable and the key's other files as not
    loaded (all protected); its config.txt lines are reported as lost lines.
    """
    root = _write(
        tmp_path,
        {
            'profile_info.txt': '1 P\n',
            'profile_P/config.txt': 'z1 A\nSWCOLOR_1 1 2 3\nz2 B\n',
            'profile_P/key1.dsb': '',
            'profile_P/key2.txt': 'STRING b\n',
        },
    )
    (root / 'profile_P' / 'key1.txt').mkdir()
    report = _report(root)
    assert report.skipped == (
        SkippedPath('profile_P/key1.dsb', SkipReason.KEY_NOT_LOADED),
        SkippedPath('profile_P/key1.txt', SkipReason.UNREADABLE),
    )
    assert report.lost_lines == (
        LostLine('profile_P/config.txt', 1, 'z1 A'),
        LostLine('profile_P/config.txt', 2, 'SWCOLOR_1 1 2 3'),
    )
    assert '- profile_P/key1.txt (file could not be read)' in load_notice.skipped_notice_text(report)
