"""Local-only check: recompiling real saved profiles reproduces their .dsb files.

Point `DUCKYPAD_REAL_CORPUS` at a profile tree written by the app (a device
drive, a local folder, or one backup under
`<app data>/dekuNukem/duckypad_config/profile_backups/`). Every `key<N>.txt` /
`key<N>-release.txt` with a sibling `.dsb` is compiled through the Save path
(`make_final_script` with the folder's `config.txt` `ab`/`dr` flags, the nearest
`user_header.txt` as USE_UH, and the built-in fallback stdlib as USE_STDLIB)
and must reproduce the `.dsb` bytes exactly.

`.dsb` files embed whatever stdlib the saving PC had cached, so scripts that use
USE_STDLIB may differ from the built-in fallback; set `DUCKYPAD_REAL_STDLIB` to
a `dpds_stdlib_<time>.txt` file to compile with that copy instead.

The corpus is private user data: it is only read in place, never copied, and
failures name files by relative path only. Skipped when the variable is unset,
so CI never runs it.
"""

import logging
import os
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import pytest
from compiler.compiler_harness import (
    DEFAULT_STDLIB_LINES,
    KeyFlags,
    fresh_compiler_state,
    read_header_lines,
    read_script_text,
    save_compile_one,
)


__all__ = ['fresh_compiler_state']

REAL_CORPUS_ENV = 'DUCKYPAD_REAL_CORPUS'
REAL_STDLIB_ENV = 'DUCKYPAD_REAL_STDLIB'
KEY_FILE = re.compile(r'key(\d+)(-release)?\.txt')
HEADER_NAME = 'user_header.txt'
LOGGER = logging.getLogger(__name__)

local_only = pytest.mark.skipif(
    not os.environ.get(REAL_CORPUS_ENV), reason=f'local-only: set {REAL_CORPUS_ENV} to a saved profile tree'
)


@dataclass(frozen=True)
class CorpusCase:
    """One saved script and the inputs the Save path used for it."""

    script: Path
    dsb: Path
    header: Path | None
    flags: KeyFlags


def _find_header(folder: Path, root: Path) -> Path | None:
    for candidate in (folder, *folder.parents):
        header = candidate / HEADER_NAME
        if header.is_file():
            return header
        if candidate == root:
            break
    return None


def _read_flags(folder: Path, key_number: int) -> KeyFlags:
    config = folder / 'config.txt'
    if not config.is_file():
        return KeyFlags()
    abort = dont_repeat = False
    for line in config.read_bytes().decode('utf-8', errors='replace').splitlines():
        parts = ' '.join(line.split()).split(' ', 1)
        if len(parts) != 2 or not parts[1].isdigit() or int(parts[1]) != key_number:
            continue
        abort = abort or parts[0].startswith('ab')
        dont_repeat = dont_repeat or parts[0].startswith('dr')
    return KeyFlags(allow_abort=abort, dont_repeat=dont_repeat)


def _collect_cases(root: Path) -> list[CorpusCase]:
    cases = []
    for script in sorted(root.rglob('key*.txt')):
        match = KEY_FILE.fullmatch(script.name)
        dsb = script.with_suffix('.dsb')
        if match is None or not dsb.is_file():
            continue
        flags = _read_flags(script.parent, int(match.group(1)))
        cases.append(CorpusCase(script, dsb, _find_header(script.parent, root), flags))
    return cases


def _stdlib_lines() -> Sequence[str]:
    override = os.environ.get(REAL_STDLIB_ENV)
    if override:
        return read_header_lines(Path(override))
    return DEFAULT_STDLIB_LINES


def _reproduces(case: CorpusCase, stdlib: Sequence[str]) -> bool:
    header = read_header_lines(case.header) if case.header else []
    outcome = save_compile_one(read_script_text(case.script), header, case.flags, stdlib)
    if outcome.get('is_success') is not True:
        return False
    return outcome['dsb_hex'] == case.dsb.read_bytes().hex()


@local_only
@pytest.mark.usefixtures('fresh_compiler_state')
def test_real_corpus_reproduces_saved_dsb() -> None:
    root = Path(os.environ[REAL_CORPUS_ENV])
    cases = _collect_cases(root)
    assert cases, f'no key*.txt with a sibling .dsb under {REAL_CORPUS_ENV}'
    stdlib = _stdlib_lines()
    mismatched = [case.script.relative_to(root).as_posix() for case in cases if not _reproduces(case, stdlib)]
    matched = len(cases) - len(mismatched)
    LOGGER.info('real corpus: %d/%d scripts reproduce their .dsb', matched, len(cases))
    assert not mismatched, f'{matched}/{len(cases)} matched; mismatched: {mismatched}'
