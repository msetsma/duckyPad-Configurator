# The new UI (F2)

React 19 + TypeScript + Vite in `src/`, the Tauri v2 shell in `src-tauri/`. The plan is in [docs/f2-new-ui/](../docs/f2-new-ui/README.md); the protocol between the UI and the Python core is in [core-protocol.md](../docs/f2-new-ui/core-protocol.md).

Needs Node 26, pnpm (the version in `package.json` `packageManager`), Rust (stable) and, for the Tauri dev app, uv with the repo's environment (`uv sync` at the repo root). On Linux, the Tauri system libraries: `libwebkit2gtk-4.1-dev build-essential file libxdo-dev libssl-dev libayatana-appindicator3-dev librsvg2-dev`.

## Run

```sh
cd app
pnpm install
pnpm dev          # the page in a plain browser at http://localhost:5173, against the fake backend
pnpm tauri dev    # the desktop app; it starts the core from source (uv run python duckypad_core.py in src/)
```

In a plain browser the page talks to `src/transport/fake.ts`. Its test controls are on `window.__fakeCore`, for example `__fakeCore.startOperation('save')`, `__fakeCore.endOperation()`, `__fakeCore.error('internal', 'boom')`, `__fakeCore.exit(1)`.

The dev app echoes every protocol line to the terminal (`[core <]` to the core, `[core >]` from it) and the core's stderr (`[core]`). Every build also appends the core's stderr to `core.log` in the app log folder (macOS `~/Library/Logs/io.github.msetsma.duckypad-configurator/`, Windows `%LOCALAPPDATA%\io.github.msetsma.duckypad-configurator\logs\`, Linux `~/.local/share/io.github.msetsma.duckypad-configurator/logs/`).

## Test

```sh
pnpm typecheck    # tsc
pnpm test         # Vitest component tests (jsdom)
pnpm e2e          # Playwright against the fake backend; first run: pnpm exec playwright install chromium
```

`.github/workflows/app.yml` runs the type check, Vitest, `cargo fmt --check` and the build check on Windows, macOS and Linux, and Playwright on Linux.

## Build

```sh
pnpm tauri build --no-bundle   # release build of the page and the shell, no installer
```

A release build looks for the frozen core in its resources (`core/duckypad_core`, `.exe` on Windows). Nothing bundles it yet, so a release build starts and shows "The core could not start". The frozen core and the installers come with phase 6.

## Layout

| Path | What |
|---|---|
| `src/transport/` | The only way to the shell (README rule 5): `types.ts` (the interface), `tauri.ts` (the one module that imports Tauri; `rule5.test.ts` checks that), `fake.ts` (the fake backend), `index.ts` (picks one) |
| `src/core/client.ts` | The client side of the protocol: hello, `get_state` on every page load, versioned states, replies by id, errors |
| `src/generated/core-protocol.ts` | The protocol types, generated from the Python records ([core-protocol.md](../docs/f2-new-ui/core-protocol.md)); never edit it. `pnpm typecheck` checks the app against it |
| `src/App.tsx`, `status.ts`, `theme.ts`, `styles.css` | The frame in layout B: top bar, canvas, bottom bar with the status line, busy overlay, error list, question dialog, theme (system, light, dark) |
| `src-tauri/src/lib.rs` | Starts the core in its own process group, passes messages, logs stderr; never kills the core (stdin end of file on exit) |
| `e2e/` | Playwright tests |

Controls come from [ui-sdk](https://ui-sdk.dev/docs) (D18): import each from its entry (`@ui-sdk/react/alert-dialog`), style it in `styles.css` through `data-slot` and state attributes (no `web.css`), and don't hand-write a `role=` that ui-sdk ships. Its docs for the installed version are in `node_modules/@ui-sdk/react/docs/` (start at `llms.txt`). `src/test-setup.ts` holds the jsdom stubs its popups need.

Versions are pinned exactly (`package.json`, `.npmrc` `save-exact`, `pnpm-lock.yaml`; `=` pins in `Cargo.toml`, `Cargo.lock`). The app version lives in `package.json`; `tauri.conf.json` reads it, and `Cargo.toml` repeats it.
