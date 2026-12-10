# MCP server (F4)

Current-code references name the module and symbol.

The MCP server lets an agent (Claude Code or any other MCP client) draft duckyScript, check it with the real compiler, and save it into a profile folder on the computer. It is the package `dpconfig.entrypoints.mcp_server` and runs over stdio.

It never talks to a duckyPad (owner decision 2026-12-04). It sends no HID command, writes nothing to the Pro's USB drive, and never resets or reboots a pad. To put a Pro profile the agent wrote on a pad, zip its `profile_<name>` folder, Connect the pad in the duckyPad Configurator, Import the zip and Save ([user-flows.md §8](user-flows.md)). A `"2020"` tree must not be zipped as it is: Import reads the Pro layout (`profile_reader.import_profile_single`, no 2020 conversion) and would move or drop keys. For a 2020: with no pad plugged in, press Connect, click OK to select a local folder, pick the tree's folder and answer that it is from a duckyPad 2020 ([user-flows.md §3](user-flows.md)), Export the profile (Export writes the Pro layout), then plug in the 2020, Connect, Import that exported zip and Save. Import refuses a name the pad already has (`save_flow.IMPORT_CLASH_TEXT`), so the user renames or removes that profile first. `test_tree_tools.test_the_2020_deploy_route_of_the_instructions_keeps_every_key` checks that this route keeps every key and that a zip of the folder does not. The app's Save then applies every safety rule (backup, delete confirm, protected paths). To review the work first, open the folder in the app as a local folder ([user-flows.md §3](user-flows.md)); a Save there writes that folder, not the pad. Agent chat inside the app is out of scope (owner decision 2026-12-01).

Follow-ups ([roadmap.md](roadmap.md)): F12 tests how well an agent uses these tools and tunes them from the results ([mcp-evals.md](mcp-evals.md): the harness, the runs, the changes made and the ones still open); F11 ships the server with the app, sets it up from the app and tells users it exists. Until then it runs from a source checkout only.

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

Key numbers are the ones the tree's files use: `key3.txt` is key 3. A Pro tree has keys 1 to 20 (4 per row in portrait, key 1 top left), encoder keys 21 to 26 and expansion keys 37 to 68 (slots 27 to 36 are the unused spare pads). Keys 21, 22, 23 turn encoder 1, the upper knob, clockwise and counter-clockwise and push it; 24, 25, 26 do the same for encoder 2, the lower knob (upstream duckyPad-Pro `doc/duckyscript_info.md`, Key ID, and the firmware's `RE1_CW` to `RE2_SW`, [mcp-evals.md §5.1](mcp-evals.md) P6). Expansion module 1 channels 1 to 8 are keys 37 to 44, module 2 45 to 52, and so on. A 2020 tree has keys 1 to 15 (3 per row) and no encoders or expansion modules; a higher key number is refused with that reason ([mcp-evals.md §5.1](mcp-evals.md) P10). `model` is `"pro"` (the default) or `"2020"`, the layout of the tree, as the app asks when it opens a folder.

