"""Golden-file helpers for the services characterization tests.

Set DUCKYPAD_REGEN_GOLDENS=1 to rewrite the goldens from the current code
instead of asserting against them. Regenerate only from unmodified src code,
and review the diff: a changed golden is a behaviour change.
"""

import json
import os
from pathlib import Path


__all__ = ['GOLDEN_DIR', 'assert_golden_bytes', 'assert_golden_json', 'regen_enabled']

GOLDEN_DIR = Path(__file__).resolve().parent.parent / 'fixtures' / 'services'
REGEN_ENV_VAR = 'DUCKYPAD_REGEN_GOLDENS'


def regen_enabled() -> bool:
    """True when goldens should be rewritten instead of checked."""
    return os.environ.get(REGEN_ENV_VAR) == '1'


def assert_golden_bytes(name: str, data: bytes) -> None:
    """Compare data with the golden file byte-for-byte, or rewrite it."""
    path = GOLDEN_DIR / name
    if regen_enabled():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return
    assert path.is_file(), f'missing golden {name}; run with {REGEN_ENV_VAR}=1'
    assert data == path.read_bytes(), f'golden mismatch: {name}'


def assert_golden_json(name: str, value: object) -> None:
    """Serialize value deterministically and compare it with the golden."""
    text = json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True) + '\n'
    assert_golden_bytes(name, text.encode('utf-8'))
