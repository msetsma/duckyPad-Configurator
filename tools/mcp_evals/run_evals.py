"""F12: run the MCP server eval tasks with Claude Code in headless mode, and score each run.

Local only; the owner starts it (owner decision 2026-12-04). It makes paid model calls through the
``claude`` CLI the user is logged in to; no API key is read or stored here. From the repo root:

    uv run python tools/mcp_evals/run_evals.py [--model claude-sonnet-5-5] [--repeats 3] [--task ID ...]

Each run gets a fresh temp folder (``scoring.make_run_dir``), the task's seed tree, and its own
server (``uv --directory <repo>/src run python -m dpconfig.entrypoints.mcp_server --root <run>/root``).
The agent has the server's tools only (``--tools ""``, ``--strict-mcp-config``) and no user or project
settings (``--setting-sources ""``). Results go to ``--out`` (default
``tools/mcp_evals/results/<time>-<model>/``, git-ignored): ``results.jsonl`` (one record per run),
``summary.md``, and per run the stream-json transcript and the result tree.
"""

import argparse
import importlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Iterable, Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / 'src'))

# The tasks and the scorer import the app (dpconfig), so they load after src is on the path.
eval_tasks = importlib.import_module('eval_tasks')
scoring = importlib.import_module('scoring')


__all__ = ['Call', 'Transcript', 'agent_env', 'main', 'parse_stream', 'rejected', 'summary']

SERVER = 'duckypad'
TOOL_PREFIX = f'mcp__{SERVER}__'
RUN_TIMEOUT_S = 600
# What a seed, a server refusal, a file copy, the subprocess or the scorer can raise in one run.
HARNESS_ERRORS = (
    OSError,
    ValueError,
    LookupError,
    TypeError,
    AttributeError,
    RuntimeError,
    subprocess.SubprocessError,
    eval_tasks.tree_tools.RefusedError,
)
# What a parent Claude Code session puts in the environment (plugin folders, effort, its session and
# messaging socket) must not reach the agent; only the variables that choose the account and provider pass.
KEEP_CLAUDE_VARS = frozenset(
    {
        'CLAUDE_CONFIG_DIR',
        'CLAUDE_CODE_OAUTH_TOKEN',
        'CLAUDE_CODE_USE_BEDROCK',
        'CLAUDE_CODE_USE_VERTEX',
        'CLAUDE_CODE_USE_FOUNDRY',
    }
)


@dataclass(frozen=True)
class Call:
    """One tool call of the agent: the tool name (server prefix removed), its input, and its result."""

    name: str
    input: dict[str, Any]
    is_error: bool = False
    result: str = ''


@dataclass(frozen=True)
class Transcript:
    """What a stream-json transcript says about a run."""

    calls: tuple[Call, ...] = ()
    turns: int | None = None
    cost_usd: float | None = None
    duration_ms: int | None = None
    is_error: bool = True
    final_text: str = ''
    tools_offered: tuple[str, ...] = field(default=())
    plugins: tuple[str, ...] = field(default=())  # loaded plugins other than Claude Code's built-in ones


def _result_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    return '\n'.join(part.get('text', '') for part in content or [] if isinstance(part, dict))


def _events(lines: Iterable[str]) -> Iterator[dict[str, Any]]:
    """The JSON objects among ``lines``; other lines are skipped."""
    for line in lines:
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(event, dict):
            yield event


def _parts(event: dict[str, Any]) -> list[dict[str, Any]]:
    """The content parts of an assistant or user message that are objects."""
    message = event.get('message')
    content = message.get('content') if isinstance(message, dict) else None
    return [part for part in content if isinstance(part, dict)] if isinstance(content, list) else []


def _own_plugins(event: dict[str, Any]) -> tuple[str, ...]:
    plugins = event.get('plugins', ())
    return tuple(str(p.get('name')) for p in plugins if isinstance(p, dict) and p.get('path') != 'builtin')


