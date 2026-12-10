# Architecture

The app is one Python 3 package, `src/dpconfig/`, split into four layers with imports pointing only downwards. Four entrypoints sit on top: the Tk GUI, the core process for the new UI, the command line (`push` and `flash`), and the MCP server.

Long-form module tables live in [[docs/architecture.md]]. This file keeps the shape and the rules that hold it together.

## Layers

Four folders under [[src/dpconfig]], each a layer. A module may import its own layer and the layers below it, never above.

- [[src/dpconfig/domain]] holds the pure model and rules: profiles, keys, slot numbering, the `config.txt` codec, sync planning. No file, network or device access.
- [[src/dpconfig/adapters]] touches the outside world: profile files, HID, mounted drives, HTTP, app-data folders.
- [[src/dpconfig/service_layer]] holds the use cases (Connect, Save, Import, Export), the GUI state and the toolkit-neutral UI flows. It talks to the UI through the protocols in [[src/dpconfig/service_layer/ui_ports.py]].
- [[src/dpconfig/entrypoints]] wires the layers into a running program.

Only the entry shims ([[src/duckypad_config.py]], [[src/duckypad_core.py]]) and the build scripts sit flat in `src/`. Code imports app modules as `from dpconfig.<layer> import X`, never by bare name.

### Layer contract test

[[tests/test_layer_contract.py]] checks every import in the package, function-level imports included, against a per-layer allow list and deny list.

The domain may not import `os`, `hid`, `requests` or `tkinter`. The service layer may not import `os`, `subprocess` or [[src/dpconfig/adapters/shared.py]]. Every app module must fall under exactly one contract, so a new folder fails the test until someone gives it one. The rule for changes is to edit the contract on purpose, never to route around it.

