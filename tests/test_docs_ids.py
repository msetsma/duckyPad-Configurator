"""Bug and feature IDs in the repo stay below the "next free" IDs the docs name.

`docs/tech-debt.md` and `docs/roadmap.md` each name the next free ID. A
B<n> or F<n> at or above it means a new ID was used without moving that line,
so two bugs or features could end up with the same label.
"""

import re
from collections.abc import Iterator
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent

NEXT_BUG_RE = re.compile(r'Next free ID: B(\d+)\b')
NEXT_FEATURE_RE = re.compile(r'Next free ID: F(\d+)\b')
# Word boundaries keep hex (`0xB1`) and longer words (`SUB12`) out.
BUG_RE = re.compile(r'\bB(\d+)\b')
FEATURE_RE = re.compile(r'\bF(\d+)\b')

BUG_ID_GLOBS = (
    ('docs', '**/*.md'),
    ('lat.md', '**/*.md'),
    ('src', '**/*.py'),
    ('tests', '**/*.py'),
    ('tools', '**/*.py'),
    ('app/src', '**/*.ts'),
    ('app/src', '**/*.tsx'),
    ('app/src-tauri/src', '**/*.rs'),
)
FEATURE_ID_FILES = ('docs/roadmap.md', 'docs/archive/features-shipped.md')


def _next_free(path: str, pattern: re.Pattern[str]) -> int:
    match = pattern.search((ROOT / path).read_text(encoding='utf-8'))
    assert match is not None, f'{path} names no next free ID'
    return int(match.group(1))


def _lines(path: Path) -> Iterator[tuple[int, str]]:
    text = path.read_text(encoding='utf-8', errors='replace')
    yield from enumerate(text.splitlines(), start=1)


def _too_high(paths: Iterator[Path], pattern: re.Pattern[str], limit: int) -> list[str]:
    hits = []
    for path in paths:
        for number, line in _lines(path):
            if 'Next free ID:' in line:
                continue
            hits.extend(
                f'{path.relative_to(ROOT).as_posix()}:{number}: {m.group(0)}'
                for m in pattern.finditer(line)
                if int(m.group(1)) >= limit
            )
    return hits


def _bug_id_files() -> Iterator[Path]:
    for folder, glob in BUG_ID_GLOBS:
        base = ROOT / folder
        if base.is_dir():
            yield from (p for p in base.glob(glob) if 'node_modules' not in p.parts)


def test_bug_ids_below_next_free() -> None:
    limit = _next_free('docs/tech-debt.md', NEXT_BUG_RE)
    hits = _too_high(_bug_id_files(), BUG_RE, limit)
    assert not hits, f'bug IDs at or above next free B{limit}: {hits}'


def test_feature_ids_below_next_free() -> None:
    limit = _next_free('docs/roadmap.md', NEXT_FEATURE_RE)
    files = (ROOT / name for name in FEATURE_ID_FILES)
    hits = _too_high(files, FEATURE_RE, limit)
    assert not hits, f'feature IDs at or above next free F{limit}: {hits}'
