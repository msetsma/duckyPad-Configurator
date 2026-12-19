# The new UI (F2)

React 19 + TypeScript + Vite in `src/`, the Tauri v2 shell in `src-tauri/`. The protocol between the UI and the Python core is in [core-protocol.md](../docs/f2-new-ui/core-protocol.md).

Needs Node 26, pnpm (the version in `package.json` `packageManager`), Rust (stable) and, for the Tauri dev app, uv with the repo's environment (`uv sync` at the repo root). On Linux, the Tauri system libraries: `libwebkit2gtk-4.1-dev build-essential file libxdo-dev libssl-dev libayatana-appindicator3-dev librsvg2-dev`.

## Run

```sh
cd app
pnpm install
pnpm dev          # the page in a plain browser at http://localhost:5173, against the fake backend
pnpm tauri dev    # the desktop app; it starts the core from source (uv run python duckypad_core.py in src/)
```

In a plain browser the page talks to the fake core (`src/transport/fake.ts`), which is `window.__fakeCore`; see [Test against the fake core](#test-against-the-fake-core).

The dev app echoes every protocol line to the terminal (`[core <]` to the core, `[core >]` from it) and the core's stderr (`[core]`). Every build also appends the core's stderr to `core.log` in the app log folder (macOS `~/Library/Logs/io.github.msetsma.duckypad-configurator/`, Windows `%LOCALAPPDATA%\io.github.msetsma.duckypad-configurator\logs\`, Linux `~/.local/share/io.github.msetsma.duckypad-configurator/logs/`).

## Test

```sh
pnpm typecheck    # tsc
pnpm test         # Vitest component tests (jsdom)
pnpm e2e          # Playwright against the fake backend; first run: pnpm exec playwright install chromium; E2E_PORT (default 4173) for a second checkout
```

Before you push a change under `app/`, run `pnpm typecheck && pnpm depcruise && pnpm test`. `pnpm e2e`, clippy and `cargo test --lib` (in `src-tauri/`) are optional locally.

### Test against the fake core

`FakeCore` (`src/transport/fake.ts`, with one `fake-*.ts` file per flow) stands in for the shell and the Python core. It speaks the core protocol: hello first, versioned states, questions and flush requests that wait for an answer, and the close request. Vitest, Playwright, `pnpm dev` and `pnpm shots` all run the page against it. No test of the page reaches the real core or a duckyPad.

Get one:

- **Vitest:** `const core = new FakeCore();`, then `render(<App transport={core} />)`. Options: `delay` is the time before each core message in ms (default 0: the next macrotask); `protocol` set to another number refuses the hello. `pickerPath` is what a picker returns (default `/example/profiles`, null for Cancel). `otherSession: true` starts behind the `other_session` gate.
- **Playwright, `pnpm dev`, shots:** `pickTransport` (`src/transport/index.ts`) makes `new FakeCore({ delay: 20 })` and puts it on `window.__fakeCore`. Change it with `page.evaluate(() => { window.__fakeCore!.saveSetup = { ... }; })`.

What it loads: Open folder and Connect load the two sample profiles (Shortcuts, Media), or `profileCount` generated ones (`fake-tree.ts`). Some scripts in the generated profiles fail the check on purpose.

Set up what an operation meets **before** the page starts it:

| Field | File | What it sets |
|---|---|---|
| `connectSetup` | `fake-connect.ts` | The pads the scan finds (`devices`; null: found but cannot be opened), the firmware check (`fwUpdate`), a Pro drive that never mounts (`driveTimeout`), an empty 2020 SD dump (`dumpFails`) |
| `saveSetup` | `fake-save.ts` | Paths the load skipped (`skipped`), old key files (`staleKeyFiles`), a sync that fails part way (`failSync`), a Pro eject that ends, times out or is not confirmed (`eject`) |
| `flashSetup` | `fake-flash.ts` | How a firmware update ends (`outcome`: `done`, `dp20`, `stopped`, `refused`), an older file (`older`) |
| `profileCount` | `fake-tree.ts` | How many profiles a load gives |
| `updateError` | `fake.ts` | Why an app update install fails; null succeeds |

Make the core act on its own: `startOperation(name)` and `endOperation()` (`startOperation('other_session')`: another core holds the one-core lock), `publish({...})` (a new state), `ask({...})` (a question; resolves with the answer), `requestFlush()`, `status(text)`, `progress(text)`, `requestClose()` (the window's close button), `error(code, message)`, `garbage(line)` (a line that is not JSON), `exit(code)`.

Read what the page did: `sent` (every client message), `emitted` (every core message), `flushed` (text edits sent with `flushed`), `opened` (links and app folders), `logged`, `exported` (zips), `pickedIn` (the folder each picker started in), `installed` (app updates).

Assert what a user sees, and click the button the page shows. A question with `buttons` shows their labels (Open folder's model questions: `{ name: 'Open as Pro' }`, not Yes). A question without `buttons` shows Yes and No, OK and Cancel, or OK. The fake's Save questions do not yet send the core's buttons (the core's "Delete profiles?" says **Delete 1 profile** / **Cancel save**), so tests still click Yes and No there until a contract scenario covers Save.

```ts
const core = new FakeCore();
core.saveSetup = { ...core.saveSetup, staleKeyFiles: ['profile_Shortcuts/key3.txt'] };
render(<App transport={core} />);
// ... Open folder: answer 'Open as Pro', then 'Use on Pro'; edit; Save ...
expect(core.sent).toContainEqual(expect.objectContaining({ type: 'answer', value: false }));
```

**The fake must say what the core says.** `src/transport/contract.test.ts` replays recordings of the real core (`src/transport/contract/*.json`) on the fake. The recordings hold the questions (kind, title, text, buttons) and the replies with their error codes, in order; status texts and states are not recorded yet. When you add or change a question or a refusal in the fake:

1. Copy its text and buttons from the core (`src/dpconfig/...`); never write them from memory.
2. Add a scenario that reaches it to `SCENARIOS` in `tests/core_process/test_fake_contract.py`, and write the recordings with `DUCKYPAD_REGEN_CONTRACT=1 uv run python -m pytest tests/core_process/test_fake_contract.py` (from the repo root).
3. Run `pnpm test`. When `contract.test.ts` fails, fix the fake, not the recording.

A core change that alters a recorded question fails `test_fake_contract.py` until the recordings are written again. Then it fails `contract.test.ts` until the fake matches. A new user flow gets its row and spec in [e2e/COVERAGE.md](e2e/COVERAGE.md) before the release that ships it ([docs/testing.md](../docs/testing.md)), not with each change.

### Local checks

Run [the pre-push checks](../tests/README.md#local-checks-before-pushing) from the repository root. For an app change they run type checking, import rules and Vitest; for `src-tauri/`, Rust formatting, Clippy and Rust unit tests. `bash tools/pre-push --release` adds Playwright with the fake backend and the light and dark screenshots in `app/shots-out/`; they run before a release ([docs/testing.md](../docs/testing.md)). GitHub Actions is disabled on this fork, including the tag workflow.

## Build

```sh
pnpm tauri build --no-bundle   # release build of the page and the shell, no installer
```

A release build looks for the frozen core in its resources (`core/duckypad_core`, `.exe` on Windows). The Windows test installer includes that directory. Use `pnpm tauri dev` for a source run.

### Try a Windows test build

1. In PowerShell from the repository root run `./app/build-windows-test.ps1`.
2. Run the unsigned setup executable in `app/src-tauri/target/release/bundle/nsis/`.
3. Launch **duckyPad Configurator Test**. Choose **Open folder** and select the folder containing your `profile_…` directories. Choose the model that created the backup and the model you want to view. Select a profile to inspect its keys. A local folder is enough for this test.

### Release packages

While Actions is disabled, tags create no draft. The retained release workflow documents the packaging steps. `.github/workflows/app-package.yml` freezes the core on each OS and runs `pnpm tauri build --config src-tauri/release.conf.json`, which bundles the core under `core/` and signs the macOS app ad hoc. With the signing secrets of an OS set, it signs that OS's packages instead; see [code-signing.md](code-signing.md) for the secrets, the checks and the owner's checklist. It makes a Windows NSIS installer, a macOS `.dmg` (Apple Silicon) and a Linux `.deb` and `.rpm`, and the release workflow attaches them to a draft release that starts with [release-notes.md](release-notes.md). Edit that file to change the install steps on the release page; `@TAG@` becomes the release's tag.

Build and smoke-test each package on its target OS. Unlike the test build, these install as **duckyPad Configurator**, the release app.

### Updater

Installed apps update themselves with the Tauri updater (`tauri-plugin-updater`, F2 6.1):

1. The core's update check names the newest release's tag, pre-releases included (`State.app_update.tag`). GitHub's `releases/latest` never names a pre-release, so the manifest is that release's own asset, `releases/download/<tag>/latest.json`.
2. **More**, **Update available** opens a dialog. **Install and restart** calls the shell's `install_app_update`, which downloads the package and checks its signature against `plugins.updater.pubkey` in `tauri.conf.json` (`requireSignedVersion`: the signature must name the announced version).
3. The shell then closes the app like the close button: a running Save refuses the close and unsaved edits get their question. Only a close the core allows installs the update, after the core has exited. Then the app restarts.

The release signs the installer, the macOS `.app.tar.gz` (`createUpdaterArtifacts` in `release.conf.json`), the `.deb` and the `.rpm` with `tauri signer sign --app-version`, and `tools/release/updater_manifest.py` writes `latest.json`, refusing a signature from any other key. The private key and its password are the repository secrets `TAURI_SIGNING_PRIVATE_KEY` and `TAURI_SIGNING_PRIVATE_KEY_PASSWORD`; the release and the dry run fail without them. A lost key means installed apps can no longer update: keep the key file backed up outside the repository.

## Layout

| Path | What |
|---|---|
| `src/transport/` | The only way to the shell (README rule 5): `types.ts` (the interface), `tauri.ts` (the one module that imports Tauri; `rule5.test.ts` checks that), `fake.ts` (the fake backend), `index.ts` (picks one) |
| `src/core/client.ts` | The client side of the protocol: hello, `get_state` on every page load, versioned states, replies by id, errors |
| `src/generated/core-protocol.ts` | The protocol types, generated from the Python records ([core-protocol.md](../docs/f2-new-ui/core-protocol.md)); never edit it. `pnpm typecheck` checks the app against it |
| `src/editor/` | The script editor (slice 4.6): `CodeEditor.tsx` (CodeMirror 6, plain text), `ScriptEditor.tsx` (path row, key strip, press and release sides), `headerText.ts` (the user header's hint and stdlib text), and `pendingText.ts` and `textSender.ts`, which hold the typed text until it goes to the core (after a pause, before every other command, or in answer to the core's `flush`) |
| `src/history.ts` | Ctrl+Z and Ctrl+Shift+Z for the window and the Undo and Redo labels: the core keeps the history (`State.history`) |
| `src/App.tsx`, `status.ts`, `theme.ts`, `themes/`, `styles/` | The frame: it puts the regions below in place, and holds the busy overlay, the error list, the question dialog and the theme. `themes/` is the theme registry (F24: twelve published themes, Catppuccin in dark the default); `styles/` holds one CSS file per area with `tokens.css` in three tiers (base colours, semantic roles, component roles) |
| `src/shell/` | The F24 screen ([plan](../docs/archive/plan-f24-ux-overhaul.md)): `Rail.tsx` (the Edit, Device and Settings rooms), `HeaderCard.tsx` (the user header's card), `EditorArea.tsx`, `EditorGroup.tsx`, `editorGroups.ts` and `useEditorGroups.ts` (preview tabs of a profile's key in up to three groups; only the focused group's editor is live), `KeyPane.tsx`, `HeaderPane.tsx`, `KeyStrip.tsx` (name, colour, flags, Add action, Key menu), `ProblemsPanel.tsx`, `BuilderDialog.tsx` (the action builder and the snippets), `Splitter.tsx` and `panes.ts` (pane sizes kept in `localStorage`), `DeviceRoom.tsx` and `SettingsRoom.tsx` |
| `src/ProfileList.tsx`, `PadStage.tsx`, `ProfileGrid.tsx`, `EmptyState.tsx`, `StatusBar.tsx`, `PageDialogs.tsx` | The Pad navigator's profile list and pad (Rotate, Pad or Flat, knobs and modules under it), the screen before a load, the status bar (status, firmware, Open folder, Connect, unsaved, Save and Deploy) and the dialogs every room can open (export, shortcuts, pad copies, app update) |
| `src/Button.tsx`, `src/icons.tsx`, `src/tokens.test.ts` | The one button (tiers primary, secondary, quiet, danger; a ui-sdk part renders it through `render`), the icon set, and the check of the tokens in every theme |
| `src/SaveButton.tsx` | Save (slice 4.8): the button, Ctrl+S or Cmd+S, the Unsaved badge; the core asks every Save question |
| `src/closeGuard.ts` | The page's side of the close guard (slice 4.10): the text of a close refused during an operation |
| `src/shortcuts.ts` | Keyboard shortcuts for the main actions (A18): Ctrl+O, Ctrl+Shift+K, Ctrl+1 to 9, Page Up and Down, `[` and `]`; Ctrl+K is kept free for the command palette (F20) |
| `src/zoom.ts`, `backupKeep.ts`, `shell/SettingsRoom.tsx` | The Settings room: theme and light or dark (A3, F24), zoom (A4, Ctrl+=, Ctrl+-, Ctrl+0; `DUCKYPAD_UI_SCALE` is the default), pane sizes, the backups Save keeps (B23) |
| `src/ShortcutSheet.tsx` | The keyboard shortcut sheet, opened from Settings, the command palette or with `?` |
| `src-tauri/src/lib.rs` | Starts the core in its own process group, passes messages, logs stderr; never kills the core (stdin end of file on exit) |
| `src-tauri/src/shell_log.rs`, `src/pageLog.ts` | The shell's log `<app data>/logs/shell.log` (F16): the shell's own lines and the page's errors and warnings (`page_log`), never script or typed text |
| `src-tauri/src/app_update.rs`, `src/AppUpdateDialog.tsx` | The updater (F2 6.1, see Updater above): the manifest URL of a release tag, the download held until the core allows the close; the page's install dialog |
| `src-tauri/src/window_state.rs` | Window size memory (A5): restores the last size, position and maximised state in logical px, clamped to its monitor or centred, and writes `window-state.json` in the app config folder at exit |
| `e2e/` | Playwright tests |

Controls come from [ui-sdk](https://ui-sdk.dev/docs) (D18): import each from its entry (`@ui-sdk/react/alert-dialog`), style it in `styles/` through `data-slot` and state attributes (no `web.css`), and don't hand-write a `role=` that ui-sdk ships. Its docs for the installed version are in `node_modules/@ui-sdk/react/docs/` (start at `llms.txt`). `src/test-setup.ts` holds the jsdom stubs its popups need.

Versions are pinned exactly (`package.json`, `.npmrc` `save-exact`, `pnpm-lock.yaml`; `=` pins in `Cargo.toml`, `Cargo.lock`). The app version lives in `package.json`; `tauri.conf.json` reads it, `Cargo.toml` and `Cargo.lock` repeat it, and the release tag is `v` plus it. `tests/release/test_app_version.py` (run from the repo root with `uv run python -m pytest tests/release`) checks that they agree.
