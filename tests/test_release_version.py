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

import _zip_source
from dpconfig.domain.version_order import version_key


SRC = Path(__file__).resolve().parent.parent / 'src'
MAIN = SRC / 'duckypad_config.py'
VERSION_LINE = re.compile(r'^(\d+\.\d+\.\d+(?:-[0-9A-Za-z.]+)?)$')
SCRAPE_MARKER = 'THIS_VERSION_NUMBER ='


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
    for node in ast.parse(_source()).body:
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            return node.value.value
    pytest.fail('changelog string not found')


def _changelog_versions() -> list[str]:
    doc = _changelog()
    return [m.group(1) for line in doc.splitlines() if (m := VERSION_LINE.match(line))]


def test_b25_no_merge_conflict_markers() -> None:
    markers = [
        line for line in _source().splitlines() if line.startswith(('<<<<<<<', '>>>>>>>', '=======')) and line.strip()
    ]
    assert markers == []


def test_b25_version_matches_latest_changelog_entry() -> None:
    versions = _changelog_versions()
    assert versions[-1] == '5.0.0-alpha.1'
    assert _version_constant() == versions[-1]


def test_b25_build_scripts_scrape_the_version() -> None:
    assert _source().count(SCRAPE_MARKER) == 1
    assert _zip_source.read_version(_source()) == _version_constant()


def test_the_version_is_a_valid_release_tag() -> None:
    """The release workflow tags ``v<version>``; ``version_key`` must sort it (B44)."""
    assert version_key(_version_constant()) > version_key('4.0.3')


def test_b91_only_one_scrape_exists() -> None:
    scrapers = [path.name for path in SRC.glob('_*.py') if SCRAPE_MARKER in path.read_text(encoding='utf-8')]
    assert scrapers == ['_zip_source.py']
