"""The duckyPad MCP server over stdio: the ``tree_tools`` functions as MCP tools (F4).

Run from ``src/``: ``python -m dpconfig.entrypoints.mcp_server --root <folder>``.
The server reads and writes profile trees only under ``--root`` and never talks
to a device (owner decision 2026-12-04). Docs: docs/mcp-server.md.
"""

import argparse
import functools
import os
import threading
from collections.abc import Callable, Sequence
from contextvars import ContextVar
from pathlib import Path
from typing import Annotated, Any

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from dpconfig.adapters import ds_stdlib
from dpconfig.adapters.shared import app_save_path, ext_lib_path
from dpconfig.entrypoints.common import log_setup
from dpconfig.entrypoints.mcp_server import keywords, tree_tools
from dpconfig.entrypoints.mcp_server.paths import shorten
from dpconfig.entrypoints.mcp_server.tree_tools import KeyEdit, Model, ProfileEdit, RefusedError, Target, Workspace


__all__ = ['INSTRUCTIONS', 'build_server', 'main']

INSTRUCTIONS = """\
Draft, check and save duckyScript for duckyPad macro keypads, in local profile folders.
Never touches a device. How the user puts a profile on the pad, in the duckyPad Configurator:
- A "pro" tree: zip its profile_<name> folder, Connect the pad, Import the zip, Save.
- A "2020" tree: do not zip it; Import reads the Pro layout and would move or drop keys. With no pad plugged in,
  press Connect, click OK to select a local folder, pick the tree's folder and, if asked which model it is
  from, answer No (a duckyPad 2020). Export the profile, then plug the 2020 in, Connect, Import that exported zip, Save.
- A tree is for one model. The app never puts a Pro's profiles on a 2020 or a 2020's on a Pro: it refuses them.
- Import refuses a profile whose name the pad already has; the user renames or removes that one first.
- A tree is a folder under the server's root ("." is the root): profile_info.txt and profile_<name>/ folders.
- model is "pro" (duckyPad Pro, default) or "2020"; key numbers are the ones in the file names (key3.txt is key 3).
  Pro: keys 1-20 (in portrait 4 per row, key 1 top left, 20 bottom right; a landscape profile turns the grid).
  Encoder 1 is the upper knob: 21 turns clockwise, 22 counter-clockwise, 23 pushes it. Encoder 2, the lower knob:
  24, 25, 26 the same. Expansion keys 37-68: module 1 channels 1-8 are 37-44, module 2 45-52, module 3 53-60,
  module 4 61-68. 2020: keys 1-15 (3 per row, key 1 top left, 15 bottom right), no encoders or expansion modules.
  read_profile gives each key's role (where it is, landscape included).
- duckyScript names (media keys such as MK_PP, modifiers, commands, and the standard library's functions such as
  WAITKEY, which a script calls after a USE_STDLIB line): list_keywords. Use check_script while drafting (it reads
  the tree's user_header.txt for USE_UH, as write_key does); write_key compiles again and writes nothing when the
  script does not compile.
- A key label is two lines of at most 7 characters each: name and name_line2 (Screenshot: "Screen" / "shot").
- If read_profile lists a config.txt line in lost_lines, write_key, clear_key and write_profile_config refuse
  every edit to that profile, including script-only edits. Tell the user which line blocks the edit.
- clear_key removes one key: its key<N>.txt, key<N>.dsb, key<N>-release.txt and key<N>-release.dsb, and its
  lines in config.txt. Nothing else is ever deleted. To drop only a release script: clear_key, then write_key
  the key again with the script, label, colour and flags read_profile showed.
- No tool deletes, renames or moves a profile, or writes user_header.txt. Do not imitate one (for example by
  copying a profile under a new name); tell the user to do it in the Configurator.
- Close the folder in the Configurator before writing, or reload it after: a Save there writes its own copy
  over these files.
"""

