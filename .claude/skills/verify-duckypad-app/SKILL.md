---
name: verify-duckypad-app
description: Drive the real duckyPad Configurator desktop app (Tauri shell, React page, Python core) on Windows to prove a feature works the way a user meets it. Launches the debug shell with WebView2 remote debugging, drives the page with Playwright over CDP, and keeps screenshots, ARIA trees, files written and the core protocol log as evidence. Use it to verify a change to app/ or to the core in the real app, not the fake core, and before an owner review of UI work.
---

# Verify the duckyPad Configurator desktop app

The app is three processes: the Tauri shell (`app/src-tauri`, Rust), the page it shows (`app/src`, React, served by Vite in a debug build) and the Python core (`src/duckypad_core.py`), which the shell starts with `uv run`. Everything a user does goes page → shell → core over the protocol in `docs/f2-new-ui/core-protocol.md`. This skill drives the page inside the real shell, so the real core reads and writes real files.

`app/e2e` (Playwright against the fake core, `pnpm e2e`) is a different thing: it never reaches the core. Use this skill when the proof needs the core: files on disk, backups, compile errors, Save and Deploy, a pad.

Windows only. WebView2 is the only Tauri webview with CDP; macOS (WKWebView) and Linux (WebKitGTK) have none. For a Mac check, use the linked Mac through T3 and drive it by hand.

All commands run from the repository root. Run every `dpv.mjs` command with its output redirected to a file, as shown: the shell and Vite it starts inherit the caller's output pipe, so `dpv.mjs launch | tail` or a bare call in a tool that reads the pipe waits until cleanup.

## Setup, once per checkout

```sh
uv sync
(cd app && corepack pnpm install --frozen-lockfile)
```

`launch` runs `cargo build` in `app/src-tauri` itself (about 45 s when warm, minutes when cold).

## Launch

```sh
node .claude/skills/verify-duckypad-app/scripts/dpv.mjs launch > .verify-runs/launch.log 2>&1 < /dev/null; cat .verify-runs/launch.log
```

