"""Every tracked text file uses LF line endings, except files marked ``-text`` in ``.gitattributes``.

The app writes UTF-8 with LF on every OS, and so does the repo: a file saved with CRLF on
Windows shows up as a whole-file rewrite in review.
"""

import shutil
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
GIT = shutil.which('git') or 'git'


def _crlf_files() -> list[str]:
    listing = subprocess.run(
        [GIT, 'ls-files', '--eol'], cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout.splitlines()
    bad = []
    for line in listing:
        info, _, path = line.partition('\t')
        index_eol, worktree_eol, attr = info.split(maxsplit=2)
        if 'attr/-text' in attr:
            continue
        if index_eol in ('i/crlf', 'i/mixed') or worktree_eol in ('w/crlf', 'w/mixed'):
            bad.append(path)
    return bad


def test_text_files_use_lf() -> None:
    bad = _crlf_files()
    assert not bad, f'CRLF line endings (convert to LF): {bad}'
