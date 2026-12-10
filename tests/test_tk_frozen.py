"""Owner decision D16: the Tk UI gets no changes.

Every file under ``src/dpconfig/entrypoints/tk/`` and ``src/duckypad_config.py``
is hashed (sha256 of its bytes with CRLF turned into LF) into the checked-in
manifest ``tests/fixtures/tk_frozen.sha256``. The test fails on any added,
removed or changed file. Set ``DUCKYPAD_REGEN_GOLDENS=1`` to rewrite the
manifest, only after the owner approved the change.
"""

import hashlib
import os
from pathlib import Path


REPO = Path(__file__).resolve().parent.parent
SRC = REPO / 'src'
TK_DIR = SRC / 'dpconfig' / 'entrypoints' / 'tk'
ENTRY_SHIM = SRC / 'duckypad_config.py'
MANIFEST = REPO / 'tests' / 'fixtures' / 'tk_frozen.sha256'
REGEN_ENV = 'DUCKYPAD_REGEN_GOLDENS'
SKIP_DIRS = frozenset({'__pycache__'})


def _frozen_files() -> list[Path]:
    """The Tk package files (without bytecode caches) and the entry shim."""
    tk_files = [
        path
        for path in TK_DIR.rglob('*')
        if path.is_file() and not SKIP_DIRS.intersection(path.relative_to(TK_DIR).parts)
    ]
    return sorted([*tk_files, ENTRY_SHIM])


def _digest(path: Path) -> str:
    data = path.read_bytes().replace(b'\r\n', b'\n')
    return hashlib.sha256(data).hexdigest()


def _manifest_text() -> str:
    lines = [f'{_digest(path)}  {path.relative_to(REPO).as_posix()}' for path in _frozen_files()]
    return '\n'.join(lines) + '\n'


def _parse(text: str) -> dict[str, str]:
    entries = (line.split('  ', 1) for line in text.splitlines() if line.strip())
    return {name: digest for digest, name in entries}


def test_tk_ui_is_frozen() -> None:
    """D16: no Tk UI file is added, removed or changed without the owner."""
    current = _manifest_text()
    if os.environ.get(REGEN_ENV) == '1':
        MANIFEST.write_bytes(current.encode('utf-8'))
        return
    assert MANIFEST.is_file(), f'missing {MANIFEST.name}; run with {REGEN_ENV}=1'
    expected = _parse(MANIFEST.read_bytes().decode('utf-8'))
    actual = _parse(current)
    diff = {
        'added': sorted(actual.keys() - expected.keys()),
        'removed': sorted(expected.keys() - actual.keys()),
        'changed': sorted(name for name in actual.keys() & expected.keys() if actual[name] != expected[name]),
    }
    assert actual == expected, (
        'owner decision D16 freezes the Tk UI; if the owner approved this change, '
        f'regenerate with {REGEN_ENV}=1. {diff}'
    )
