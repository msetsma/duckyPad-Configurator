"""F4: the MCP binding: the tool list and hints, refusals as tool errors, and the stdio entry command."""

import os
import subprocess
import sys
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import anyio
import pytest
from mcp import Client, StdioServerParameters
from src_paths import SRC

from dpconfig.entrypoints.mcp_server.mcp_app import INSTRUCTIONS, build_server, main
from mcp_server.mcp_support import make_workspace, write_files


TOOLS = {
    'check_script': True,
    'list_keywords': True,
    'list_profiles': True,
    'read_profile': True,
    'write_key': False,
    'write_profile_config': False,
    'create_profile': False,
}
STDIO_TIMEOUT_S = 60


def _with_client(tmp_path: Path, body: Callable[[Client], Awaitable[Any]]) -> Any:
    server = build_server(make_workspace(tmp_path))

    async def run() -> Any:
        async with Client(server) as client:
            return await body(client)

    return anyio.run(run)


def test_tools_and_their_read_only_hints(tmp_path: Path) -> None:
    async def body(client: Client) -> dict[str, bool | None]:
        listed = await client.list_tools()
        return {tool.name: tool.annotations.read_only_hint for tool in listed.tools if tool.annotations}

    assert _with_client(tmp_path, body) == TOOLS


def test_a_tool_call_returns_structured_content(tmp_path: Path) -> None:
    async def body(client: Client) -> list[Any]:
        created = await client.call_tool('create_profile', {'name': 'Work', 'tree': 'pad'})
        changes = {'script': 'STRING hi', 'name': 'Hi'}
        written = await client.call_tool('write_key', {'profile': 'Work', 'key': 2, 'changes': changes, 'tree': 'pad'})
        read = await client.call_tool('read_profile', {'profile': 'Work', 'tree': 'pad'})
        return [created.structured_content, written.structured_content, read.structured_content]

    created, written, read = _with_client(tmp_path, body)
    assert created == {'number': 1, 'written': ['pad/profile_Work/config.txt', 'pad/profile_info.txt']}
    assert written['ok'] is True
    assert [(k['number'], k['name'], k['script']) for k in read['keys']] == [(2, 'Hi', 'STRING hi')]


def test_a_refusal_comes_back_as_a_tool_error(tmp_path: Path) -> None:
    async def body(client: Client) -> Any:
        return await client.call_tool('create_profile', {'name': 'Work', 'tree': 'DP24_ABCD'})

    result = _with_client(tmp_path, body)
    assert result.is_error is True
    assert 'looks like a mounted duckyPad drive' in result.content[0].text
    assert 'To put a Pro profile on the pad, zip its profile_<name> folder' in result.content[0].text  # F12 P1
    assert 'for a "2020" tree, follow the 2020 steps in the server instructions' in result.content[0].text
    assert not (tmp_path / 'root' / 'DP24_ABCD').exists()


def test_the_instructions_carry_the_rules_the_evals_showed_missing(tmp_path: Path) -> None:
    """F12 P1 to P4: the deploy steps, the keyword tool, the label lines, and no imitation of a missing tool."""

    text = ' '.join(INSTRUCTIONS.split())
    assert 'A "pro" tree: zip its profile_<name> folder, Connect the pad, Import the zip, Save.' in text  # P1
    assert 'A "2020" tree: do not zip it; Import reads the Pro layout' in text
    assert 'With no pad plugged in, press Connect, click OK to select a local folder' in text
    assert (
        'Export the profile (Export writes the Pro layout), then plug the pad in, Connect, Import that exported zip'
        in text
    )
    assert 'Import refuses a profile whose name the pad already has' in text
    assert 'list_keywords' in text  # P2
    assert 'two lines of at most 7 characters each: name and name_line2' in text  # P4
    assert 'No tool deletes, renames or moves a key or profile, or writes user_header.txt' in text  # P3
    assert 'Do not imitate one' in text
    assert build_server(make_workspace(tmp_path)).instructions == INSTRUCTIONS


def test_main_needs_an_existing_root(tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(['--root', str(tmp_path / 'missing')])
    assert exit_info.value.code == 2


def test_the_app_does_not_load_the_server_or_the_sdk() -> None:
    """The PyInstaller builds bundle what ``duckypad_config`` imports, so the MCP server stays out of them."""
    code = (
        'import sys, duckypad_config; '
        "print([m for m in ('mcp', 'pydantic', 'dpconfig.entrypoints.mcp_server') if m in sys.modules])"
    )
    done = subprocess.run(
        [sys.executable, '-c', code], cwd=SRC, capture_output=True, text=True, timeout=STDIO_TIMEOUT_S, check=True
    )
    assert done.stdout.strip() == '[]'


def test_the_module_serves_over_stdio(tmp_path: Path) -> None:
    write_files(tmp_path, {'pad/profile_info.txt': '1 Work\n', 'pad/profile_Work/config.txt': 'z1 a\n'})
    params = StdioServerParameters(
        command=sys.executable,
        args=['-m', 'dpconfig.entrypoints.mcp_server', '--root', str(tmp_path)],
        env={
            'PYTHONPATH': str(SRC),
            **({'SYSTEMROOT': os.environ['SYSTEMROOT']} if 'SYSTEMROOT' in os.environ else {}),
        },
        cwd=str(SRC),
    )

    async def run() -> Any:
        with anyio.fail_after(STDIO_TIMEOUT_S):
            async with Client(params) as client:
                return await client.call_tool('list_profiles', {'tree': 'pad'})

    result = anyio.run(run)
    assert result.is_error is False
    assert [p['name'] for p in result.structured_content['profiles']] == ['Work']
