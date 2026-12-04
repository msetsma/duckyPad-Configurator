# F2 phase 1 spike (throwaway)

Do not merge. This folder proves the F2 shape on Windows ([docs/f2-new-ui/01-spike-windows.md](../docs/f2-new-ui/01-spike-windows.md)). The check sheet and results are in that file.

| Path | What it is |
|---|---|
| `core/spike_core.py` | The Python core as a process: JSON lines on stdin and stdout, one flow thread, questions sent to the page. It runs the real `connect_flow.select_root_folder` and `save_flow.save_click` on a local folder. |
| `core/test_spike_core.py` | Protocol tests over a real subprocess: question order equals the record fake, edits refused during Save, a missing page answers No, end of file during the writes still finishes the Save, stdout stays clean. |
| `app/src-tauri/` | Tauri v2 shell (`src/lib.rs`): starts the core, pipes messages, guards the close, sends `ui_gone` on every page load. |
| `app/src/` | React page. `transport.ts` is the only file that talks to Tauri. |
| `../.github/workflows/spike-windows.yml` | Builds the Windows installer with the frozen core inside (check S1). |

## Run it

Core tests (any OS, repo root): `uv run python -m pytest spike/core -p no:cacheprovider`.

App from source (any OS, needs Node and Rust): `cd spike/app && npm ci && npx tauri dev`. A debug build starts the core from source with `uv run`. A release build starts `core/spike_core.exe` from the app's resources, which only the Windows config (`tauri.windows.conf.json`) bundles.

Windows installer: push to `spike/f2-windows` (or run the workflow from the Actions tab once it is on the default branch) and download the `spike-windows-installer` artifact.

## Where things land on Windows

- Core log: `%LOCALAPPDATA%\io.github.msetsma.duckypad-f2-spike\logs\core.log`
- Backups written by the spike's Save: `%APPDATA%\msetsma\duckypad_f2_spike\profile_backups` (kept apart from the real app's backups)