| Tool | What it does | Writes |
|---|---|---|
| `check_script` | Compiles a press script and an optional release script with the `allow_abort` / `dont_repeat` flags, exactly as Save does (`compile_service.compile_key`, then `compile_service.size_error`). `tree` (default `"."`, as in every tool) supplies the `user_header.txt` that `USE_UH` reads, as `write_key` does; `USE_STDLIB` reads the app's cached stdlib (`shared.ext_lib_path`), or the built-in copy when there is none. Returns `ok`, `press_bytes`, `release_bytes`, and `errors`: per failing script its `line` (1-based, in the script), the compiler `message`, the `text` the app's dialog shows, for an error in an imported line `imported_from` (`USE_UH` or `USE_STDLIB`) and `imported_line`, and a `hint`: for an unknown name (`Unknown symbol`, or the first word of an `Unknown command` line) the compiler names that look like it (`difflib`) and a pointer to `list_keywords`, none when that word is already a compiler name (then the syntax around it is wrong); for `Function X() not found` when the tree's header defines `X` (`FUN` or `FUNCTION`) and the script has no `USE_UH`, that the line is missing, and the same with `USE_STDLIB` for a function of the standard library the server compiles with (`X() is defined in the duckyScript standard library: add a USE_STDLIB line before the call.`; the header wins when both define `X`). A `USE_UH` in a tree with no (or an empty) header gets the `message` `USE_UH needs the tree's user_header.txt; there is none in '<tree>', or it is empty.` (the root as `'.' (the root folder)`) in place of the compiler's `Unknown symbol "USE_UH"`; `write_key` returns the same errors. | nothing |
| `list_keywords` | Every name the pinned compiler knows (`dsvm_common`), grouped: `commands`, `functions`, `modifiers`, `keys`, `media_keys`, `mouse_buttons`, `variables`, `directives` (`USE_UH`, `USE_STDLIB`, the import lines the app reads before it compiles), `stdlib_functions` (each function of the standard library the server compiles `USE_STDLIB` with, with its arguments: `WAITKEY(key_id)`, `MAX(a, b)`), and a short `usage` line. The compiler names are read from the compiler, so they follow the pin; the stdlib functions from the app's cache, else the built-in copy (`keywords.defined_functions`). | nothing |
| `list_profiles` | The profiles in `profile_info.txt` order with their key numbers, the user header text, the profile limit of the model, and what the load left out (`not_loaded`: paths the app does not read; `lost_lines`: lines of `profile_info.txt` and `config.txt` it does not read), as `profile_store.load_tree` reports them (§4). | nothing |
| `read_profile` | One profile: background and key-down colour, dim, landscape and encoder half-step settings, and every key with its number, kind (`key`, `encoder`, `expansion`), `role` (where it is: `row 2, column 1 (portrait)`; a Pro profile set to landscape turns the grid as the app draws it, so key 1 is `row 4, column 1 (landscape)`; `encoder 1 (upper knob) clockwise`, `expansion module 1 channel 1`), label lines, colour, flags and both scripts. A profile name matches ignoring case. `not_loaded` and `lost_lines` list what concerns this profile's folder. | nothing |
| `write_key` | Creates or changes one key. `changes` holds `script`, `release_script`, `name` (label line 1, needed for a new key), `name_line2`, `color` (`"#rrggbb"`; `""` uses the background), `allow_abort`, `dont_repeat`; an omitted field keeps its value. It compiles the key first; a script that does not compile writes nothing and comes back as `ok: false` with `errors` as above. Then it writes `key<N>.txt` and `key<N>.dsb`, the release pair when the release script is not blank, and `config.txt` when the label, colour or flags changed. It deletes nothing, so it refuses to clear a release script; the refusal gives the route (`clear_key`, then `write_key` again with what `read_profile` showed). | key files, `config.txt` |
| `clear_key` | Removes one key the load read: `config.txt` without the key's lines (written as `write_key` writes it), then deletes those of `key<N>.txt`, `key<N>.dsb`, `key<N>-release.txt` and `key<N>-release.dsb` that exist, as one change (§3). Returns `deleted` and `written`. Refuses an empty key, a number whose files the load left out, and a key file that is a folder. | `config.txt`; deletes the key's files |
| `write_profile_config` | Changes `bg_color`, `keydown_color` (`""` removes it), `dim_unused_keys`, `landscape`, `upper_encoder_halfstep`, `lower_encoder_halfstep`. | `config.txt`, only when it changes |
| `create_profile` | Adds an empty profile at the end: makes `profile_<name>/config.txt` and appends `<number> <name>` to `profile_info.txt` (made when the tree is new; the tree folder too). | new profile folder, `profile_info.txt` |

The tools return JSON objects (MCP structured content). A refusal comes back as a tool error whose text says why and what to do instead; so does a file the system refuses to read or write (`OSError`). Both name paths under the root only: `'pad/profile_Work'`, and the root itself as `'.' (the root folder)` (`paths.shown`); the root's own path is taken out of the texts the server passes on (`paths.shorten`). The one absolute path a refusal names is where a link out of the root leads (§4). Every tool also refuses a tree that holds a symlink out of the root, or whose folder, or a user header read by `check_script`, is one (§4).

Why these tools: the owner asked for compile, list, read and write. `list_keywords` and the `hint` came from the F12 evals ([mcp-evals.md](mcp-evals.md)): without them agents guessed media key names (`MEDIA_NEXT` for `MK_NEXT`) for many calls. `create_profile` lets an agent start a new tree or add a profile without the app. `clear_key` is the smallest key delete (owner decision 2026-12-05, F12 P9). Left out on purpose: deleting, renaming or moving a profile, and writing `user_header.txt` (a header change would need every key that uses `USE_UH` compiled and written again). Those stay in the app.

Every client also reads the server's instructions (`mcp_app.INSTRUCTIONS`, sent at connect). Besides the tree, model and key-number rules they tell the agent what the F12 evals showed it got wrong ([mcp-evals.md](mcp-evals.md)): how a profile reaches the pad (a Pro tree: zip the `profile_<name>` folder, Connect, Import the zip, Save; a 2020 tree: open it as a local folder, Export, then Connect, Import that zip, Save, never the folder zipped as it is); that `list_keywords` has the duckyScript names and the standard library's functions, which a script calls after a `USE_STDLIB` line; that a label is two lines of up to 7 characters (`name`, `name_line2`); what keys 21 to 26 and the expansion keys are, and that a 2020 has neither; that `check_script` reads the tree's header; what `clear_key` deletes, that nothing else is deleted, and how to drop only a release script; and that no tool deletes, renames or moves a profile or writes `user_header.txt`, so the agent must not imitate one (for example by copying a profile under a new name) and sends the user to the Configurator. The drive refusal gives the Pro steps and points a 2020 tree to the instructions.

## 3. Write rules

The writes keep the rules of the app's Save (`tree_tools` module docstring):

- **Compiled like Save.** The `.txt` and `.dsb` of a key are written together, from one compile with the tree's user header. A tree whose `user_header.txt` cannot be read refuses every key write. `tests/mcp_server/test_tree_tools.py::test_save_of_the_written_tree_writes_the_same_files` loads a tree the tools wrote, compiles and saves it with `profile_store.write_profile_tree`, and checks every file is byte for byte the same, for both models.
- **Text files** are UTF-8 with LF (`text_io.write_text`, B54); CRLF in a script from the agent becomes LF.
- **`config.txt`** is written by `profile_store.config_text`, the writer Save uses (`profile_codec.format_config`). It is rewritten only when it changes, and only when the load read every line of it and the model writes back what the file holds; otherwise the tool refuses (B4). The second check catches a Pro tree opened as a 2020, whose keys 16 to 20 would be lost.
- **Unread lines.** The server instructions direct clients to `read_profile`'s `lost_lines`. If it lists an unread `config.txt` line, `write_key`, `clear_key` and `write_profile_config` refuse edits to that profile, including script-only edits. The client can identify the blocking line before attempting a write.
- **`profile_info.txt`** is only appended to, so lines the app does not read stay. The new number is one more than the largest; a number above the model's limit (31 on a 2020, 63 on a Pro, `profile_limit.max_profile_count`) is refused.
- **Only `clear_key` deletes, and only one key's own files** (owner decision 2026-12-05): `key<N>.txt`, `key<N>.dsb`, `key<N>-release.txt` and `key<N>-release.dsb` of a key the load read, after `config.txt` is written without the key's lines (with the checks above). Each file goes through the same root, drive, app-data and link checks as a write, before anything changes; the entry in the profile folder is removed, so a link inside the root goes and its target stays. Nothing else is ever deleted: a cleared release script in `write_key` would need `key<N>-release.*` deleted, so it is refused (`clear_key`, then `write_key` again, does it); no profile folder, `profile_info.txt` line or user header is deleted. `test_clear_key.test_the_cleared_tree_is_what_save_writes` checks the result against Save for both models.
- **Files the load left out stay as they are (B4).** `clear_key` refuses a key number whose files are in the folder without a key in `config.txt`. A new key is refused while any `key<N>.txt`, `key<N>.dsb` or release file of its number is in the folder without a key `N` in `config.txt` (`list_profiles` shows them under `not_loaded`): writing would overwrite such a file, or bring an old release script back as the new key's.
- **Names.** A profile name the app would change (`profile_store.clean_input` with `MAX_PROFILE_NAME_LEN`: printable ASCII, no `< > : " / \ | ? *`, single spaces, at most 15 characters, no dot or space at the end) is refused, not changed, and so is one that clashes ignoring case with a profile in `profile_info.txt` or a `profile_*` folder (`profile_names.is_name_taken`, B12). Key label lines follow the editor's rule (`clean_input` with `KEY_NAME_MAX_CHAR_PER_LINE`, 7 characters).
- **One change per call.** A tool that changes several files changes all of them or none (`tree_change.apply`): `write_key` the key's `.txt`, `.dsb` and release pair, then `config.txt`; `clear_key` `config.txt`, then the key's files; `create_profile` the tree and profile folders, `config.txt`, then `profile_info.txt`. Every path is checked (§4) and every text encoded before the first change, so a refusal changes nothing. Each file is written to a new hidden file next to it, flushed to disk (`fsync`) and renamed onto the target, after a copy of the old file is kept beside it; a file to delete is first renamed to a hidden name. When a step fails, the steps before it are taken back in reverse order (the kept copy renamed back, a new file or folder removed, a moved file renamed back) and the error comes back as before, with the tree byte for byte as the call found it. When taking a step back fails too, the error (`tree_change.PartialChangeError`, passed on as `A file could not be read or written: ...`) names the step that failed and what each step left, for example `pad/profile_Work/key1.txt has the new content (its old content is in pad/profile_Work/.key1.txt.<random>.tmp)`. The order keeps even that tree readable without loss: key files go before `config.txt`, so a new key's leftover files are reported as not loaded; `config.txt` goes before `clear_key`'s files, so a leftover key file is reported as not loaded, never loaded as a key without its script; the `profile_info.txt` line goes last, so a leftover profile folder is reported as unlisted. The hidden files (`.<name>.<random>.tmp`) are deleted once every change is in; one that cannot be deleted is logged and left, and the load never reads it (`sync_plan.is_duckypad_file`). `tests/mcp_server/test_write_faults.py` fails every disk change of every writing tool in turn and checks what `profile_store.load_tree` reads after.
- **One call at a time.** A lock serializes the tool calls (`mcp_app._run`).

