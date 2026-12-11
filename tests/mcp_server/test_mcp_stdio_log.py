"""F16: the MCP server run as a client runs it; its log lines go to stderr and its file, never to stdout."""

import json
import os
import subprocess
import sys
from pathlib import Path

from src_paths import SRC


TIMEOUT_S = 60
LOGGED_SERVER = Path(__file__).with_name('logged_mcp_server.py')
SECRET = 'mcp-typed-secret'


def _request(rid: int, method: str, params: dict[str, object]) -> str:
    return json.dumps({'jsonrpc': '2.0', 'id': rid, 'method': method, 'params': params})


MESSAGES = (
    _request(
        1,
        'initialize',
        {'protocolVersion': '2025-06-18', 'capabilities': {}, 'clientInfo': {'name': 'test', 'version': '1'}},
    ),
    json.dumps({'jsonrpc': '2.0', 'method': 'notifications/initialized'}),
    _request(2, 'tools/call', {'name': 'check_script', 'arguments': {'script': f'STRING {SECRET}\n'}}),
    _request(3, 'tools/call', {'name': 'list_keywords', 'arguments': {}}),
)
REQUEST_IDS = frozenset({1, 2, 3})


def _serve(root: Path, data: Path) -> tuple[list[str], int, str]:
    """Send ``MESSAGES``, read until every request has its reply, then end stdin; stdout's lines, exit code, stderr.

    The server runs each request in its own task, so replies may come in any order: a client matches them by id.
    stderr goes to a file: a pipe nobody reads while stdout is read could fill and stop the server.
    """
    env = {**os.environ, 'PYTHONPATH': str(SRC), 'DUCKYPAD_LOG_LEVEL': 'DEBUG'}
    argv = [sys.executable, str(LOGGED_SERVER), str(root), str(data)]
    err_path = data / 'stderr.txt'
    with (
        err_path.open('wb') as err,
        subprocess.Popen(argv, cwd=SRC, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err) as server,
    ):
        assert server.stdin is not None
        assert server.stdout is not None
        try:
            server.stdin.write(''.join(f'{line}\n' for line in MESSAGES).encode())
            server.stdin.flush()
            lines: list[str] = []
            answered: set[object] = set()
            while answered != REQUEST_IDS:
                line = server.stdout.readline().decode('utf-8')
                assert line, f'the server ended before replying to {sorted(REQUEST_IDS - answered)}'
                lines.append(line)
                answered.add(json.loads(line).get('id'))
            server.stdin.close()
            code = server.wait(timeout=TIMEOUT_S)
        finally:
            server.kill()
    return lines, code, err_path.read_text(encoding='utf-8', errors='replace')


def test_log_lines_never_reach_the_protocol_stream_nor_hold_the_script(tmp_path: Path) -> None:
    root = tmp_path / 'root'
    root.mkdir()
    lines, code, stderr = _serve(root, tmp_path)
    assert code == 0, stderr
    replies = [json.loads(line) for line in lines]
    assert sorted(reply['id'] for reply in replies) == sorted(REQUEST_IDS)
    assert all(reply['jsonrpc'] == '2.0' for reply in replies)
    in_file = (tmp_path / 'logs' / 'mcp_server.log').read_text(encoding='utf-8')
    for text in ('INFO duckypad.console [-] console_log line 49', 'WARNING dpconfig.noise [-] warning line 49'):
        assert text in in_file
        assert text in stderr
    assert SECRET not in in_file
    assert SECRET not in stderr


def test_operation_field_names_the_tool_of_the_call_and_nothing_else(tmp_path: Path) -> None:
    """Both tools read the stdlib cache, which the launcher points at a missing folder: each logs a warning in its call."""
    root = tmp_path / 'root'
    root.mkdir()
    _, code, stderr = _serve(root, tmp_path)
    assert code == 0, stderr
    in_file = (tmp_path / 'logs' / 'mcp_server.log').read_text(encoding='utf-8')
    for tool in ('check_script', 'list_keywords'):
        text = f'WARNING dpconfig.adapters.ds_stdlib [{tool}] get_latest_stdlib_lines'
        assert text in in_file
        assert text in stderr
    assert in_file.count('WARNING dpconfig.noise [-] during get_latest_stdlib_lines') == 2
    concurrent = [line for line in in_file.splitlines() if ' dpconfig.noise ' in line or ' duckypad.console ' in line]
    assert concurrent
    assert all(' [-] ' in line for line in concurrent), [line for line in concurrent if ' [-] ' not in line]
