"""The seeded run folder of each eval task, built once per test process and copied for each test."""

import shutil
import tempfile
from dataclasses import replace
from functools import cache
from pathlib import Path

import scoring
from eval_tasks import TASKS
from scoring import RunDir


__all__ = ['BY_ID', 'seeded']

BY_ID = {t.id: t for t in TASKS}
_SEEDS = tempfile.TemporaryDirectory(prefix='eval_seeds_', ignore_cleanup_errors=True)  # deleted at exit


@cache
def _template(task_id: str) -> RunDir:
    """The seed through the server's own tools, as a real eval run makes it. No test writes in this folder."""
    return scoring.seed(BY_ID[task_id], scoring.make_run_dir(Path(_SEEDS.name) / task_id))


def seeded(tmp_path: Path, task_id: str) -> RunDir:
    """A test's own copy of the seed of ``task_id``; the snapshots in it hold paths relative to the run folder."""
    template = _template(task_id)
    return replace(template, base=Path(shutil.copytree(template.base, tmp_path / 'run')))