The same file pins which adapter names [[src/dpconfig/service_layer/connect_flow.py]] and [[src/dpconfig/service_layer/save_flow.py]] may import. Those flows reach `profile_store`, `device_backup` and `profile_transfer` only through [[src/dpconfig/service_layer/ui_ports.py#ConnectDeps]] and [[src/dpconfig/service_layer/ui_ports.py#SaveDeps]], which keeps them testable with record fakes.

### Import contract test

[[tests/test_import_contracts.py#test_import_contracts_hold]] runs import-linter on the contracts in `[tool.importlinter]` of [[pyproject.toml]]. Unlike the layer contract test, it follows imports transitively.

The contracts: the four layers import only downwards; the four programs (Tk, MCP server, core process, CLI) never import each other; the domain never reaches `hid`, `requests`, `tkinter` or `win32api`; the service layer never reaches Tk, `mcp` or `pydantic`; shared entrypoint code never reaches Tk; the MCP server never reaches `hid`, Tk or any device module of the layer contract test (a second test keeps the two lists equal); the core process and the CLI never reach Tk or `mcp`. A broken contract prints the whole import chain with line numbers. The layer contract test keeps the direct imports and the third-party allow lists, which import-linter cannot express.

### Where toolkit-neutral code goes

UI logic that is not Tk goes to the service layer if it meets that contract as is. If it needs `os`, `subprocess`, `webbrowser`, `certifi` or `shared`, it goes to [[src/dpconfig/entrypoints/common]] instead.

[[src/dpconfig/entrypoints/common/device_wiring.py]] is the main example. It composes the device, sync and file adapters into the deps records that Connect, Save and Export take, so both UIs share one wiring.

## Entrypoints

Four programs share the layers below. Each has its own extra import check in the layer contract.

### Tk GUI

The original window. [[src/duckypad_config.py]] holds the version and changelog and calls [[src/dpconfig/entrypoints/tk/tk_gui.py#main]], which builds the window and runs the Tk main loop.

Importing `tk_gui` builds nothing; the only import-time side effect is setting `SSL_CERT_FILE`. Port builders in `tk_gui` are rebuilt on every call so tests can swap adapters after import. The Tk UI is frozen, see [[decisions#Tk UI is frozen]].

### Core process

The app without a window, for the new UI. It speaks JSON lines over stdio and owns all state; the protocol is in [[new-ui#Core protocol]].

[[src/dpconfig/entrypoints/core_process/core.py#Core]] reads lines on the main thread and runs edits and operations in order on one flow thread. [[src/dpconfig/entrypoints/core_process/operations.py#Operations]] drives the same Connect and Save flows the Tk GUI uses. [[src/dpconfig/entrypoints/core_process/editor.py#Editor]] maps editor commands onto the four UI flows. The process must not import any UI library or the MCP server.

### Push command

`push` runs Connect and Save without a window, with a local profile folder as the model (F13). It must not import a UI library, the MCP server or the core process.

The command line [[src/dpconfig/entrypoints/cli/__main__.py#run]] dispatches `push` and `flash` (see [[architecture#Entrypoints#Firmware flash]]); both use the exit codes 0 done, 1 stopped, 2 a request that cannot start.

[[src/dpconfig/entrypoints/cli/push.py#push]] calls the same Connect and Save flows with the headless ports of [[src/dpconfig/entrypoints/cli/headless.py#HeadlessDialogs]], which refuse every data-guarding question unless `--yes`, and the `device_wiring` adapters through [[src/dpconfig/entrypoints/cli/push.py#PushAdapters]]. The device then equals the folder, except what the target's load skipped (B4). A folder whose own load left out keys, profile folders or lines is refused before any device step, since Save would delete the device's copy without a question; `--allow-skipped` pushes it and keeps those files on the device. F8's Deploy can call the same function. Details in [[docs/hid-dev-loop.md]] section 3.2.

Every device step runs inside [[src/dpconfig/service_layer/flash.py#one_core_lock]], the one-core lock `flash` also takes (B185): while a core of the new app holds it, `push` refuses before the scan and writes nothing.

### Firmware flash

`flash` puts a firmware file on a duckyPad, from the command line or the new app's button (F17). Every check runs before the first write; a Pro gets a file copy to its SD card, a 2020 only the manual DFU steps.

[[src/dpconfig/service_layer/flash.py#flash]] takes the file from `--file` or the newest official release ([[src/dpconfig/adapters/firmware_fetch.py#newest_release]]) and checks it against the pad's model with [[src/dpconfig/domain/fw_image.py#check_image]]: the name, the size, the image header and the CRC32 or DFU CRC. It then checks the firmware window and asks the questions that guard the pad through the port [[src/dpconfig/service_layer/flash.py#FlashUi]]: the CLI answers them from `--yes` (with `push`'s console lines), the app's core asks the user and adds "Unsaved changes" (for the connected pad) and a last "Update firmware" question before the first write to a pad. Every write goes through the port [[src/dpconfig/service_layer/flash.py#CardWriter]]: reboot into USB storage, copy, eject, reboot, wait for the pad and check its new version. The wait ends in one of three results: [[src/dpconfig/service_layer/flash.py#PadBack]], [[src/dpconfig/service_layer/flash.py#PadSilent]], or [[src/dpconfig/service_layer/flash.py#PadStayed]] for a pad that never drops off USB after the restart, which never counts as the pad coming back, so its old firmware cannot pass as installed. An OS or device error during the write ends the flash with exit code 1 and the way back (the leftover `.part` file, the file on the card), not a traceback. `--dry-run` swaps in [[src/dpconfig/service_layer/flash.py#DryRunWriter]], so a dry run follows the same code path and writes nothing. The real port is [[src/dpconfig/entrypoints/common/flash_device.py#PadWriter]]. The module lives in the service layer and its adapters in the common entrypoint code because the CLI and the core process may not import each other. Details in [[docs/firmware-update.md]].

### Logging

The core process, `push` and the MCP server log in one format to stderr and a rotated file each (F16). The Tk app configures no logging and prints what it always printed.

[[src/dpconfig/entrypoints/common/log_setup.py#configure]] sets the root logger's handlers once at start: stderr, and `<app data>/logs/<entry>.log` rotated at 1 MB with three old files. A rollover the OS refuses (Windows, while a second process of the same program has the file open) keeps appending to the file and drops no record ([[src/dpconfig/entrypoints/common/log_setup.py#_SharedRotatingFileHandler]]). `DUCKYPAD_LOG_LEVEL` sets the app loggers' level ([[src/dpconfig/entrypoints/common/log_setup.py#log_level]]); library loggers stay at INFO or above, so the MCP SDK's DEBUG lines with tool arguments never reach a log. [[src/dpconfig/entrypoints/common/log_setup.py#OperationTag]] puts the running operation in each line: the core's `AppState.operation`, `push`'s command name, the MCP server's tool name for a line logged during that tool's call ([[src/dpconfig/entrypoints/mcp_server/mcp_app.py#_TOOL]], set by [[src/dpconfig/entrypoints/mcp_server/mcp_app.py#_run]]), else `-`. In the core and the MCP server the console's lines join the log and never reach stdout, the protocol's stream; `push` keeps them as its own output on stdout.

Save times each step with [[src/dpconfig/service_layer/step_timer.py#timed]] by the clock in [[src/dpconfig/service_layer/ui_ports.py#SaveDeps]], so a slow Save can be split into compile, backup, sync, eject, reboot and the other steps. A line holds names, paths, counts and durations, never script, `STRING` or header text. Details in [[docs/logging.md]].

### MCP server

A stdio MCP server that lets an agent compile duckyScript and read and write profile trees in a local folder. It never reaches a device.

[[src/dpconfig/entrypoints/mcp_server/mcp_app.py#build_server]] registers eight tools. [[src/dpconfig/entrypoints/mcp_server/paths.py#writable]] refuses to write into a folder that looks like a mounted Pro drive or the app-data folder. The layer contract bans every HID, drive and sync module from this package. The server instructions explain that unread configuration lines reported by `read_profile` block edits to that profile. [[src/dpconfig/entrypoints/mcp_server/tree_tools.py#_require_lossless_config]] enforces the refusal. Details in [[docs/mcp-server.md]].

A tool call that changes several files changes all of them or none: [[src/dpconfig/entrypoints/mcp_server/tree_change.py#apply]] checks every path first, renames each flushed temp file onto its target with the old content kept beside it, and takes back the earlier steps when one fails. [[src/dpconfig/entrypoints/mcp_server/tree_change.py#PartialChangeError]] names what each step left when taking back fails too. The order (key files before `config.txt`, `config.txt` before `clear_key`'s files, `profile_info.txt` last) keeps even that tree readable without loss.

A call of a function the tree's user header or the standard library defines, without its `USE_UH` or `USE_STDLIB` line, gets a hint naming that line ([[src/dpconfig/entrypoints/mcp_server/tree_tools.py#_import_hint]]); `list_keywords` lists the standard library's functions from the copy the server compiles with ([[src/dpconfig/entrypoints/mcp_server/keywords.py#defined_functions]]).

The F12 eval harness scores an agent's result tree with [[tools/mcp_evals/scoring.py#score]]: the common checks (load, compile, what Save writes, nothing outside the root) plus the task's own check from [[tools/mcp_evals/eval_tasks.py#TASKS]]. [[tools/mcp_evals/eval_tasks.py#_check_two_profiles]] scores a partial edit by checking the permitted file changes, the complete Home key script and the reported outcome for each profile. [[tools/mcp_evals/script_trace.py#trace_script]] follows a longer script without running it, as the compiler reads it ([[tools/mcp_evals/script_program.py#read_program]]): variables, `IF`, `WHILE` with `LBREAK` and `CONTINUE`, and the script's own functions. It reports what the key types, presses and calls, and names the line it cannot follow instead of guessing. So [[tools/mcp_evals/script_checks.py#check_item_list]] can tell a list of items 1 to 5 from an off-by-one loop in any form, and [[tools/mcp_evals/script_checks.py#check_fizz_break]] a loop left with `LBREAK` from one "left" with the Pause/Break key `BREAK`.

## State

The GUI keeps all mutable state in one object, [[src/dpconfig/service_layer/app_state.py#AppState]], never in module globals.

`AppState` holds the UI fields, the name of the running operation, and one [[src/dpconfig/service_layer/session.py#Session]] with the device, settings, profiles, root path and what the load skipped. Connect and Save take the `Session`; the four UI flows take the whole `AppState`.

## Threads and exclusive operations

Connect, Save, Import and Export run one at a time. A blocking call goes to a single worker so the window keeps drawing.

[[src/dpconfig/service_layer/operation.py#run_exclusive]] sets `AppState.operation` and locks input for the duration. Blocking file, device and sync calls go to [[src/dpconfig/service_layer/worker.py#JobRunner]], one job at a time, so HID calls never overlap. A job touches no widget, dialog, model or setting.

Startup network calls (stdlib fetch, app update check) run on [[src/dpconfig/service_layer/background.py#BackgroundCalls]]. Their results apply on the UI thread while no operation runs. Save and Export wait for a running stdlib fetch before they compile ([[src/dpconfig/service_layer/startup_checks.py#finish_stdlib_fetch]]), so every key compiles against the same stdlib.

## Compiler package

The duckyScript compiler is not in this repo. It is the package `duckstack-compiler` from the fork `msetsma/DuckStack`, pinned to a full commit.

The six `dsvm_*` modules are imported by bare name. See [[compiler]] for how it works and [[decisions#Compiler fork and pin]] for the rules on changing it.