## 4. Folders it never writes, and symlinks

- **A mounted duckyPad drive.** A folder whose path has a name matching `DP<digits>_<4 hex digits>` (the label `drive_wait.msc_disk_label` makes, `DP24_XXYY` for a Pro), ignoring case. macOS and Linux mount the drive at a folder of that name (`/Volumes/DP24_XXYY`). On Windows the drive is a letter, so the server also reads the volume label of the path's drive (`volume_label.volume_label`). Reading such a folder is allowed.
- **The `DUCKYPAD_MS_MOUNTPOINT` override.** When it is set, a path that contains its text anywhere, ignoring case, is refused too: in one folder name, or in the whole path, as the app matches the mount point (`hid_op.get_duckypad_drive_mac`), so `/media/me/PAD` works. The server reads the variable from its own environment, so a client must pass it in the server's `env` (in `.mcp.json`, `"env": {"DUCKYPAD_MS_MOUNTPOINT": "/media/me/PAD"}`; with `claude mcp add`, `-e DUCKYPAD_MS_MOUNTPOINT=/media/me/PAD`).
- **Symlinks.** Every write follows the symlinks of its tree folder and of each file and folder it writes (`paths.writable`), then runs these checks and the root check on the real path. A profile folder, key file or `profile_info.txt` that links out of the root, onto a drive or into the app's data folder is refused.
- **The app's data folder** (`shared.app_save_path`): the backups and the 2020 mirror that Save and the 2020 dump rely on.

