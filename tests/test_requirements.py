"""Check the runtime dependencies: ``[project].dependencies`` in ``pyproject.toml``, locked in ``uv.lock``.

B23: ``hid_op.py`` imports ``win32api`` on Windows, which comes from
``pywin32``. It must be listed with a ``sys_platform == "win32"`` marker so the
same list installs on every OS.

The duckyScript compiler (``dsvm_*``) comes from our DuckStack fork. Its opcodes
and memory map must match the device firmware, so the list pins a full commit.
"""

import re
from collections.abc import Iterable
from pathlib import Path

import pytest
import tomllib
from packaging.requirements import Requirement


ROOT = Path(__file__).resolve().parent.parent
PYPROJECT = ROOT / 'pyproject.toml'
UNMARKED = {
    'platformdirs',
    'hidapi',
    'psutil',
    'pyinstaller',
    'requests',
    'certifi',
    'mcp',
    'pydantic',
    'duckstack-compiler',
}
COMPILER_URL = re.compile(r'https://github\.com/msetsma/DuckStack/archive/[0-9a-f]{40}\.zip')


def _by_name(specs: Iterable[str]) -> dict[str, Requirement]:
    parsed = [Requirement(spec) for spec in specs]
    return {req.name.lower(): req for req in parsed}


def _pyproject() -> dict[str, Requirement]:
    project = tomllib.loads(PYPROJECT.read_text(encoding='utf-8'))['project']
    return _by_name(project['dependencies'])


def test_b23_pywin32_is_listed() -> None:
    assert 'pywin32' in _pyproject()


@pytest.mark.parametrize(('sys_platform', 'expected'), [('win32', True), ('linux', False), ('darwin', False)])
def test_b23_pywin32_installs_only_on_windows(sys_platform: str, expected: bool) -> None:
    marker = _pyproject()['pywin32'].marker
    assert marker is not None
    assert marker.evaluate({'sys_platform': sys_platform}) is expected


def test_other_requirements_have_no_platform_marker() -> None:
    unmarked = {name for name, req in _pyproject().items() if req.marker is None}
    assert unmarked == UNMARKED


def test_compiler_is_pinned_to_a_full_commit() -> None:
    url = _pyproject()['duckstack-compiler'].url
    assert url is not None
    assert COMPILER_URL.fullmatch(url)
