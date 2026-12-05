# MCP server (F4)

Current-code references name the module and symbol.

The MCP server lets an agent (Claude Code or any other MCP client) draft duckyScript, check it with the real compiler, and save it into a profile folder on the computer. It is the package `dpconfig.entrypoints.mcp_server` and runs over stdio.

It never talks to a duckyPad (owner decision 2026-12-04). It sends no HID command, writes nothing to the Pro's USB drive, and never resets or reboots a pad. To put a profile the agent wrote on a pad, zip its `profile_<name>` folder, Connect the pad in the duckyPad Configurator, Import the zip and Save ([user-flows.md §8](user-flows.md); Import reads the Pro layout). The app's Save then applies every safety rule (backup, delete confirm, protected paths). To review the work first, open the folder in the app as a local folder ([user-flows.md §3](user-flows.md)); a Save there writes that folder, not the pad. Agent chat inside the app is out of scope (owner decision 2026-12-01).

Follow-ups ([roadmap.md](roadmap.md)): F12 tests how well an agent uses these tools and improves them from the results; F11 ships the server with the app, sets it up from the app and tells users it exists. Until then it runs from a source checkout only.

## 1. Run it

From a checkout, after `uv sync`:

```sh
uv --directory <repo>/src run python -m dpconfig.entrypoints.mcp_server --root <folder>
```

`--root` is required. It names the one folder the server may read and write. Every tool takes a `tree` argument, a folder under the root (`"."` is the root itself), and refuses a path that leads out of it, also through a symlink (§4). A missing root exits with status 2. Give an absolute path: `uv --directory` changes the working folder.

Register it with Claude Code (all on one line; `--scope user` makes it available in every project):

```sh
claude mcp add duckypad --scope user -- uv --directory /abs/path/to/duckyPad-Configurator/src run python -m dpconfig.entrypoints.mcp_server --root /abs/path/to/my-duckypad-profiles
```

Or add it to a project's `.mcp.json`:

```json
{
  "mcpServers": {
    "duckypad": {
      "command": "uv",
      "args": ["--directory", "/abs/path/to/duckyPad-Configurator/src", "run", "python", "-m",
               "dpconfig.entrypoints.mcp_server", "--root", "/abs/path/to/my-duckypad-profiles"]
    }
  }
}
```

The server is not part of the PyInstaller builds: the entry shim `duckypad_config` never imports it, so PyInstaller leaves the `mcp` package out. It runs from source only, on Windows, macOS and Linux.

## 2. Tools

Key numbers are the ones the tree's files use: `key3.txt` is key 3. A Pro tree has keys 1 to 20, encoder keys 21 to 26 and expansion keys 37 to 68 (slots 27 to 36 are the unused spare pads). A 2020 tree has keys 1 to 15. `model` is `"pro"` (the default) or `"2020"`, the layout of the tree, as the app asks when it opens a folder.

| Tool | What it does | Writes |
|---|---|---|
| `check_script` | Compiles a press script and an optional release script with the `allow_abort` / `dont_repeat` flags, exactly as Save does (`compile_service.compile_key`, then `compile_service.size_error`). `tree` supplies the `user_header.txt` that `USE_UH` reads; `USE_STDLIB` reads the app's cached stdlib (`shared.ext_lib_path`), or the built-in copy when there is none. Returns `ok`, `press_bytes`, `release_bytes`, and `errors`: per failing script its `line` (1-based, in the script), the compiler `message`, the `text` the app's dialog shows, and for an error in an imported line `imported_from` (`USE_UH` or `USE_STDLIB`) and `imported_line`. | nothing |
| `list_profiles` | The profiles in `profile_info.txt` order with their key numbers, the user header text, the profile limit of the model, and what the load left out (`not_loaded`: paths the app does not read; `lost_lines`: lines of `profile_info.txt` and `config.txt` it does not read), as `profile_store.load_tree` reports them, and `escaping_links`: the symlinks out of the root that the server did not open (§4). | nothing |
| `read_profile` | One profile: background and key-down colour, dim, landscape and encoder half-step settings, and every key with its number, kind (`key`, `encoder`, `expansion`), label lines, colour, flags and both scripts. A profile name matches ignoring case. `not_loaded`, `lost_lines` and `escaping_links` list what concerns this profile's folder. | nothing |
| `write_key` | Creates or changes one key. `changes` holds `script`, `release_script`, `name` (label line 1, needed for a new key), `name_line2`, `color` (`"#rrggbb"`; `""` uses the background), `allow_abort`, `dont_repeat`; an omitted field keeps its value. It compiles the key first; a script that does not compile writes nothing and comes back as `ok: false` with `errors` as above. Then it writes `key<N>.txt` and `key<N>.dsb`, the release pair when the release script is not blank, and `config.txt` when the label, colour or flags changed. | key files, `config.txt` |
| `write_profile_config` | Changes `bg_color`, `keydown_color` (`""` removes it), `dim_unused_keys`, `landscape`, `upper_encoder_halfstep`, `lower_encoder_halfstep`. | `config.txt`, only when it changes |
| `create_profile` | Adds an empty profile at the end: makes `profile_<name>/config.txt` and appends `<number> <name>` to `profile_info.txt` (made when the tree is new; the tree folder too). | new profile folder, `profile_info.txt` |