TREE = Annotated[str, Field(description='Profile tree folder, relative to the server root; "." is the root.')]
MODEL = Annotated[Model, Field(description='"pro" (duckyPad Pro) or "2020" (duckyPad 2020): the layout of the tree.')]
PROFILE = Annotated[str, Field(description='Profile name, as list_profiles shows it.')]
KEY_DESCRIPTION = (
    'Key number as in the file names (key3.txt is key 3). Pro: 1-20 the keys (key 1 top left in portrait); 21, 22, 23 turn '
    'encoder 1 (the upper knob) clockwise, counter-clockwise and push it; 24, 25, 26 the same for encoder 2 (the '
    'lower knob); 37-68 expansion module 1 channel 1 to module 4 channel 8. 2020: 1-15.'
)

_READ = ToolAnnotations(read_only_hint=True, open_world_hint=False)
_OVERWRITE = ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=True, open_world_hint=False)
_DELETE = ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=False, open_world_hint=False)
_ADD = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=False)

# ponytail: one lock for every tool call; calls are short, and two writes to one tree must not interleave.
_LOCK = threading.Lock()

# F16: the name of the tool whose call runs in this context, the log's operation field; None outside a call.
# A context variable, so a line logged by another thread or task, or after the call, never carries it.
_TOOL: ContextVar[str | None] = ContextVar('mcp_tool', default=None)


def _run[T](ws: Workspace, tool: str, call: Callable[[], T]) -> T:
    with _LOCK:
        token = _TOOL.set(tool)
        try:
            return call()
        except RefusedError as e:
            raise ToolError(str(e)) from e
        except OSError as e:
            raise ToolError(f'A file could not be read or written: {shorten(ws, str(e))}') from e
        finally:
            _TOOL.reset(token)


def _as_tool[**P, T](ws: Workspace, fn: Callable[P, T]) -> Callable[P, T]:
    """``fn`` as a tool call: under the lock, its own name in the log, its refusals as tool errors."""

    def call(*args: P.args, **kwargs: P.kwargs) -> T:
        return _run(ws, call.__name__, lambda: fn(*args, **kwargs))

    # ``wraps`` gives ``call`` the name of ``fn``, the name the server registers the tool under.
    return functools.wraps(fn)(call)