It refuses to start when a duckyPad shell or core is already running (it may be the owner's), when port 5173 is taken (another checkout's `pnpm dev`; the debug shell's `devUrl` is fixed at 5173), or when the CDP port is taken (default 9517, set `DPV_CDP_PORT`). Then it:

1. Makes the run folder `.verify-runs/<run id>/` (git-ignored) with `evidence/`, `logs/`, `seed/`, `home/` and `webview/`.
2. Copies the seed trees `tests/fixtures/profile/trees/dp20_typical` (profiles Default and Photoshop, keys named K1 to K15) and `pro_typical` (Coding, Gaming, Media, a `user_header.txt`) into `seed/`.
3. Builds the debug shell, starts Vite on 5173 (`logs/vite.log`) and the shell (`logs/app.log`) with `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=--remote-debugging-port=<port>` and `WEBVIEW2_USER_DATA_FOLDER=webview/` (the page's localStorage: theme, zoom, backups to keep, Save preview, library folder start empty).
4. Moves only the core's home to `home/`: `scripts/core_home/sitecustomize.py` (verification scaffolding, on `PYTHONPATH`) sets the core's `USERPROFILE` from `DPV_CORE_HOME`. So the core's app data (`home/AppData/Roaming/dekuNukem/duckypad_config`: backups, snippets, stdlib, logs, `core.lock`) and the pad copy library (`home/.duckypad_config`) are the run's own. Setting `USERPROFILE` for the whole shell instead makes WebView2 ignore the debugging port.
5. Ready means the page shows the core's first state: the status bar (`data-testid="status"`) reads "Not connected". It writes `.verify-runs/current.json` (pids, ports, paths) and prints the seed and evidence paths.

## Doctor

Run first, and again whenever anything looks off:

```sh
node .claude/skills/verify-duckypad-app/scripts/dpv.mjs doctor > .verify-runs/doctor.log 2>&1 < /dev/null; cat .verify-runs/doctor.log
```

Every line must be `ok`: the shell, core and Vite pids are alive; the core's `backups_dir` is under the run's `home/` (isolation works); port 5173 belongs to this run's Vite (not another checkout's page); the CDP page has `__TAURI_INTERNALS__` and no `__fakeCore` (the real shell, not the fake core); `core_status` shows the core not exited; the status bar text. A `FAIL` on any line: run cleanup and launch again; do not drive.

## Drive

A drive is an ES module whose default export gets a context:

```js
// my-drive.mjs
export default async function (ctx) {
  const { page, expect, run, step } = ctx;
  ctx.pick(`${run.seed}/dp20_typical`);            // what the next native picker returns
  await page.getByRole('button', { name: 'Open folder', exact: true }).click();
  // ...
}
```

```sh
node .claude/skills/verify-duckypad-app/scripts/dpv.mjs drive path/to/my-drive.mjs > .verify-runs/drive.log 2>&1 < /dev/null; cat .verify-runs/drive.log
```

The context (`scripts/lib.mjs`):

| Member | What it does |
|---|---|
| `page`, `expect` | The app's Playwright `Page` over CDP, and Playwright's `expect` |
| `run` | `{ dir, evidence, logs, seed, home, appData }` of the current run; `appData` is the core's app-data folder |
| `pick(path)` | Queues what the next native file or folder picker returns (`null` is Cancel). A picker with nothing queued answers Cancel. Only the picker is replaced (it is an OS dialog CDP cannot reach): `lib.mjs` answers the page's `pick_path` IPC request (`http://ipc.localhost/pick_path`); every other call is real |
| `step(text)` | A timestamped line in `evidence/steps.log` and the console |
| `shot(name)` | `evidence/<name>.png` of the window |
| `aria(name, locator?)` | `evidence/<name>.aria.yml`, the ARIA tree of the locator (default the body) |
| `keep(name, path)` | Copies a file or folder into `evidence/<name>`, for side effects that cleanup would delete (the seed trees, the run's app data) |
| `protocol()` | The protocol lines the debug shell echoed to `logs/app.log`: `[core <] {...}` to the core, `[core >] {...}` from it |

A failed drive writes `FAILED: <message>` to `steps.log` and `evidence/failure.png`, and exits 1.

Handles. Use the ones the page and `app/e2e` use; they are the same page:

- Status bar: `getByTestId('status')`. "Not connected", "Local folder (duckyPad 2020)", "duckyPad Pro connected", "Done!", "Save cancelled".
- Questions from the core: `getByRole('alertdialog')`, answered by the button the core names ("Open as 2020", "Use on Pro", "Save", "Deploy", "OK", "Cancel").
- Status bar buttons: `getByRole('button', { name: 'Open folder' | 'Connect' | 'Save' | 'Deploy', exact: true })`.
- Rooms: the rail's buttons `Edit profiles`, `Device` and `Settings` (`getByRole('button', { name })`, `aria-current="page"` on the open one). The Device room holds pad copies, firmware, backups, the library folder, import and export; Settings is the `main` with heading `Settings`.
- Profiles: `getByRole('tab', { name })` in the `tablist` "Profiles" (the marks and counts beside a name are hidden from the name); the heading over the pad is `getByRole('heading', { name, exact: true })` (visually hidden).
- Keys: `getByRole('button', { name: 'Key 1, K1' })` (slot and key name; an empty slot is `Key 3, empty`), selected when `aria-pressed="true"`.
- Editor (F24): picking a key opens it as a tab and focuses its script with the cursor at the end. The editor is `getByRole('region', { name: 'Script' }).getByRole('textbox', { name: 'On Press script' })`; `On Release` is the `Script` tablist's other tab. The check result is `getByRole('region', { name: 'Problems' }).getByRole('status')` ("Valid"). The key strip has `Key name`, `Key name line 2`, `Actions`, the icon buttons `Copy key`, `Paste key`, `Duplicate key` and `Remove key`, and the `Key menu` button (the same plus Undo, Redo and Snippet library...). The problems bar reads "Valid" or "Not valid (line N): message". The user header opens from the button whose name starts `User header`.
- Unsaved mark: `getByText(/^(\d+ )?[Uu]nsaved$/)`.
- Settings: the rail's `Settings` button, or the palette's "Settings". Theme is the `radiogroup` "Theme", light or dark the radiogroup "Light or dark" (themes marked "(dark only)" have no light version).
- Command palette: `ControlOrMeta+k`, `getByRole('dialog', { name: 'Command palette' })`, its `combobox` "Find a command, profile or key".

Wait for the core between actions: until a command's reply comes the page sends nothing, so a key press can be lost. Wait on what the user sees (a heading, `aria-pressed`, `Open folder` enabled again), never on a timer.

## Evidence

Everything lands in `.verify-runs/<run id>/evidence/` and survives cleanup, with `logs/` (`app.log` holds the full protocol and the core's stderr; `core-logs/` is the core's own log folder, copied at cleanup).

The proof standards:

- Drive the user's path: the buttons, keys and questions a user meets. Never send core commands through IPC yourself, and never call `__TAURI_INTERNALS__` from a drive.
- Capture the action and the result: a screenshot or ARIA tree before, after each step that changes something, and at the end.
- Prove side effects off the page: read the files the core wrote (`key*.txt`, `.dsb`, `config.txt`, the backup in `run.appData/profile_backups/`) and `keep` them; quote the protocol lines that carry the command.
- The picker answer is the only stand-in. Everything else is the production path, so a Save that would fail for a user must fail here.
- A device step that cannot run (no pad, the pad needs a key press) is reported as not verified, with the reason; never prove it through the folder path instead.

## Cleanup

```sh
node .claude/skills/verify-duckypad-app/scripts/dpv.mjs cleanup > .verify-runs/cleanup.log 2>&1 < /dev/null; cat .verify-runs/cleanup.log
```

It ends only what this run started: the shell (its pid, without its tree), then waits up to 60 s for the core to see its input end and exit by itself, as the shell's own design does (a Save in progress finishes); then Vite. It copies the core's logs into `logs/core-logs/`, deletes `seed/`, `home/` and `webview/`, keeps `evidence/`, `logs/` and `state.json`, and removes `current.json`. It warns when the owner's real app-data folder gained a backup or a snippet during the run, which means the isolation broke; it never deletes there. Never kill by process name: another checkout or the owner may run the app.

Run cleanup after every run, failed ones included. Delete old run folders under `.verify-runs/` yourself when they are no longer needed.

## What isolation does not cover

- The shell's own files use the real known folders: `%LOCALAPPDATA%\io.github.msetsma.duckypad-configurator\logs\` (`shell.log`, `core.log`) gets this run's lines appended. Cleanup ends the shell by force, so it never writes `window-state.json`.
- A real pad is shared. See [features/connect-deploy.md](features/connect-deploy.md) before you Connect.
- Two runs cannot run side by side: both need port 5173.

## Feature map

[features/README.md](features/README.md) lists the features and their recipes. `scripts/drives/open-edit-save.mjs` is a complete drive (open a folder, change a script, Save, check the disk); copy it to start a new one.