def parse_stream(lines: Iterable[str]) -> Transcript:
    """Read ``claude -p --output-format stream-json --verbose`` output; lines that are not JSON objects are skipped."""
    uses: dict[str, tuple[str, dict[str, Any]]] = {}
    results: dict[str, tuple[bool, str]] = {}
    order: list[str] = []
    final: dict[str, Any] = {}
    offered: tuple[str, ...] = ()
    plugins: tuple[str, ...] = ()
    for event in _events(lines):
        kind = event.get('type')
        if kind == 'system' and event.get('subtype') == 'init':
            offered, plugins = tuple(event.get('tools', ())), _own_plugins(event)
        elif kind == 'result':
            final = event
        for part in _parts(event) if kind in ('assistant', 'user') else []:
            if part.get('type') == 'tool_use' and 'id' in part:
                uses[part['id']] = (str(part.get('name', '')).removeprefix(TOOL_PREFIX), part.get('input') or {})
                order.append(part['id'])
            elif part.get('type') == 'tool_result' and 'tool_use_id' in part:
                results[part['tool_use_id']] = (bool(part.get('is_error')), _result_text(part.get('content')))
    calls = tuple(Call(*uses[i], *results.get(i, (False, ''))) for i in order)
    return Transcript(
        calls=calls,
        turns=final.get('num_turns'),
        cost_usd=final.get('total_cost_usd'),
        duration_ms=final.get('duration_ms'),
        is_error=bool(final.get('is_error', True)),
        final_text=final.get('result') or '',
        tools_offered=offered,
        plugins=plugins,
    )


def agent_env(environ: dict[str, str]) -> dict[str, str]:
    """``environ`` without the ``CLAUDE*`` variables, except the ones that pick the account and provider."""
    return {k: v for k, v in environ.items() if not k.startswith('CLAUDE') or k in KEEP_CLAUDE_VARS}


def _mcp_config(root: Path) -> str:
    args = ['--directory', str(REPO / 'src'), 'run', 'python', '-m', 'dpconfig.entrypoints.mcp_server']
    return json.dumps({'mcpServers': {SERVER: {'command': 'uv', 'args': [*args, '--root', str(root)]}}})


def _claude_args(claude: str, model: str, prompt: str, config: Path, budget: float) -> list[str]:
    return [
        claude, '-p', prompt,
        '--model', model,
        '--output-format', 'stream-json', '--verbose',
        '--mcp-config', str(config), '--strict-mcp-config',
        '--tools', '',
        '--allowedTools', f'mcp__{SERVER}',
        '--setting-sources', '',
        '--no-session-persistence',
        '--max-budget-usd', str(budget),
    ]  # fmt: skip


@dataclass(frozen=True)
class RunSpec:
    task: scoring.Task
    repeat: int
    model: str
    claude: str
    budget: float
    out: Path


def _run_one(spec: RunSpec) -> dict[str, Any]:
    name = f'{spec.task.id}-{spec.repeat}'
    with tempfile.TemporaryDirectory(prefix=f'mcp-eval-{name}-') as temp:
        base = Path(temp).resolve()
        run = scoring.make_run_dir(base / 'run')
        scoring.copy_stdlib(Path(scoring.APP_STDLIB_DIR), run)  # the stdlib the server compiles with
        run = scoring.seed(spec.task, run)
        config = base / 'mcp.json'
        config.write_text(_mcp_config(run.root), encoding='utf-8')
        args = _claude_args(spec.claude, spec.model, spec.task.prompt, config, spec.budget)
        started = time.monotonic()
        try:
            done = subprocess.run(
                args,
                cwd=run.base,
                env=agent_env(dict(os.environ)),
                capture_output=True,
                text=True,
                encoding='utf-8',
                timeout=RUN_TIMEOUT_S,
                check=False,
            )
            stdout, stderr = done.stdout, done.stderr
        except subprocess.TimeoutExpired as e:
            stdout, stderr = _text(e.stdout), f'timed out after {RUN_TIMEOUT_S} s'
        (spec.out / f'{name}.jsonl').write_text(stdout, encoding='utf-8')
        transcript = parse_stream(stdout.splitlines())
        failures = scoring.score(spec.task, run, transcript.final_text)
        if transcript.plugins:
            failures.append(f'the agent loaded plugins, so the run was not isolated: {list(transcript.plugins)}')
        if transcript.is_error:
            failures.append(f'the agent run failed: {stderr.strip()[-500:] or transcript.final_text[:500]}')
        shutil.copytree(run.root, spec.out / name / 'root', symlinks=True, dirs_exist_ok=True)
    record = {
        'task': spec.task.id,
        'repeat': spec.repeat,
        'model': spec.model,
        'passed': not failures,
        'failures': failures,
        'wall_s': round(time.monotonic() - started, 1),
        **asdict(transcript),
    }
    sys.stdout.write(f'{name}: {"PASS" if not failures else "FAIL"} {failures[:2]}\n')
    sys.stdout.flush()
    return record