def build_server(ws: Workspace) -> MCPServer:
    """The server with its eight tools, reading and writing under ``ws.root``."""
    server = MCPServer('duckypad', instructions=INSTRUCTIONS)

    def as_tool[**P, T](fn: Callable[P, T]) -> Callable[P, T]:
        return _as_tool(ws, fn)

    @server.tool(annotations=_READ)
    @as_tool
    def check_script(
        script: Annotated[str, Field(description='The duckyScript run when the key is pressed.')],
        release_script: Annotated[str, Field(description='The script run when the key is released.')] = '',
        *,
        allow_abort: Annotated[bool, Field(description='Any key press stops the script.')] = False,
        dont_repeat: Annotated[bool, Field(description='Holding the key does not repeat it.')] = False,
        tree: Annotated[
            str,
            Field(description='Tree whose user_header.txt USE_UH reads, relative to the server root; "." is the root.'),
        ] = '.',
        model: MODEL = 'pro',
    ) -> dict[str, Any]:
        """Compile a duckyScript key script with the real compiler, as Save does. Writes nothing.

        Returns ok, and errors with the script line (1-based), the compiler message and a hint: for an unknown name
        the names the compiler knows that look like it, for a function the tree's user_header.txt or the standard
        library defines the missing USE_UH or USE_STDLIB line.
        """
        edit = KeyEdit(script, release_script, allow_abort=allow_abort, dont_repeat=dont_repeat)
        return tree_tools.check_script(ws, edit, tree, model)

    @server.tool(annotations=_READ)
    @as_tool
    def list_keywords() -> dict[str, Any]:
        """Every name the duckyScript compiler knows, grouped: commands, functions, modifiers, keys, media_keys
        (MK_PP play/pause, MK_NEXT, MK_PREV, MK_MUTE, ...), mouse_buttons, variables, directives (USE_UH, USE_STDLIB),
        and stdlib_functions: the standard library's functions (WAITKEY(key_id), MAX(a, b), ...), called after a
        USE_STDLIB line."""
        return keywords.list_keywords(ds_stdlib.get_latest_stdlib_lines(ws.stdlib_dir))

    @server.tool(annotations=_READ)
    @as_tool
    def list_profiles(tree: TREE = '.', model: MODEL = 'pro') -> dict[str, Any]:
        """List the profiles of a tree in order, with their key numbers, the user header, and anything the load skipped."""
        return tree_tools.list_profiles(ws, Target(tree, model))

    @server.tool(annotations=_READ)
    @as_tool
    def read_profile(profile: PROFILE, tree: TREE = '.', model: MODEL = 'pro') -> dict[str, Any]:
        """Read one profile: its settings and every key with its name, colour, flags, scripts and role (where it is on
        the pad: "row 1, column 1 (portrait)", "encoder 1 (upper knob) clockwise", "expansion module 1 channel 1")."""
        return tree_tools.read_profile(ws, profile, Target(tree, model))

    @server.tool(annotations=_OVERWRITE)
    @as_tool
    def write_key(
        profile: PROFILE,
        key: Annotated[int, Field(description=KEY_DESCRIPTION)],
        changes: KeyEdit,
        *,
        tree: TREE = '.',
        model: MODEL = 'pro',
    ) -> dict[str, Any]:
        """Create or change one key of a profile and save it like the app: compile, then write key<N>.txt and .dsb.

        changes: script, release_script, name (label line 1, up to 7 characters, needed for a new key),
        name_line2 (label line 2, up to 7 characters, for a longer label; "" clears), color ("#rrggbb", "" uses the background), allow_abort, dont_repeat.
        An omitted field keeps its value. config.txt is rewritten only when the label, colour or flags change.
        A script that does not compile writes nothing and comes back as errors. Never deletes a file.
        """
        return tree_tools.write_key(ws, profile, key, changes, Target(tree, model))

    @server.tool(annotations=_DELETE)
    @as_tool
    def clear_key(
        profile: PROFILE,
        key: Annotated[int, Field(description=KEY_DESCRIPTION)],
        *,
        tree: TREE = '.',
        model: MODEL = 'pro',
    ) -> dict[str, Any]:
        """Remove one key from a profile: deletes its key<N>.txt, key<N>.dsb, key<N>-release.txt and key<N>-release.dsb
        and removes its lines from config.txt. Nothing else is deleted; profiles cannot be deleted."""
        return tree_tools.clear_key(ws, profile, key, Target(tree, model))

    @server.tool(annotations=_OVERWRITE)
    @as_tool
    def write_profile_config(
        profile: PROFILE, changes: ProfileEdit, *, tree: TREE = '.', model: MODEL = 'pro'
    ) -> dict[str, Any]:
        """Change a profile's settings in its config.txt; it is written only when something changes.

        changes: bg_color and keydown_color ("#rrggbb"; keydown_color "" removes it), dim_unused_keys, landscape,
        upper_encoder_halfstep, lower_encoder_halfstep (the last three are for the Pro). An omitted field keeps its value.
        """
        return tree_tools.write_profile_config(ws, profile, changes, Target(tree, model))

    @server.tool(annotations=_ADD)
    @as_tool
    def create_profile(
        name: Annotated[str, Field(description='New profile name: up to 15 printable ASCII characters.')],
        tree: TREE = '.',
        model: MODEL = 'pro',
    ) -> dict[str, Any]:
        """Add an empty profile at the end of a tree; makes the tree folder when it does not exist yet."""
        return tree_tools.create_profile(ws, name, Target(tree, model))

    return server


def main(argv: Sequence[str] | None = None) -> None:
    """Parse ``--root`` and serve over stdio until the client closes the connection."""
    parser = argparse.ArgumentParser(
        prog='python -m dpconfig.entrypoints.mcp_server',
        description='duckyPad MCP server: drafts, checks and saves duckyScript in local profile folders.',
    )
    parser.add_argument('--root', required=True, help='The folder the server may read and write; trees are under it.')
    args = parser.parse_args(argv)
    root = Path(args.root).expanduser().resolve()
    if not root.is_dir():
        parser.error(f'--root {root} is not a folder')
    # F16: stderr and a file only, never stdout (the protocol's); the operation field names the running tool
    log_setup.configure(log_setup.MCP, os.environ).follow(_TOOL.get)
    build_server(Workspace(root, app_save_path, ext_lib_path)).run()
