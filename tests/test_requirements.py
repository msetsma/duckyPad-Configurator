"""Check the runtime dependency lists: pyproject.toml and src/requirements.txt.

``pyproject.toml`` (``[project].dependencies``, locked in ``uv.lock``) is the
list uv installs. ``src/requirements.txt`` ships in the source zip for pip
users and must list the same requirements.

B23: ``hid_op.py`` imports ``win32api`` on Windows, which comes from
``pywin32``. It must be listed with a ``sys_platform == "win32"`` marker so the
same list installs on every OS.

The duckyScript compiler (``dsvm_*``) comes from our DuckStack fork. Its opcodes
and memory map must match the device firmware, so both lists pin a full commit.
"""

import re
from collections.abc import Iterable
from pathlib import Path

import pytest
import tomllib
from packaging.requirements import Requirement


ROOT = Path(__file__).resolve().parent.parent
REQUIREMENTS = ROOT / 'src' / 'requirements.txt'
PYPROJECT = ROOT / 'pyproject.toml'
UNMARKED = {
    'platformdirs',
    'hidapi',
    'psutil',
    'pyinstaller',
    'requests',
    'darkdetect',
    'certifi',
    'mcp',
    'pydantic',
    'duckstack-compiler',
}
COMPILER_URL = re.compile(r'https://github\.com/msetsma/DuckStack/archive/[0-9a-f]{40}\.zip')


def _by_name(specs: Iterable[str]) -> dict[str, Requirement]:
    parsed = [Requirement(spec) for spec in specs]
    return {req.name.lower(): req for req in parsed}


def _requirements_txt() -> dict[str, Requirement]:
    lines = REQUIREMENTS.read_text(encoding='utf-8').splitlines()
    return _by_name(line for line in lines if line.strip() and not line.startswith('#'))


def _pyproject() -> dict[str, Requirement]:
    project = tomllib.loads(PYPROJECT.read_text(encoding='utf-8'))['project']
    return _by_name(project['dependencies'])


SOURCES = {'requirements.txt': _requirements_txt, 'pyproject.toml': _pyproject}


@pytest.mark.parametrize('source', SOURCES)
def test_b23_pywin32_is_listed(source: str) -> None:
    assert 'pywin32' in SOURCES[source]()


@pytest.mark.parametrize('source', SOURCES)
@pytest.mark.parametrize(('sys_platform', 'expected'), [('win32', True), ('linux', False), ('darwin', False)])
def test_b23_pywin32_installs_only_on_windows(source: str, sys_platform: str, expected: bool) -> None:
    marker = SOURCES[source]()['pywin32'].marker
    assert marker is not None
    assert marker.evaluate({'sys_platform': sys_platform}) is expected


@pytest.mark.parametrize('source', SOURCES)
def test_other_requirements_have_no_platform_marker(source: str) -> None:
    unmarked = {name for name, req in SOURCES[source]().items() if req.marker is None}
    assert unmarked == UNMARKED


@pytest.mark.parametrize('source', SOURCES)
def test_compiler_is_pinned_to_a_full_commit(source: str) -> None:
    url = SOURCES[source]()['duckstack-compiler'].url
    assert url is not None
    assert COMPILER_URL.fullmatch(url)


def test_requirements_txt_matches_pyproject() -> None:
    assert {name: str(req) for name, req in _requirements_txt().items()} == {
        name: str(req) for name, req in _pyproject().items()
    }
