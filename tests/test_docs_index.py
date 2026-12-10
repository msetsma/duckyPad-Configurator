"""The docs index and the AGENTS.md map point at files that exist.

Every doc in `docs/` (and every doc folder but `docs/archive/`) is linked from
`docs/README.md`, and every relative link in that index and every path in the
`AGENTS.md` exists.
"""

import re
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / 'docs'
INDEX = DOCS / 'README.md'

LINK_RE = re.compile(r'\]\(([^)\s]+)\)')
# A backticked repo path: at least one slash, no spaces.
CODE_PATH_RE = re.compile(r'`([\w.-]+(?:/[\w.-]*)+)`')
SCHEME_RE = re.compile(r'^[a-z][a-z0-9+.-]*:', re.IGNORECASE)


def _relative_targets(text: str) -> list[str]:
    targets = (m.group(1).split('#', 1)[0] for m in LINK_RE.finditer(text))
    return [t for t in targets if t and not SCHEME_RE.match(t)]


def _index_links() -> set[Path]:
    text = INDEX.read_text(encoding='utf-8')
    return {(DOCS / t).resolve() for t in _relative_targets(text)}


def test_every_doc_linked_from_index() -> None:
    linked = _index_links()
    missing = [p.name for p in sorted(DOCS.glob('*.md')) if p != INDEX and p.resolve() not in linked]
    for folder in sorted(p for p in DOCS.iterdir() if p.is_dir()):
        if folder.name == 'archive' or not any(folder.glob('*.md')):
            continue  # archive is history; a folder without docs holds assets
        if not any(link == folder.resolve() or folder.resolve() in link.parents for link in linked):
            missing.append(f'{folder.name}/')
    assert not missing, f'not linked from docs/README.md: {missing}'


def test_index_links_exist() -> None:
    text = INDEX.read_text(encoding='utf-8')
    broken = [t for t in _relative_targets(text) if not (DOCS / t).exists()]
    assert not broken, f'broken links in docs/README.md: {broken}'


def test_agents_paths_exist() -> None:
    text = (ROOT / 'AGENTS.md').read_text(encoding='utf-8')
    # A backticked repo path starts at a top-level folder of the repo (`owner/repo` names do not).
    paths = [m.group(1) for m in CODE_PATH_RE.finditer(text) if (ROOT / m.group(1).split('/', 1)[0]).is_dir()]
    paths += _relative_targets(text)
    assert paths, 'no paths found in AGENTS.md'
    broken = [p for p in paths if not (ROOT / p.rstrip('/')).exists()]
    assert not broken, f'AGENTS.md names missing paths: {broken}'
