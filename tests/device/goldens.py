"""Golden-file helper for the device tests.

Set DUCKYPAD_REGEN_GOLDENS=1 to rewrite goldens from the current src code
instead of asserting against them. Goldens are JSON with sorted keys and LF
line endings so they are byte-identical on every platform.
"""

import json
import os
from collections.abc import Sequence
from pathlib import Path


__all__ = ['GOLDEN_DIR', 'assert_golden', 'local_tree', 'normalize_path_packets', 'split_transactions']

GOLDEN_DIR = Path(__file__).resolve().parent.parent / 'fixtures' / 'device'
_PATH_OPCODES = {14, 17, 18, 19, 33}
_CONTINUATION_OPCODES = {15, 16}


def _regen() -> bool:
    return os.environ.get('DUCKYPAD_REGEN_GOLDENS') == '1'


def assert_golden(name: str, data: object) -> None:
    """Compare ``data`` with tests/fixtures/device/<name>.json (or rewrite it when regenerating)."""
    text = json.dumps(data, indent=1, sort_keys=True) + '\n'
    path = GOLDEN_DIR / f'{name}.json'
    if _regen():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode('utf-8'))
        return
    assert path.is_file(), f'missing golden {path}; run with DUCKYPAD_REGEN_GOLDENS=1'
    assert path.read_bytes().decode('utf-8') == text, f'golden mismatch: {path.name}'


def local_tree(root: Path) -> dict[str, str]:
    """Every file under ``root`` as {posix relative path: hex bytes}, sorted."""
    files = sorted(p for p in root.rglob('*') if p.is_file())
    return {p.relative_to(root).as_posix(): p.read_bytes().hex() for p in files}


def normalize_path_packets(packets: Sequence[str]) -> list[str]:
    """Replace backslash (0x5c) by '/' in path-carrying requests so goldens match on every OS.

    On Windows os.path.join puts a backslash into HID paths (tech-debt B47); the
    raw separator is locked separately by test_file_ops.
    """
    result = []
    for hex_packet in packets:
        raw = bytes.fromhex(hex_packet)
        if raw[2] in _PATH_OPCODES:
            raw = raw[:3] + raw[3:].replace(b'\x5c', b'/')
        result.append(raw.hex())
    return result


def split_transactions(packets: Sequence[str]) -> list[list[str]]:
    """Group request packets per file op: WRITE_FILE and CLOSE_FILE belong to the open before them."""
    groups: list[list[str]] = []
    for hex_packet in packets:
        if groups and bytes.fromhex(hex_packet)[2] in _CONTINUATION_OPCODES:
            groups[-1].append(hex_packet)
        else:
            groups.append([hex_packet])
    return groups
