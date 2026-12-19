"""Private issue data of beads cannot be committed to this public repo by accident."""

import json
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parent.parent

PRIVATE_PATHS = (
    '.beads/embeddeddolt/dpc/data',
    '.beads/backup/issues.jsonl',
    '.beads/issues.jsonl',
    '.beads/issues.jsonl.gz',
    '.beads/events.jsonl',
    '.beads/interactions.jsonl',
    'issues.jsonl',
    'issues.jsonl.gz',
)


def _git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(['git', *args], cwd=ROOT, capture_output=True, text=True, check=False)


@pytest.mark.parametrize('path', PRIVATE_PATHS)
def test_issue_data_is_ignored(path: str) -> None:
    result = _git('check-ignore', '--no-index', '--quiet', path)
    assert result.returncode == 0, f'git does not ignore {path}: {result.stderr}'


def test_issue_data_is_not_tracked() -> None:
    """An ignore rule does not stop `git add --force`."""
    result = _git('ls-files', '--', *PRIVATE_PATHS)
    assert result.returncode == 0, result.stderr
    assert not result.stdout, f'private issue data is tracked: {result.stdout}'


def test_only_beads_config_is_tracked() -> None:
    result = _git('ls-files', '.beads')
    assert result.returncode == 0, result.stderr
    allowed = {'.gitignore', 'PRIME.md', 'README.md', 'config.yaml', 'metadata.json'}
    assert {line.removeprefix('.beads/') for line in result.stdout.splitlines()} <= allowed


def test_session_hook_omits_memories() -> None:
    """Without `--no-memories`, `bd prime` creates a database that blocks `bd bootstrap`."""
    settings = json.loads((ROOT / '.claude/settings.json').read_text(encoding='utf-8'))
    commands = [
        hook['command']
        for group in settings['hooks']['SessionStart']
        for hook in group['hooks']
        if 'bd prime' in hook['command']
    ]
    assert commands
    assert all('--no-memories' in command for command in commands)