The tools return JSON objects (MCP structured content). A refusal comes back as a tool error whose text says why and what to do instead; so does a file the system refuses to read or write (`OSError`). Every tool also refuses a tree whose folder, or a user header read by `check_script`, is a symlink out of the root (§4).

Why these tools: the owner asked for compile, list, read and write. `create_profile` lets an agent start a new tree or add a profile without the app. Left out on purpose: deleting or renaming a key or profile, moving keys, and writing `user_header.txt` (a header change would need every key that uses `USE_UH` compiled and written again). Those stay in the app.

## 3. Write rules

The writes keep the rules of the app's Save (`tree_tools` module docstring):

- **Compiled like Save.** The `.txt` and `.dsb` of a key are written together, from one compile with the tree's user header. A tree whose `user_header.txt` cannot be read refuses every key write. `tests/mcp_server/test_tree_tools.py::test_save_of_the_written_tree_writes_the_same_files` loads a tree the tools wrote, compiles and saves it with `profile_store.write_profile_tree`, and checks every file is byte for byte the same, for both models.
- **Text files** are UTF-8 with LF (`text_io.write_text`, B54); CRLF in a script from the agent becomes LF.
- **`config.txt`** is written by `profile_store.config_text`, the writer Save uses (`profile_codec.format_config`). It is rewritten only when it changes, and only when the load read every line of it and the model writes back what the file holds; otherwise the tool refuses (B4). The second check catches a Pro tree opened as a 2020, whose keys 16 to 20 would be lost.
- **`profile_info.txt`** is only appended to, so lines the app does not read stay. The new number is one more than the largest; a number above the model's limit (31 on a 2020, 63 on a Pro, `profile_limit.max_profile_count`) is refused.
- **Nothing is deleted.** A cleared release script would need `key<N>-release.*` deleted, so it is refused; the app clears it instead.
- **Files the load left out stay as they are (B4).** A new key is refused while any `key<N>.txt`, `key<N>.dsb` or release file of its number is in the folder without a key `N` in `config.txt` (`list_profiles` shows them under `not_loaded`): writing would overwrite such a file, or bring an old release script back as the new key's.
- **Names.** A profile name the app would change (`profile_store.clean_input` with `MAX_PROFILE_NAME_LEN`: printable ASCII, no `< > : " / \ | ? *`, single spaces, at most 15 characters, no dot or space at the end) is refused, not changed, and so is one that clashes ignoring case with a profile in `profile_info.txt` or a `profile_*` folder (`profile_names.is_name_taken`, B12). Key label lines follow the editor's rule (`clean_input` with `KEY_NAME_MAX_CHAR_PER_LINE`, 7 characters).
- **One call at a time.** A lock serializes the tool calls (`mcp_app._run`).

## 4. Folders it never writes, and symlinks

- **A mounted duckyPad drive.** A folder whose path has a name matching `DP<digits>_<4 hex digits>` (the label `drive_wait.msc_disk_label` makes, `DP24_XXYY` for a Pro), ignoring case. macOS and Linux mount the drive at a folder of that name (`/Volumes/DP24_XXYY`). On Windows the drive is a letter, so the server also reads the volume label of the path's drive (`volume_label.volume_label`). Reading such a folder is allowed.
- **The `DUCKYPAD_MS_MOUNTPOINT` override.** When it is set, a path that contains its text anywhere, ignoring case, is refused too: in one folder name, or in the whole path, as the app matches the mount point (`hid_op.get_duckypad_drive_mac`), so `/media/me/PAD` works. The server reads the variable from its own environment, so a client must pass it in the server's `env` (in `.mcp.json`, `"env": {"DUCKYPAD_MS_MOUNTPOINT": "/media/me/PAD"}`; with `claude mcp add`, `-e DUCKYPAD_MS_MOUNTPOINT=/media/me/PAD`).
- **Symlinks.** Every write follows the symlinks of its tree folder and of each file and folder it writes (`tree_tools._writable`), then runs these checks and the root check on the real path. A profile folder, key file or `profile_info.txt` that links out of the root, onto a drive or into the app's data folder is refused.
- **The app's data folder** (`shared.app_save_path`): the backups and the 2020 mirror that Save and the 2020 dump rely on.

### Reads and symlinks

