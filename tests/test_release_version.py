"""Check the app version string that the build scripts scrape (B25).

The build scripts read ``src/duckypad_config.py`` as text, so this test reads it
as text too and parses it with ``ast``, without importing it. The changelog is the bare string after its imports;
``THIS_VERSION_NUMBER`` must match the latest changelog entry, and the changelog
must hold no leftover merge-conflict markers.
"""

import ast
import re
from pathlib import Path

import pytest


SRC = Path(__file__).resolve().parent.parent / 'src'
MAIN = SRC / 'duckypad_config.py'
BUILD_SCRIPTS = ('_build_windows.py', '_build_mac_pyinstaller.py', '_zip_source.py')
VERSION_LINE = re.compile(r'^(\d+\.\d+\.\d+)\b')
SCRAPE_MARKER = 'THIS_VERSION_NUMBER ='
SCRAPE_EXPR = """line.replace('\\n', '').replace('\\r', '').split("'")[-2]"""


def _source() -> str:
    return MAIN.read_text(encoding='utf-8')


def _version_constant() -> str:
    for node in ast.parse(_source()).body:
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == 'THIS_VERSION_NUMBER' for t in node.targets
        ):
            assert isinstance(node.value, ast.Constant)
            assert isinstance(node.value.value, str)
            return node.value.value
    pytest.fail('THIS_VERSION_NUMBER not found')


def _changelog() -> str:
    # The changelog is the first bare string statement (it follows the imports).
    for node in ast.parse(_source()).body:
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            return node.value.value
    pytest.fail('changelog string not found')


def _changelog_versions() -> list[str]:
    doc = _changelog()
    return [m.group(1) for line in doc.splitlines() if (m := VERSION_LINE.match(line))]


def _scrape_like_build_scripts() -> list[str]:
    return [
        line.replace('\n', '').replace('\r', '').split("'")[-2]
        for line in _source().splitlines(keepends=True)
        if SCRAPE_MARKER in line
    ]


def test_b25_no_merge_conflict_markers() -> None:
    markers = [
        line for line in _source().splitlines() if line.startswith(('<<<<<<<', '>>>>>>>', '=======')) and line.strip()
    ]
    assert markers == []


def test_b25_version_matches_latest_changelog_entry() -> None:
    versions = _changelog_versions()
    assert versions[-1] == '4.0.3'
    assert _version_constant() == versions[-1]


def test_b25_build_scripts_scrape_the_version() -> None:
    assert _scrape_like_build_scripts() == [_version_constant()]


@pytest.mark.parametrize('script', BUILD_SCRIPTS)
def test_build_scripts_use_the_scrape_rule_tested_here(script: str) -> None:
    text = (SRC / script).read_text(encoding='utf-8')
    assert f'"{SCRAPE_MARKER}" in line' in text
    assert SCRAPE_EXPR in text
