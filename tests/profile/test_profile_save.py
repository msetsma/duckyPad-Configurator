"""Characterization of the Save path (compile_service + profile_store) for every fixture tree.

Each golden holds the full output tree (relative path -> sha256, size, and the
text or hex content) plus the in-memory model after the save. Goldens:
tests/fixtures/profile/goldens/save/<tree>__<target>.json, one per tree and
target: since B54 every text file is UTF-8 with LF, so the bytes do not depend
on the locale or the OS. A tree with non-ASCII text (``locales_for_tree``) also
runs under an emulated Windows (cp1252) locale and this machine's own locale and
newline, compared byte for byte; the locale cannot change an ASCII tree's output.
"""

from pathlib import Path

import pytest
from profile_support import TARGETS, TREE_SOURCES, SaveCase, check_golden, locales_for_tree, save_case_snapshot


CASES = [SaveCase(tree, target, name) for tree in TREE_SOURCES for target in TARGETS for name in locales_for_tree(tree)]


def _case_id(case: SaveCase) -> str:
    return f'{case.tree}-{case.target}-{case.locale_name}'


@pytest.mark.parametrize('case', CASES, ids=_case_id)
def test_saved_tree_matches_golden(case: SaveCase, tmp_path: Path) -> None:
    # The golden is recorded under the UTF-8 locale; the others only compare.
    snapshot = save_case_snapshot(case, tmp_path / 'out')
    check_golden(case.golden_name, snapshot, writable=case.locale_name == 'utf8')
