"""Characterization of the Save path (compile_service + profile_store) for every fixture tree.

Each golden holds the full output tree (relative path -> sha256, size, and the
text or hex content) plus the in-memory model after the save. Goldens:
tests/fixtures/profile/goldens/save/<tree>__<target>__<platform>.json.
"""

from pathlib import Path

import pytest
from profile_support import TARGETS, TREE_SOURCES, SaveCase, check_golden, native_emulation_name, save_case_snapshot


POSIX_CASES = [SaveCase(tree, target) for tree in TREE_SOURCES for target in TARGETS]
# Windows emulation: cp1252 locale and CRLF in profile_info.txt / user_header.txt.
WINDOWS_CASES = [
    SaveCase(tree, target, 'windows_cp1252') for tree in ('pro_typical', 'non_ascii') for target in TARGETS
]
NATIVE_CASES = [SaveCase(tree, target, 'native') for tree in TREE_SOURCES if tree != 'non_ascii' for target in TARGETS]


def _case_id(case: SaveCase) -> str:
    return f'{case.tree}-{case.target}-{case.platform_name}'


@pytest.mark.parametrize('case', POSIX_CASES + WINDOWS_CASES, ids=_case_id)
def test_saved_tree_matches_golden(case: SaveCase, tmp_path: Path) -> None:
    check_golden(case.golden_name, save_case_snapshot(case, tmp_path / 'out'))


@pytest.mark.parametrize('case', NATIVE_CASES, ids=_case_id)
def test_native_save_matches_posix_golden(case: SaveCase, tmp_path: Path) -> None:
    """With real platform defaults, ASCII trees save the posix bytes (newlines folded)."""
    posix = SaveCase(case.tree, case.target)
    check_golden(posix.golden_name, save_case_snapshot(case, tmp_path / 'out'), writable=False)


@pytest.mark.parametrize('target', sorted(TARGETS))
def test_native_save_of_non_ascii_matches_its_emulation(target: str, tmp_path: Path) -> None:
    """Real platform defaults on non-ASCII names save the bytes of the matching emulated platform."""
    emulated = native_emulation_name()
    if emulated is None:
        pytest.skip('this machine matches neither emulated platform')
    snapshot = save_case_snapshot(SaveCase('non_ascii', target, 'native'), tmp_path / 'out', fold_native_newlines=False)
    check_golden(SaveCase('non_ascii', target, emulated).golden_name, snapshot, writable=False)