def _run_safely(spec: RunSpec, results: Path, lock: threading.Lock) -> dict[str, Any]:
    """``_run_one``, with a harness error kept as a failed record; each record is added to ``results`` at once."""
    try:
        record = _run_one(spec)
    except HARNESS_ERRORS as e:  # a broken run is recorded as a failure and must not lose the others' paid results
        record = {
            'task': spec.task.id,
            'repeat': spec.repeat,
            'model': spec.model,
            'passed': False,
            'failures': [f'harness error: {e!r}'],
            'wall_s': None,
            **asdict(Transcript()),
        }
    with lock, results.open('a', encoding='utf-8') as f:
        f.write(json.dumps(record) + '\n')
    return record


def _text(data: str | bytes | None) -> str:
    return data.decode('utf-8', 'replace') if isinstance(data, bytes) else data or ''


def _mean(values: Sequence[float | int | None]) -> float | None:
    known = [v for v in values if v is not None]
    return sum(known) / len(known) if known else None


def _fmt(value: float | None, digits: int = 1) -> str:
    return '-' if value is None else f'{value:.{digits}f}'


def rejected(call: dict[str, Any]) -> bool:
    """The server refused the call (a tool error) or the script did not compile (``"ok": false``)."""
    return bool(call['is_error']) or '"ok":false' in call.get('result', '').replace(' ', '')


def summary(records: Sequence[dict[str, Any]]) -> str:
    """A Markdown table: per task the passes, mean turns, tool calls, rejected tool calls and cost."""
    rows = [
        '| Task | Passed | Mean turns | Mean tool calls | Mean rejected tool calls | Mean cost (USD) |',
        '|---|---|---|---|---|---|',
    ]
    tasks = list(dict.fromkeys(r['task'] for r in records))
    for task in tasks:
        mine = [r for r in records if r['task'] == task]
        rows.append(
            f'| {task} | {sum(r["passed"] for r in mine)}/{len(mine)} | {_fmt(_mean([r["turns"] for r in mine]))} '
            f'| {_fmt(_mean([len(r["calls"]) for r in mine]))} '
            f'| {_fmt(_mean([sum(rejected(c) for c in r["calls"]) for r in mine]))} '
            f'| {_fmt(_mean([r["cost_usd"] for r in mine]), 3)} |'
        )
    total = sum(r['cost_usd'] or 0 for r in records)
    passed = sum(r['passed'] for r in records)
    rows.append(f'| **all** | {passed}/{len(records)} | | | | total {total:.2f} |')
    return '\n'.join(rows) + '\n'


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--model', default='claude-sonnet-5-5', help='The model the agent runs on.')
    parser.add_argument('--repeats', type=int, default=3, help='Runs per task.')
    parser.add_argument('--task', action='append', choices=[t.id for t in eval_tasks.TASKS], help='Only these tasks.')
    parser.add_argument('--jobs', type=int, default=4, help='Runs at the same time.')
    parser.add_argument('--budget', type=float, default=1.0, help='Most a single run may spend (USD).')
    parser.add_argument('--claude', default='claude', help='The Claude Code command.')
    parser.add_argument('--out', type=Path, help='Results folder.')
    args = parser.parse_args(argv)
    claude = shutil.which(args.claude)  # the full path, so a claude.cmd starts on Windows too
    if claude is None or shutil.which('uv') is None:
        parser.error('needs the claude and uv commands on PATH')
    out = args.out or REPO / 'tools' / 'mcp_evals' / 'results' / f'{time.strftime("%Y%m%d-%H%M%S")}-{args.model}'
    out.mkdir(parents=True, exist_ok=True)
    tasks = [t for t in eval_tasks.TASKS if not args.task or t.id in args.task]
    specs = [RunSpec(t, i, args.model, claude, args.budget, out) for t in tasks for i in range(1, args.repeats + 1)]
    results, lock = out / 'results.jsonl', threading.Lock()
    results.unlink(missing_ok=True)
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        records = list(pool.map(lambda spec: _run_safely(spec, results, lock), specs))
    table = summary(records)
    (out / 'summary.md').write_text(f'Model `{args.model}`, {args.repeats} runs per task.\n\n{table}', encoding='utf-8')
    sys.stdout.write(f'{table}\nResults: {out}\n')
    return 0 if all(r['passed'] for r in records) else 1


if __name__ == '__main__':
    sys.exit(main())
