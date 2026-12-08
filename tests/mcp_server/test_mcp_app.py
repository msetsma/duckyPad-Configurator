"""F4: the MCP binding: the tool list and hints, refusals as tool errors, and the stdio entry command."""

import errno
import os
import subprocess
import sys
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import anyio
import pytest
from mcp import Client, StdioServerParameters
from mcp.types import TextContent
from src_paths import SRC

from dpconfig.entrypoints.mcp_server import tree_change
from dpconfig.entrypoints.mcp_server.mcp_app import INSTRUCTIONS, build_server, main
from mcp_server.mcp_support import make_workspace, write_files


TOOLS = {
    'check_script': True,
    'list_keywords': True,
    'list_profiles': True,
    'read_profile': True,
    'write_key': False,
    'clear_key': False,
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
    assert 'No tool deletes, renames or moves a profile, or writes user_header.txt' in text  # P3, P9
    assert 'Do not imitate one' in text
    assert 'Nothing is ever deleted. No tool' not in text  # P9: clear_key deletes one key's files
    assert (
        'clear_key removes one key: its key<N>.txt, key<N>.dsb, key<N>-release.txt and key<N>-release.dsb, and its '
        'lines in config.txt. Nothing else is ever deleted.'
    ) in text
    assert 'Encoder 1 is the upper knob: 21 turns clockwise, 22 counter-clockwise, 23 pushes it.' in text  # P6
    assert 'Encoder 2, the lower knob: 24, 25, 26 the same.' in text
    assert 'a landscape profile turns the grid' in text
    assert 'module 1 channels 1-8 are 37-44' in text
    assert "it reads the tree's user_header.txt for USE_UH" in text  # P7
    assert 'no encoders or expansion modules' in text  # P10
    assert "the standard library's functions such as WAITKEY, which a script calls after a USE_STDLIB line" in text
    assert (
        'If read_profile lists a config.txt line in lost_lines, write_key, clear_key and write_profile_config refuse '
        'every edit to that profile, including script-only edits'
    ) in text
    assert build_server(make_workspace(tmp_path)).instructions == INSTRUCTIONS


def test_list_keywords_lists_the_functions_of_the_cached_stdlib(tmp_path: Path) -> None:
    """P10: the tool reads the stdlib the server compiles USE_STDLIB with (the app's cache, else the built-in copy)."""
    write_files(tmp_path / 'no_stdlib_cache', {'dpds_stdlib_7.txt': 'FUN ONLY_CACHED(x)\n    RETURN x\nEND_FUN\n'})

    async def body(client: Client) -> Any:
        return (await client.call_tool('list_keywords', {})).structured_content

    assert _with_client(tmp_path, body)['stdlib_functions'] == ['ONLY_CACHED(x)']


def test_the_key_argument_says_what_the_encoder_keys_are(tmp_path: Path) -> None:
    """F12 P6: write_key and clear_key describe keys 21 to 26 and the expansion keys."""

    async def body(client: Client) -> dict[str, str]:
        listed = await client.list_tools()
        return {
            t.name: t.input_schema['properties']['key']['description'] for t in listed.tools if t.name.endswith('_key')
        }

    described = _with_client(tmp_path, body)
    assert set(described) == {'write_key', 'clear_key'}
    for text in described.values():
        assert '21, 22, 23 turn encoder 1 (the upper knob) clockwise, counter-clockwise and push it' in text
        assert '24, 25, 26 the same for encoder 2 (the lower knob)' in text


def test_check_script_reads_the_root_header_by_default(tmp_path: Path) -> None:
    """F12 P7: with no tree, check_script compiles with the root's user_header.txt, as write_key does."""

    async def body(client: Client) -> Any:
        write_files(tmp_path / 'root', {'user_header.txt': 'FUN HI()\n    STRING hi\nEND_FUN\n'})
        return await client.call_tool('check_script', {'script': 'USE_UH\nHI()'})

    assert _with_client(tmp_path, body).structured_content['ok'] is True


def test_a_refusal_names_no_absolute_path(tmp_path: Path) -> None:
    """F12 P8: refusals, and the file errors the server passes on, name paths under the root only."""

    async def body(client: Client) -> list[str]:
        write_files(tmp_path / 'root', {'pad/profile_info.txt': '1 Work\n', 'pad/profile_Work/config.txt': 'z1 a\n'})
        (tmp_path / 'root' / 'pad' / 'profile_Work' / 'key1.dsb').mkdir()
        drive = await client.call_tool('create_profile', {'name': 'Work', 'tree': 'x/DP24_ABCD'})
        missing = await client.call_tool('list_profiles', {'tree': 'nope'})
        folder = await client.call_tool('clear_key', {'profile': 'Work', 'key': 1, 'tree': 'pad'})
        return [
            c.text for r in (drive, missing, folder) if r.is_error for c in r.content[:1] if isinstance(c, TextContent)
        ]

    texts = _with_client(tmp_path, body)
    assert len(texts) == 3
    assert texts[0].startswith(
        "Error executing tool create_profile: 'x/DP24_ABCD' looks like a mounted duckyPad drive ('DP24_ABCD')."
    )
    assert texts[1].startswith("Error executing tool list_profiles: There is no folder 'nope'.")
    assert texts[2].startswith("Error executing tool clear_key: key1.dsb in 'pad/profile_Work' is a folder")
    assert not [t for t in texts if str(tmp_path) in t or str(tmp_path.resolve()) in t]


def test_a_change_that_cannot_be_undone_says_what_it_left(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A write that fails part way, and whose undo fails too, names each file it left, under the root only."""
    rename, delete = tree_change._rename, tree_change._delete

    def no_config(source: Path, target: Path) -> None:
        if target.name == 'config.txt':
            raise OSError(errno.EIO, 'disk gone', str(target))
        rename(source, target)

    def no_delete(path: Path) -> None:
        if path.name == 'key3.txt':
            raise OSError(errno.EIO, 'disk gone', str(path))
        delete(path)

    async def body(client: Client) -> Any:
        await client.call_tool('create_profile', {'name': 'Work', 'tree': 'pad'})
        monkeypatch.setattr(tree_change, '_rename', no_config)
        monkeypatch.setattr(tree_change, '_delete', no_delete)
        changes = {'script': 'ENTER', 'name': 'New'}
        return await client.call_tool('write_key', {'profile': 'Work', 'key': 3, 'changes': changes, 'tree': 'pad'})

    result = _with_client(tmp_path, body)
    text = result.content[0].text
    assert result.is_error is True
    assert text.startswith(
        'Error executing tool write_key: A file could not be read or written: '
        'Writing pad/profile_Work/config.txt failed (disk gone), and undoing the changes made before it failed too. '
        'Left in the tree: pad/profile_Work/key3.txt is a new file (disk gone).'
    )
    assert str(tmp_path) not in text
    assert str(tmp_path.resolve()) not in text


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
