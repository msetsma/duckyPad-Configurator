# Logging (F16)

The core process, the `push` command, the MCP server and the new app's shell write one log format to stderr and to a rotated file each; the shell's file also holds the React page's errors and warnings. The Tk app does not change (D16): it prints what it always printed and writes no file.

## 1. Where the lines go

| Program | stderr | File | `console_log.console` |
|---|---|---|---|
| Core process (`core.main`) | yes; the shell appends it to `<app log dir>/core.log` | `<app data>/logs/core_process.log` | in the log (stderr and file), never stdout |
| `push` (`cli.__main__.main`) | yes | `<app data>/logs/cli.log` | stays the command's own output on stdout, out of the file |
| MCP server (`mcp_app.main`) | yes | `<app data>/logs/mcp_server.log` | in the log (stderr and file), never stdout |
| New app's shell and page (`app/src-tauri/src/shell_log.rs`) | yes | `<app data>/logs/shell.log` | none |
| Tk app | unchanged | none | stdout, bare message, as before |

`<app data>` is `shared.app_save_path` (the folder of the backups). `<app log dir>` is Tauri's `app_log_dir`.

The new app's More menu has a **Logs** item: it sends `open_app_folder` with `folder` `logs`, and the core shows `<app data>/logs` (`log_setup.LOG_DIR`) in the OS file browser, as it shows the backups folder, without the backups notice. The Tk app has no such item (D16).

The shell finds `<app data>` from Tauri's `data_dir`, the folder platformdirs starts from (`shell_log::log_dir`: `dekuNukem/duckypad_config/logs` on Windows, `duckypad_config/logs` elsewhere), or from the variable platformdirs reads first when it names an absolute folder (`shell_log::data_root`: `WIN_PD_OVERRIDE_APPDATA` on Windows, `XDG_DATA_HOME` on macOS; on Linux Tauri reads `XDG_DATA_HOME` itself). It logs its start with the app's version, the core's start error, the core's exit code when the core ends while the window stays open (INFO for 0, ERROR otherwise; a normal close ends the shell first and logs none), the forced close's question and a window state it cannot write. The page sends its lines with the `page_log` command (logger `page`, `error` or `warning` only, cut to 4000 characters):

- an uncaught error or unhandled rejection (`app/src/pageLog.ts`), ERROR, as the error's type, where it was thrown and its stack frames, never its message;
- a card in the page's error list (`CoreClient.addError`, `replaceError`), WARNING, as the card's title only (`Command failed (internal)`, `Core error (busy)`, `Unreadable line from the core`, ...), never its detail;
- the core stopped (could not start, ended, does not answer), ERROR, as the text the page shows.

`push` keeps the console out of its file because the console echoes every dialog, and a compile error quotes the script line that failed.

## 2. Format

```
2026-12-09T16:34:04.429-05:00 INFO dpconfig.save [save] step sync done in 3.812 s
```

Local time in ISO 8601 with milliseconds and UTC offset, level, logger name, the running operation (the shell writes `-` on every line, its loggers are `shell` and `page`) in brackets (`-` when none), message (`log_setup.LOG_FORMAT`). The core takes the operation from `AppState.operation` (`save`, `connect`, `open_folder`, `other_session`, ...); `push` and `flash` write their command name (`cli.__main__.operation_of`); the MCP server writes the name of the tool whose call logged the line (`check_script`, `write_key`, ...; `mcp_app._TOOL`, a context variable `mcp_app._run` sets for the call from the tool function's own name, `mcp_app._as_tool`), and `-` for a line logged outside a call (the SDK's own lines, another thread). Only the tool's name goes in, never its arguments.

## 3. Levels

INFO by default. `DUCKYPAD_LOG_LEVEL=DEBUG` (any level name, any case) sets the app's loggers (`dpconfig.*`, `duckypad.*`) to that level. Library loggers (the MCP SDK, urllib3) stay at INFO or above whatever the variable says: the MCP SDK's DEBUG lines carry the tool arguments, script text included. There is no setting in the UI.

## 4. Files and size

Each file rotates at 1 MB and keeps 3 old files (`<name>.log.1` to `.3`; `logging.handlers.RotatingFileHandler`, in the shell `shell_log::LogFile`, which opens the file for each record so no handle of its own blocks the rename). Files are UTF-8; a character UTF-8 cannot take (a lone surrogate of a path) is written as a backslash escape. A log folder that cannot be made leaves the file out with one warning on stderr; the program runs on.

Limit: two processes of one program share one file (two MCP servers, a `push` and a `flash` at once). On Windows a rollover then fails, since the OS refuses to rename a file another process has open. The handler (`log_setup._SharedRotatingFileHandler`) keeps appending to the current file and drops no record, so the file grows past 1 MB until a rollover succeeds, at the first record written after only one process still has it open. On macOS and Linux the rename succeeds; the other process writes on into the renamed file until it ends.

The shell's `core.log` is moved to `core.log.1` when the core starts and the file is over 1 MB (`app/src-tauri/src/core_log.rs`). The cap applies only at that start: one long run of the core grows `core.log` without limit, and `core.log.1` keeps the size `core.log` had when it was moved.

## 5. Save step times

Save logs one INFO line per step on the logger `dpconfig.save` (`step_timer.timed`, timed by `SaveDeps.clock`, `time.monotonic` by default):

| Step | What it times |
|---|---|
| `compile` | every key's compile |
| `write_tree` | the model tree written to the new backup (or the export's temp folder) |
| `find_target` | a Pro's drive found by its label (may reboot the pad into MSC) |
| `plan` | the MD5 scan and the sync plan (twice when stale key files are released) |
| `device_backup` | the copy of the device's tree to app data |
| `sync` | the file operations on the device |
| `eject` | a Pro's eject |
| `reboot` | the reset command |
| `mirror` | a 2020's HID mirror refresh |
| `show_profile` | the wait for the rebooted pad and the profile switch (F13) |
| `prune` | old backups deleted (F10) |
| `save` | the whole Save, from the first check to the end |

A step that ends by an exception logs `stopped` instead of `done`. In a `push` on a Pro the lines read, in order: compile, write_tree, find_target, plan, device_backup, sync, eject, reboot, show_profile, prune, save.

## 6. What never goes into a log

Script text, typed `STRING` text and header text. Lines hold names, paths, counts and durations. The page logs no error message and no card detail, since a compile error or a JavaScript error message can quote a script line or a key name; `app/src/pageLog.test.tsx` checks that a secret in an error's message, a rejection's value and a core error's message stays out of the logged lines. `tests/cli/test_push_log.py` pushes a folder with a secret in a `STRING`, a `STRINGLN` and the user header at DEBUG and checks that neither the file nor stderr holds it; `tests/mcp_server/test_mcp_stdio_log.py` does the same for a `check_script` call to the MCP server, and checks that a line logged during a call names that tool while the lines another thread logs meanwhile keep `-`.

## 7. Failures

A logging failure never stops an operation; the shell drops a record it cannot write. B177: a write the OS refuses (a dead pipe) goes to `logging.Handler.handleError`. B178: a line stderr's codec refuses (a cp1252 pipe on Windows) is written with backslash escapes. Both hold for the stderr handler of all three programs; the file is UTF-8.