### Reads and symlinks

Reads follow the same rule as writes (owner request 2026-12-04): the real path of every folder and file the server opens must be inside the root (`paths.inside_root`).

- **A link that ends inside the root is allowed**, as on the write side. Only the real path counts, so a chain of links is judged by where it ends, and an intermediate hop outside the root does not matter if the last one is inside. The key, profile folder or header it leads to is read as an ordinary file.
- **A link that ends outside the root is refused**, never skipped without a word, never followed. A dangling link, or a loop, is judged by the path where its resolution stops: inside the root it reads as a missing file, outside it is refused as any other link. A Windows junction counts as a link: every entry is resolved, not only those `is_symlink` reports.
- **The inside test is on identity** (`paths.under_root`: the real path, or one of its parents, is the same folder as the root, by `samefile`), not on the spelling. A `--root` given in other letter case than the folder has, or through a firmlink (`/System/Volumes/Data/...`), still holds the links that lead into it. The paths are not lower-cased as `_path_text` does for the mount-point match: that would let `/data/Root` pass for `/data/root` on a case-sensitive file system.
- **`tree`.** Every tool resolves the `tree` argument first; a tree folder that links out is a refusal (`'<tree>' is outside the root folder ...`).
- **`check_script`.** The `user_header.txt` of `tree` is resolved the same way and refused when it links out.
- **The load.** `profile_store.load_tree` opens whatever the tree names, links included; the GUI needs that and it is unchanged. The server looks first (`paths.escaping_links`): it checks the real path of the tree's entries and of the entries in each `profile*` folder, which are the paths the load and its report touch. Other folders are not looked into. A folder that cannot be listed is left to the load, which refuses it as before (`The profile tree ... cannot be read`).
  - Every tool that loads the tree (`list_profiles`, `read_profile`, `write_key`, `clear_key`, `write_profile_config`, `create_profile`) refuses it while any such link exists. The refusal names each link by its path under the root, and where it leads, so the agent can tell the user which to remove or retarget: `pad/profile_Work/key3.txt (a symlink to /elsewhere/x)`. It does not list the profiles that are fine, and it never opens the file behind the link.
