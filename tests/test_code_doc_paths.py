"""Every ``docs/...`` path that code or a test names exists.

Code shows some docs to users (``service_layer.flash`` points at the recovery steps of
``docs/firmware-update.md``), so deleting a doc can narrow a feature. This check fails first.
"""

import re
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
DOC_PATH_RE = re.compile(r'docs/[\w./-]+\.md')
SOURCES = ('src', 'tests', 'tools', 'app/src', 'app/src-tauri/src', 'app/shots')
SUFFIXES = {'.py', '.ts', '.tsx', '.rs', '.mjs'}


def _named_docs() -> dict[str, list[str]]:
    named: dict[str, list[str]] = {}
    for top in SOURCES:
        for path in (ROOT / top).rglob('*'):
            if path.suffix not in SUFFIXES or 'node_modules' in path.parts or path.name == Path(__file__).name:
                continue
            for doc in DOC_PATH_RE.findall(path.read_text(encoding='utf-8', errors='replace')):
                named.setdefault(doc.rstrip('.'), []).append(path.relative_to(ROOT).as_posix())
    return named


def test_code_names_existing_docs() -> None:
    named = _named_docs()
    assert 'docs/firmware-update.md' in named, 'the scan no longer sees the flash recovery pointer'
    missing = {doc: users for doc, users in named.items() if not (ROOT / doc).is_file()}
    assert not missing, f'code names docs that do not exist: {missing}'
