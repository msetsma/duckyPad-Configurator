"""F12: the eval runner's transcript parsing, summary and agent command; no agent is started."""

import json
from pathlib import Path

import run_evals


def _event(kind: str, **fields: object) -> str:
    return json.dumps({'type': kind, **fields})


def _content(kind: str, *parts: object) -> str:
    return _event(kind, message={'content': list(parts)})


STREAM = [
    _event(
        'system',
        subtype='init',
        tools=['mcp__duckypad__write_key'],
        plugins=[{'name': 'style', 'path': '/p'}, {'name': 'cc-plugin-verbs', 'path': 'builtin'}],
    ),
    'not json',
    _content(
        'assistant',
        {'type': 'text', 'text': 'Writing it.'},
        {'type': 'tool_use', 'id': 'a', 'name': 'mcp__duckypad__write_key', 'input': {'key': 7}},
    ),
    _content('user', {'type': 'tool_result', 'tool_use_id': 'a', 'is_error': True, 'content': 'refused'}),
    _content('assistant', {'type': 'tool_use', 'id': 'b', 'name': 'mcp__duckypad__read_profile', 'input': {}}),
    _content('user', {'type': 'tool_result', 'tool_use_id': 'b', 'content': [{'type': 'text', 'text': '{"ok":1}'}]}),
    _event('result', num_turns=3, total_cost_usd=0.05, duration_ms=1200, is_error=False, result='Done.'),
]


def test_parse_stream_reads_the_calls_and_the_result() -> None:
    transcript = run_evals.parse_stream(STREAM)
    assert transcript.calls == (
        run_evals.Call('write_key', {'key': 7}, is_error=True, result='refused'),
        run_evals.Call('read_profile', {}, is_error=False, result='{"ok":1}'),
    )
    assert (transcript.turns, transcript.cost_usd, transcript.duration_ms) == (3, 0.05, 1200)
    assert transcript.is_error is False
    assert transcript.final_text == 'Done.'
    assert transcript.tools_offered == ('mcp__duckypad__write_key',)
    assert transcript.plugins == ('style',)


def test_parse_stream_skips_malformed_events() -> None:
    lines = [
        '[1, 2]',
        '"text"',
        _event('assistant', message='not a dict'),
        _content('assistant', 'not a part', {'type': 'tool_use', 'name': 'x'}),
        _content('user', {'type': 'tool_result', 'content': 'no id'}),
        *STREAM,
    ]
    assert run_evals.parse_stream(lines) == run_evals.parse_stream(STREAM)


def test_a_stream_with_no_result_is_an_error() -> None:
    transcript = run_evals.parse_stream(STREAM[:3])
    assert transcript.is_error is True
    assert transcript.calls == (run_evals.Call('write_key', {'key': 7}),)


def test_summary_counts_passes_and_cost() -> None:
    calls = [
        {'is_error': True, 'result': 'refused'},
        {'is_error': False, 'result': '{"ok": false, "errors": []}'},
        {'is_error': False, 'result': '{"ok":true}'},
    ]
    records = [
        {'task': 'a', 'passed': True, 'turns': 2, 'calls': calls, 'cost_usd': 0.1},
        {'task': 'a', 'passed': False, 'turns': 4, 'calls': [], 'cost_usd': None},
    ]
    assert run_evals.summary(records).splitlines()[2:] == [
        '| a | 1/2 | 3.0 | 1.5 | 1.0 | 0.100 |',
        '| **all** | 1/2 | | | | total 0.10 |',
    ]


def test_the_agent_env_drops_the_parent_session() -> None:
    environ = {
        'PATH': '/bin',
        'HOME': '/h',
        'ANTHROPIC_API_KEY': 'k',
        'CLAUDECODE': '1',
        'CLAUDE_EFFORT': 'high',
        'CLAUDE_CODE_PLUGIN_DIRS': '/plugins',
        'CLAUDE_CODE_MESSAGING_SOCKET': '/s',
        'CLAUDE_CONFIG_DIR': '/c',
        'CLAUDE_CODE_USE_FOUNDRY': '1',
    }
    assert run_evals.agent_env(environ) == {
        'PATH': '/bin',
        'HOME': '/h',
        'ANTHROPIC_API_KEY': 'k',
        'CLAUDE_CONFIG_DIR': '/c',
        'CLAUDE_CODE_USE_FOUNDRY': '1',
    }


def test_the_agent_gets_only_the_server_tools(tmp_path: Path) -> None:
    """The agent cannot write files itself, and no user or project setting (hooks, CLAUDE.md) loads."""
    args = run_evals._claude_args('claude', 'claude-sonnet-5-5', 'do it', tmp_path / 'mcp.json', 1.0)
    pairs = dict(zip(args, [*args[1:], None], strict=True))
    assert pairs['--tools'] == ''
    assert pairs['--setting-sources'] == ''
    assert pairs['--allowedTools'] == 'mcp__duckypad'
    assert pairs['--model'] == 'claude-sonnet-5-5'
    assert '--strict-mcp-config' in args


def test_the_server_command_is_the_documented_one(tmp_path: Path) -> None:
    server = json.loads(run_evals._mcp_config(tmp_path))['mcpServers']['duckypad']
    assert server['command'] == 'uv'
    assert server['args'] == [
        '--directory', str(run_evals.REPO / 'src'),
        'run', 'python', '-m', 'dpconfig.entrypoints.mcp_server', '--root', str(tmp_path),
    ]  # fmt: skip
