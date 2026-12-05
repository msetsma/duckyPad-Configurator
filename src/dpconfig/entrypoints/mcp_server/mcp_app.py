"""The duckyPad MCP server over stdio: the ``tree_tools`` functions as MCP tools (F4).

Run from ``src/``: ``python -m dpconfig.entrypoints.mcp_server --root <folder>``.
The server reads and writes profile trees only under ``--root`` and never talks
to a device (owner decision 2026-12-04). Docs: docs/mcp-server.md.
"""

import argparse
import threading
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Annotated, Any

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from dpconfig.adapters.shared import app_save_path, ext_lib_path
from dpconfig.entrypoints.mcp_server import keywords, tree_tools
from dpconfig.entrypoints.mcp_server.tree_tools import KeyEdit, Model, ProfileEdit, RefusedError, Target, Workspace


__all__ = ['INSTRUCTIONS', 'build_server', 'main']

INSTRUCTIONS = """\
Draft, check and save duckyScript for duckyPad macro keypads, in local profile folders.
Never touches a device. How the user puts a profile on the pad, in the duckyPad Configurator:
- A "pro" tree: zip its profile_<name> folder, Connect the pad, Import the zip, Save.
- A "2020" tree: do not zip it; Import reads the Pro layout and would move or drop keys. With no pad plugged in,
  press Connect, click OK to select a local folder, pick the tree's folder and answer No (a duckyPad 2020) to
  which model it is from. Export the profile (Export writes the Pro layout), then plug the pad in, Connect,
  Import that exported zip, Save.
- Import refuses a profile whose name the pad already has; the user renames or removes that one first.
- A tree is a folder under the server's root ("." is the root): profile_info.txt and profile_<name>/ folders.
- model is "pro" (duckyPad Pro, default) or "2020"; key numbers are the ones in the file names (key3.txt is key 3).
  Pro: keys 1-20, encoder keys 21-26, expansion keys 37-68. 2020: keys 1-15.
- duckyScript names (media keys such as MK_PP, modifiers, commands): list_keywords. Use check_script while
  drafting; write_key compiles again and writes nothing when the script does not compile.
- A key label is two lines of at most 7 characters each: name and name_line2 (Screenshot: "Screen" / "shot").
- Nothing is ever deleted. No tool deletes, renames or moves a key or profile, or writes user_header.txt.
  Do not imitate one (for example by copying a profile under a new name); tell the user to do it in the
  Configurator.
- Close the folder in the Configurator before writing, or reload it after: a Save there writes its own copy
  over these files.
"""

TREE = Annotated[str, Field(description='Profile tree folder, relative to the server root; "." is the root.')]
MODEL = Annotated[Model, Field(description='"pro" (duckyPad Pro) or "2020" (duckyPad 2020): the layout of the tree.')]
PROFILE = Annotated[str, Field(description='Profile name, as list_profiles shows it.')]

_READ = ToolAnnotations(read_only_hint=True, open_world_hint=False)
_OVERWRITE = ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=True, open_world_hint=False)
_ADD = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=False)

# ponytail: one lock for every tool call; calls are short, and two writes to one tree must not interleave.
_LOCK = threading.Lock()


def _run[T](call: Callable[[], T]) -> T:
    with _LOCK:
        try:
            return call()
        except RefusedError as e:
            raise ToolError(str(e)) from e
        except OSError as e:
            raise ToolError(f'A file could not be read or written: {e}') from e


def build_server(ws: Workspace) -> MCPServer:
    """The server with its seven tools, reading and writing under ``ws.root``."""
    server = MCPServer('duckypad', instructions=INSTRUCTIONS)

    @server.tool(annotations=_READ)
    def check_script(
        script: Annotated[str, Field(description='The duckyScript run when the key is pressed.')],
        release_script: Annotated[str, Field(description='The script run when the key is released.')] = '',
        *,
        allow_abort: Annotated[bool, Field(description='Any key press stops the script.')] = False,
        dont_repeat: Annotated[bool, Field(description='Holding the key does not repeat it.')] = False,
        tree: Annotated[str | None, Field(description='Tree whose user_header.txt USE_UH reads.')] = None,
        model: MODEL = 'pro',
    ) -> dict[str, Any]:
        """Compile a duckyScript key script with the real compiler, as Save does. Writes nothing.

        Returns ok, and errors with the script line (1-based), the compiler message and, for an unknown name,
        a hint with the names the compiler knows that look like it.
        """
        edit = KeyEdit(script, release_script, allow_abort=allow_abort, dont_repeat=dont_repeat)
        return _run(lambda: tree_tools.check_script(ws, edit, tree, model))

    @server.tool(annotations=_READ)
    def list_keywords() -> dict[str, Any]:
        """Every name the duckyScript compiler knows, grouped: commands, functions, modifiers, keys, media_keys
        (MK_PP play/pause, MK_NEXT, MK_PREV, MK_MUTE, ...), mouse_buttons, variables, directives (USE_UH, USE_STDLIB)."""
        return _run(keywords.list_keywords)

    @server.tool(annotations=_READ)
    def list_profiles(tree: TREE = '.', model: MODEL = 'pro') -> dict[str, Any]:
        """List the profiles of a tree in order, with their key numbers, the user header, and anything the load skipped."""
        return _run(lambda: tree_tools.list_profiles(ws, Target(tree, model)))

    @server.tool(annotations=_READ)
    def read_profile(profile: PROFILE, tree: TREE = '.', model: MODEL = 'pro') -> dict[str, Any]:
        """Read one profile: its settings and every key with its name, colour, flags and scripts."""
        return _run(lambda: tree_tools.read_profile(ws, profile, Target(tree, model)))

    @server.tool(annotations=_OVERWRITE)
    def write_key(
        profile: PROFILE,
        key: Annotated[int, Field(description='Key number as in the file names (key3.txt is key 3).')],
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
        return _run(lambda: tree_tools.write_key(ws, profile, key, changes, Target(tree, model)))

    @server.tool(annotations=_OVERWRITE)
    def write_profile_config(
        profile: PROFILE, changes: ProfileEdit, *, tree: TREE = '.', model: MODEL = 'pro'
    ) -> dict[str, Any]:
        """Change a profile's settings in its config.txt; it is written only when something changes.

        changes: bg_color and keydown_color ("#rrggbb"; keydown_color "" removes it), dim_unused_keys, landscape,
        upper_encoder_halfstep, lower_encoder_halfstep (the last three are for the Pro). An omitted field keeps its value.
        """
        return _run(lambda: tree_tools.write_profile_config(ws, profile, changes, Target(tree, model)))

    @server.tool(annotations=_ADD)
    def create_profile(
        name: Annotated[str, Field(description='New profile name: up to 15 printable ASCII characters.')],
        tree: TREE = '.',
        model: MODEL = 'pro',
    ) -> dict[str, Any]:
        """Add an empty profile at the end of a tree; makes the tree folder when it does not exist yet."""
        return _run(lambda: tree_tools.create_profile(ws, name, Target(tree, model)))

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
    build_server(Workspace(root, app_save_path, ext_lib_path)).run()