- A hard link to a file outside the root cannot be told from a file and is read; nothing can be written through it (§3, `tree_change`).
- A link swapped in by another process between the scan and the load is not caught (the same limit as §4 for writes).

The mount-point text and each path are compared in Unicode NFC (APFS opens the NFC and NFD spellings of a name as one folder). A `DUCKYPAD_MS_MOUNTPOINT` of only whitespace refuses every write: the app takes it as set, and it then matches every drive. An empty value counts as unset, as in the app.

Each file is written to a new temp file in its folder and renamed onto the target (`tree_change`, §3), so a hard link from the tree to a file elsewhere is replaced, not written through.

Limits:

- A folder on the path that another process swaps for a symlink between the check and the write is not caught; the checks guard against links that are there when the call starts, not against a process racing the server.
- A call stopped from outside part way (the process killed, a crash, a power cut) is not taken back: there is no error to catch. Each file is whole, old or new, since it is flushed before its rename, and the order of §3 leaves a tree the load reads without loss: a leftover file is reported as not loaded or unlisted, and the server's hidden files are not read. The folder is not flushed after a rename, so a power cut can undo a rename; that file then holds its old content.
- Another process that writes the same files during a call (the app's Save, §5) is not caught either: taking a step back puts back the content the call found.

## 5. Working next to the app

The app holds the opened folder in memory, and its Save makes the folder equal to that model. Close the folder in the app (or open it again after the agent's writes) before saving there, or the app writes its copy over the agent's work. The server holds no state between calls: each call loads the tree again.

## 6. Agent evals (F12)

`tools/mcp_evals/` runs Claude Code in headless mode against this server on seeded temp trees and scores what it wrote with `profile_store.load_tree`, the compiler and Save's writer. It is local only and makes paid model calls, so only the owner starts it. Rerun it after a change to a tool, its description, the instructions or a refusal text. How to run it, the task set and the results: [mcp-evals.md](mcp-evals.md).

## 7. Code

| Module | Responsibility |
|---|---|
| `tree_tools` | The tools as plain functions over a `Workspace` (root, app-data folder, stdlib cache, label lookup), `Target` (tree, model) and the edit records `KeyEdit` and `ProfileEdit`; the key roles (`_role`) and the header and import errors (`_no_header_message`, `_import_hint`). No MCP SDK import, so the tests call it directly. |
| `paths` | `Workspace`, `RefusedError` and the root and write guards: `inside_root`, `under_root`, `escaping_links`, `writable`, `device_drive_name`, and the path texts of refusals (`shown`, `shorten`). |
| `tree_change` | `apply`: one call's file changes (`Put`, `Remove`, `MakeFolder`) made as one, all of them or none, with what takes each back kept on disk; `PartialChangeError` when taking one back fails too (§3). Every disk change goes through five small functions (`_new_file`, `_rename`, `_delete`, `_make_folder`, `_delete_folder`), which the fault tests fail in turn. |
| `keywords` | `list_keywords` and the `hint` of an unknown name: the compiler's names from `dsvm_common`, grouped (`keyword_groups`), and the closest ones (`difflib`); the functions a user header or the stdlib defines (`defined_functions`). |
| `mcp_app` | `build_server(Workspace)`: an `mcp.server.MCPServer` named `duckypad` with the eight tools, the `INSTRUCTIONS` every client reads, the argument descriptions and hints (`read_only_hint` on the four readers), `RefusedError` turned into `ToolError`; `main(argv)` parses `--root` and runs stdio. |
| `__main__` | `python -m dpconfig.entrypoints.mcp_server` calls `mcp_app.main`. |

The layer contract `MCP_SERVER` in `tests/test_layer_contract.py` keeps the package away from Tk and from every module that reaches a device (the HID and drive adapters, `file_sync`, `drive_wait`, the Connect, Save and Export flows, `device_wiring`), and only `mcp_app` imports the SDK (`mcp`, `pydantic`). The SDK diverts the process's stdout to stderr while it serves, and `main` starts the log first (`log_setup.configure`, [logging.md](logging.md)), which sends the app's `console` lines to stderr and the log file, so they cannot break the protocol at any time. A line logged during a tool call names that tool in its operation field (`mcp_app._run` sets the context variable `mcp_app._TOOL` for the call); other lines hold `-`.

Tests: `tests/mcp_server/` (Tk-free; `test_mcp_app.py` also starts the module as a subprocess and calls it over stdio).