Reads follow the same rule as writes (owner request 2026-12-04): the real path of every folder and file the server opens must be inside the resolved root (`tree_tools._inside_root`). The test compares the real paths exactly, not through `_path_text`: lower-casing, which suits the mount-point match, would make `/data/Root` pass for `/data/root` on a case-sensitive file system. On a case-insensitive one (macOS, Windows) a link whose target is spelled with other letter case than `--root` is refused although it leads inside; the refusal is the safe side, and fixed by giving `--root` its real spelling.

- **A link that ends inside the root is allowed**, as on the write side. Only the real path counts, so a chain of links is judged by where it ends, and an intermediate hop outside the root does not matter if the last one is inside. The key, profile folder or header it leads to is read as an ordinary file.
- **A link that ends outside the root is refused**, never skipped without a word, never followed. A dangling link, or a loop, is judged by the path where its resolution stops: inside the root it reads as a missing file, outside it is refused as any other link. A Windows junction counts as a link: every entry is resolved, not only those `is_symlink` reports.
- **`tree`.** Every tool resolves the `tree` argument first; a tree folder that links out is a refusal (`'<tree>' is outside the root folder ...`).
- **`check_script`.** The `user_header.txt` of `tree` is resolved the same way and refused when it links out.
- **The load.** `profile_store.load_tree` opens whatever the tree names, links included; the GUI needs that and it is unchanged. The server looks first (`tree_tools._escaping_links`): it checks the real path of the tree's entries and of the entries in each `profile*` folder, which are the paths the load and its report touch, and collects those that end outside the root. Other folders are not looked into.
  - `list_profiles` and `read_profile` with such a link load a temp copy of the tree without it (`tree_copy.without_links`: every file in the tree and in its `profile*` folders, links inside the root copied as the file or folder they point to, dangling links and loops made again as links to a file that does not exist (never with their own link text, which could reach outside the root from the copy's place), other folders empty; the copy is deleted when the load returns) and name each one in `escaping_links`, as `profile_Work/key3.txt (a symlink to /elsewhere/x, outside the root)`. The rest of the tree is listed as usual. A profile folder that links out is not loaded, so its profile does not appear; a key file that links out reads as an empty script, so read `escaping_links` before trusting an empty key.
  - The write tools (`write_key`, `write_profile_config`, `create_profile`) refuse the whole tree while any such link exists, naming it, because they write at the paths the load reads. Remove or retarget the link in a file manager, then call again.
- A hard link to a file outside the root cannot be told from a file and is read; nothing can be written through it (§4, `_write`).
- A link swapped in by another process between the scan and the load is not caught (the same limit as §4 for writes).

The mount-point text and each path are compared in Unicode NFC (APFS opens the NFC and NFD spellings of a name as one folder). A `DUCKYPAD_MS_MOUNTPOINT` of only whitespace refuses every write: the app takes it as set, and it then matches every drive. An empty value counts as unset, as in the app.

Each file is written to a new temp file in its folder and renamed onto the target (`tree_tools._write`), so a hard link from the tree to a file elsewhere is replaced, not written through.

Limits:

- A folder on the path that another process swaps for a symlink between the check and the write is not caught; the checks guard against links that are there when the call starts, not against a process racing the server.
- A write of several files (a key's `.txt`, `.dsb`, release pair, then `config.txt`; a new profile's `config.txt`, then `profile_info.txt`) is not one transaction: a failure part way leaves the files written before it.

## 5. Working next to the app

The app holds the opened folder in memory, and its Save makes the folder equal to that model. Close the folder in the app (or open it again after the agent's writes) before saving there, or the app writes its copy over the agent's work. The server holds no state between calls: each call loads the tree again.

## 6. Code

| Module | Responsibility |
|---|---|
| `tree_tools` | The tools as plain functions over a `Workspace` (root, app-data folder, stdlib cache, label lookup), `Target` (tree, model) and the edit records `KeyEdit` and `ProfileEdit`; `RefusedError`; `device_drive_name`. No MCP SDK import, so the tests call it directly. |
| `tree_copy` | `without_links`: the temp copy of a tree that the reads load when it holds symlinks out of the root (§4). |
| `mcp_app` | `build_server(Workspace)`: an `mcp.server.MCPServer` named `duckypad` with the six tools, their argument descriptions and hints (`read_only_hint` on the three readers), `RefusedError` turned into `ToolError`; `main(argv)` parses `--root` and runs stdio. |
| `__main__` | `python -m dpconfig.entrypoints.mcp_server` calls `mcp_app.main`. |

The layer contract `MCP_SERVER` in `tests/test_layer_contract.py` keeps the package away from Tk and from every module that reaches a device (the HID and drive adapters, `file_sync`, `drive_wait`, the Connect, Save and Export flows, `device_wiring`), and only `mcp_app` imports the SDK (`mcp`, `pydantic`). The SDK diverts the process's stdout to stderr while it serves, so the app's `console` lines cannot break the protocol.

Tests: `tests/mcp_server/` (Tk-free; `test_mcp_app.py` also starts the module as a subprocess and calls it over stdio).
