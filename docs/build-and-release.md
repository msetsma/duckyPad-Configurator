# Build, run and release

Paths are relative to the repo root. Current-code references name the module and symbol (for example `ds_stdlib.fetch_update`) or a file.

## 1. Repo layout (tooling view)

| Path | Purpose |
|---|---|
| `README.md` | The fork's README (about 120 lines): what the app does, screenshots, the refactor's goals and roadmap, run from source, tests, a docs index, upstream links and the licence. |
| `LICENSE` | Licence file. |
| `.gitignore` | `src/sample_*`, `src/test.txt`, `src/out.dsb`, `.venv/`, `__pycache__/`, `.pytest_cache/`, `src/pgmlst*`, `build/`, `dist/`, `tests/ui/_actual/`, and the build scripts' outputs `src/*.zip`, `src/*.spec` and `src/duckypad_config_*/` (the macOS build leaves its folder there). Does **not** ignore zips outside `src/`, or `pgmlst*` files outside `src/`. |
| `push.sh` | Deletes generated files (`*.dsb`, `*.b#*`, `*.s#*`, `*.l#*`, `*.csv#*`, `.DS_Store`, `*.eggs*`, `__pycache__`, ESP-IDF `.component_hash`), then `git add --all`, commits with the given message, pushes the current branch to `origin`, and stops there. It does not run `git reset --hard HEAD; git clean -f -d`; that is `reset.sh`. |
| `reset.sh` | `git reset --hard HEAD; git clean -f -d`. **Destroys uncommitted work and untracked files.** |
| `src/` | All app code; also the working directory for every script. Untracked debug outputs `src/pgmlst0_preprocessed.txt`, `src/pgmlst1_unoptimized.py`, `src/pgmlst2_optimized.py` (from the compiler CLI) are gitignored (`src/pgmlst*`). |
| `pyproject.toml`, `uv.lock`, `.python-version` | uv project (not a package, `tool.uv.package = false`): `[project].dependencies` (10 packages, unpinned except `duckstack-compiler`, which names a commit; `pywin32` with a `sys_platform == 'win32'` marker), dev group `pytest`, `pytest-xdist` and `packaging`, `requires-python = ">=3.13"`, pytest config. `uv.lock` pins the resolved versions; `.python-version` is `3.13`. |
| `src/requirements.txt` | The same 10 packages for pip users of the source zip (the zip holds `src/` only), ends with a newline. `tests/test_requirements.py` keeps it equal to `pyproject.toml`. |
| `src/_build_windows.py`, `src/_build_mac_pyinstaller.py`, `src/_zip_source.py` | Packaging. |
| `src/_icon.ico`, `src/_icon.icns` | Icons. |
| `resources/dumpsd_standalone.py` | Old standalone 2020 SD dumper. |
| `tools/release/` | Release tooling run by the workflows (§8), outside the app: `release_tag.py` (which app a tag builds), `core_hello.py` (the hello check of a built core) and `app_smoke.py` (the smoke test of a packaged app, with its screenshot check `main_screen.py` and PNG reader `screen_png.py`). Tests in `tests/release/`. |
| `resources/notes.md` | Release notes, todo, migration notes. |
| `app/` | The new UI (F2): React + TypeScript + Vite page, Tauri v2 shell in `app/src-tauri/`, own `package.json` and `pnpm-lock.yaml`. See §11 and `app/README.md`. |
| `resources/dpp convert.odt` | LibreOffice doc, probably about profile conversion (UNCERTAIN, not opened). |

CI: `.github/workflows/tests.yml` sets up uv (`astral-sh/setup-uv`, which installs the Python of `.python-version`), runs `uv sync --locked` and `uv run --locked python -m pytest` on Windows, macOS and Linux with Python 3.13 only. It skips pushes and pull requests that change only Markdown files or `docs/` (Markdown under `tests/fixtures/` is test data and still triggers it). It runs no `gui` tests (owner decision D14: `addopts` in `pyproject.toml` leaves them out). On Linux it installs the hidapi system libraries. `.github/workflows/frozen-build.yml` runs by hand (`workflow_dispatch`) and from `release.yml`: on `macos-latest` and `windows-latest` (and Linux, §4) it runs `uv sync --locked --no-dev` (the runtime deps, PyInstaller included), runs the repo's own build script through `uv run` (`_build_mac_pyinstaller.py` / `_build_windows.py`), launches the result for 15 s (macOS through the generated `run.sh`, in the background; Windows from the unzipped build), fails if the app exited or printed a `Traceback`, then kills it and uploads the launch logs (artifact `frozen-launch-*`). Only stderr reaches those logs: the frozen app's stdout, redirected to a file, is block-buffered (the PyInstaller bootloader ignores `PYTHONUNBUFFERED`) and the forced kill drops the buffer, so the welcome lines and the stdlib fetch never show. Tracebacks go to stderr, which Python line-buffers, so the `Traceback` check still sees a startup or Tk-callback crash. The tests are in `tests/` (see `tests/README.md`). `pyproject.toml` holds the dependencies and the pytest config. There is still no `setup.py` and no lint config. Releases of both apps come from `release.yml` (§8).

## 2. Run from source on Windows

All scripts use paths relative to the current directory, so run from `src/`.

```powershell
# from the repo root: uv makes .venv there (not in src/, which _zip_source.py
# zips whole); .gitignore ignores .venv/, so reset.sh's `git clean -f -d` keeps it,
# and push.sh runs no git clean
uv sync                            # Python 3.13 and the locked deps; pywin32 on Windows only
cd src
uv run python duckypad_config.py
```

- Tkinter ships with the python.org Windows installer.
- Python version: `requires-python = ">=3.13"` in `pyproject.toml`; `.python-version` pins `3.13`, the one version CI tests. The code itself needs at least 3.11 (`hashlib.file_digest` in `scan_md5.get_md5_str`; `str | None` in `dsvm_make_bytecode.classify_name` needs 3.10). `sync_exec.delete_tree` walks the folder itself instead of using `shutil.rmtree(onexc=...)`, because `rmtree` drops `FileNotFoundError` before it calls `onexc` (B92). `_build_mac_pyinstaller.py` nests double quotes inside an f-string (the `chmod` line), which needs 3.12+ (PEP 701).
- No admin rights needed on Windows. Linux needs root (or udev rules) for HID; the Tk app tells the user to "run me in sudo". The new app's `.deb` and `.rpm` install the udev rule (§8.2), and its Connect names the rule instead. macOS builds run via `sudo ./app`.
- **Linux fonts with uv:** the Linux Python that uv downloads (measured with 3.13.18) bundles Tk 9.0.4 built without Xft, so the app shows coarse X11 bitmap fonts and narrower tab stops. For normal fonts, install a system Python 3.13 with Tk 8.6 and set `UV_PYTHON_PREFERENCE=only-system` for `uv sync` and `uv run`; delete a `.venv` made with the uv Python first. This is for running the app: the Linux UI goldens match the uv Python, so the snapshot tests fail on Tk 8.6.
- Environment variables: `DUCKYPAD_UI_SCALE`, `DUCKYPAD_MS_MOUNTPOINT`, `DUCKYPAD_MS_TIMEOUT`, `DUCKYPAD_BACKUP_KEEP` (see [architecture.md §5](architecture.md)).
- User data: `%APPDATA%\dekuNukem\duckypad_config\` (`user_data_dir(appname, appauthor, roaming=True)`, `shared.app_save_path`), with subfolders `profile_backups`, `hid_dump`, `temp_dir`, `dpds_libs`.
- Entry point: `python duckypad_config.py` and both PyInstaller builds run the file as `__main__`, whose last statement is `if __name__ == '__main__': main()`. Importing the module builds nothing; `main()` calls `tk_gui.main(THIS_VERSION_NUMBER)`, which calls `start_gui(version)` (dark-mode check, app-data folders and welcome lines, load of the cached stdlib, `ui_app.build_app`), arms the 500 ms timer and runs `mainloop`. `app_bootstrap.configure_process()` sets `SSL_CERT_FILE` at import of `tk_gui`, right after its import block, so it is in place before the first fetch.
- Startup makes two network calls, each on a daemon thread (B20), so the window opens without waiting, offline too: the stdlib fetch (`startup_checks.load_stdlib`; 5 s timeout; skipped if a downloaded copy younger than 12 h exists) and the app update check (`tk_gui.show_app_update`, called while `ui_app.build_app` builds the footer; 2 s timeout). Save and Export wait for a running fetch. The firmware check on connect (`tk_gui.dpp_is_fw_compatible`, through `fw_gate.print_fw_update_label`) uses a 2 s timeout for both models and runs on the worker.
- To compile a script without the GUI: `uv run python -m dsvm_make_bytecode myscript.txt out.dsb` (writes `pgmlst*.txt/.py` debug files into the cwd).

## 3. Dependencies (`pyproject.toml`, unpinned there except `duckstack-compiler`, versions locked in `uv.lock`; `src/requirements.txt` mirrors them for pip; the dev group adds `pytest`, `pytest-xdist` and `packaging`)

| Package | Used for | Where |
|---|---|---|
| `platformdirs` | App-data path | `shared` (`user_data_dir` for `shared.app_save_path`) |
| `hidapi` | `hid` module, USB HID | `hid_common`, `hid_find`, `hid_open`, `hid_op`, `sync_exec`, `dp20_dumpsd` |
| `psutil` | List partitions to find the Pro's drive | `hid_op.get_duckypad_drive_windows` and `hid_op.get_duckypad_drive_mac` (`psutil.disk_partitions`) |
| `pyinstaller` | Builds only | `_build_*.py` |
| `requests` | stdlib download | `http_fetch.requests_get` (the default fetch of `ds_stdlib.fetch_update`), `ds_stdlib` (only to catch `RequestException`) |
| `darkdetect` | macOS dark mode at startup | `tk_gui.is_window_dark` (one `darkdetect.isDark()` call, on macOS only) |
| `certifi` | CA bundle; `SSL_CERT_FILE` set at import so `urllib` works in the frozen app | `app_bootstrap.configure_process` |
| `duckstack-compiler` (a commit of `msetsma/DuckStack`) | The duckyScript compiler, the `dsvm_*` modules (§7) | `compile_service`, `syntax_check`, `header_check`, `ui_header_editor` |
| `mcp` (`>=2.3,<3`, the official MCP Python SDK; it brings `pydantic`, `anyio`, `starlette` and others) | The MCP server (F4, [mcp-server.md](mcp-server.md)); runs from source only | `dpconfig.entrypoints.mcp_server.mcp_app` |
| `pydantic` (`>=2.12,<3`; also a dependency of `mcp`) | The core process's message records (F2 phase 3, [f2-new-ui/core-protocol.md](f2-new-ui/core-protocol.md)) | `dpconfig.entrypoints.core_process.protocol`, `core` |
| `pywin32` (`; sys_platform == "win32"`, Windows only) | `win32api.GetVolumeInformation` for the drive label; `win32file` for the eject (B76) | `hid_op` (imported only on `win32`, used by `get_duckypad_drive_windows`), `volume_label` (same condition, for the MCP server) and `win_volume` (`win32file`, same condition) |

Two HTTP stacks are used, both wrapped by `http_fetch`: `urllib_get` (`urllib.request`, default for `check_update`) and `requests_get` (`requests`, default for `ds_stdlib.fetch_update`). Each caller takes a `fetch` parameter. `ds_stdlib` still imports `requests` itself, only to catch `RequestException` from an injected fetch.

## 4. Builds

```mermaid
flowchart TD
    V["duckypad_config.py<br/>THIS_VERSION_NUMBER = '4.1.0-alpha.1'"] -->|"text scan, split on single quote"| W & M & Z
    W["_build_windows.py (win32 only)"] --> W1["clean: __pycache__, build, dist, *.spec, duckypad*.zip"]
    W1 --> W2["PyInstaller duckypad_config.py --icon=_icon.ico --collect-all=certifi<br/>one-folder, console kept"]
    W2 --> W3["rename dist/duckypad_config -> dist/duckypad_config_4.1.0-alpha.1_win10_x64"]
    W3 --> W4["zip -> src/duckypad_config_4.1.0-alpha.1_win10_x64.zip"]
    W4 --> W5["clean again (removes dist)"]
    M["_build_mac_pyinstaller.py (darwin only)"] --> M1["PyInstaller --onefile --icon=_icon.icns<br/>name duckypad_config_4_1_0-alpha_1_macOS_ARM"]
    M1 --> M2["rename dist/ to folder duckypad_config_4_1_0-alpha_1_macOS_ARM<br/>add run.sh (sudo ./exe) + README.txt"]
    M2 --> M3["zip duckypad_config_4_1_0-alpha_1_macOS_ARM.zip<br/>then clean (folder is left in src)"]
    Z["_zip_source.py"] --> Z1["delete every *.zip in src/ (Path.glob, unlink)<br/>(also deletes the Windows/mac build zips)"]
    Z1 --> Z2["Windows: 7z.exe a duckypad_config_4.1.0-alpha.1_source.zip ./<br/>-x!name for each EXCLUDED_TOP_LEVEL entry, -xr!__pycache__<br/>macOS/Linux: zip -r ... ./ -x name for each entry, -x *__pycache__*"]
    W4 & M3 -.release.yml (tag v*).-> R["draft GitHub Release on msetsma/duckyPad-Configurator"]
```

Notes:

- **Version** is scraped from the main file by one helper, `_zip_source.main_version` (the `THIS_VERSION_NUMBER =` line split on `'`, in `read_version`); `_build_windows.py` and `_build_mac_pyinstaller.py` import it. It requires single quotes around the value. Without a version line every build script prints `could not find version number!` and exits with status 1, before it deletes anything. `tests/test_build_scripts.py` runs both PyInstaller scripts with a fake PyInstaller and pins their arguments and archive names.
- **Windows** (`src/_build_windows.py`): exits unless `win32`; passes no `--noconsole`, so the console with debug prints stays; `clean()` uses a bare `except`. The script passes no `--paths`; PyInstaller finds the package `src/dpconfig/` and all its subpackages because the entry script's folder is on its search path.
- **macOS** (`src/_build_mac_pyinstaller.py`): no `--collect-all=certifi` (whether the mac build hits the SSL error is UNCERTAIN).
- **Source zip** (`src/_zip_source.py`): needs `7z.exe` on PATH on Windows and `zip` on macOS/Linux, run without a shell (`subprocess.run(..., check=True)`, so a failed archiver stops the script). It leaves out the named top-level build files in `EXCLUDED_TOP_LEVEL` (the three `_*.py` scripts, both `_icon.*` files and a nonexistent `setup.py`) and every `__pycache__` folder at any depth; package folders and their `__init__.py` files are kept. `tests/test_zip_source.py` pins both argvs and fails when a new top-level `_*` file is not in the list. It first deletes every `*.zip` in the working directory, which removes any build zip already in `src/`, so run it before the platform builds or after uploading their zips. A missing version line or an unsupported OS exits with status 1. Anything else in `src/` (e.g. `pgmlst*` debug files, a `.venv`) is zipped too.
- Both PyInstaller scripts start with `clean(additional='duckypad*.zip')`, so they also delete earlier zips in `src/`; the final `clean()` keeps the new zip.
- **MCP server not frozen**: the builds bundle only what `duckypad_config.py` imports, and nothing it imports reaches `dpconfig.entrypoints.mcp_server` or `mcp`, so the frozen apps hold neither ([mcp-server.md](mcp-server.md)). `uv sync --locked --no-dev` still installs `mcp` in the build environment.
- **`push` command not frozen**: `dpconfig.entrypoints.cli` (F13, [hid-dev-loop.md](hid-dev-loop.md) §3.2) runs from source only. Nothing `duckypad_config.py` or `duckypad_core.py` imports reaches it.
- **Core process**: `src/duckypad_core.py` is the entry file of the core's frozen build, which only the new app's builds make and bundle (§11). Nothing `duckypad_config.py` imports reaches it, so the Tk builds do not hold it.
- **Entry point**: both scripts give PyInstaller `duckypad_config.py`, which the frozen app runs as `__main__`, so `if __name__ == '__main__': main()` starts it.
- **Linux**: no build script. CI builds a PyInstaller one-folder app inline in `.github/workflows/frozen-build.yml` (`duckypad_config_<version>_linux_x64.tar.gz`, `--collect-all=certifi`); it needs the system `libhidapi` and root like the source run.
- No code signing, no Windows version resource.

## 5. Versioning

- App version: single constant `duckypad_config.THIS_VERSION_NUMBER = '4.1.0-alpha.1'`. Numbering on the fork (owner, 2026-12-04): the Tk app with the fork's fixes is `4.1.x` (`4.1.0-alpha.N`, then `4.1.0-beta.N`, then `4.1.0`). `5.0.0` is kept for the new app (F2): its first build is `5.0.0-alpha.1`, then beta once others try it, then `5.0.0`. Tk gets no release after the first new-app release (F2 decision D12). `version_key` sorts a pre-release below its release. The UI snapshot runner passes a fixed `SNAPSHOT_VERSION` (`tests/ui/snapshot_runner.py`), so a version bump does not change the UI goldens. The changelog is the bare string after the import in `duckypad_config.py`, running 0.13.5 to 4.1.0-alpha.1. `tests/test_release_version.py` checks that the constant equals the last changelog entry (a pre-release suffix such as `-alpha.1` is part of the entry), that it sorts above 4.0.3, that the file has no conflict markers, and that the build scripts' scrape rule returns the constant (B25).
- New app version (F2): one source, `version` in `app/package.json` (`5.0.0-alpha.0` until the first new-app release). `tauri.conf.json` reads it, `app/src-tauri/Cargo.toml` and `Cargo.lock` repeat it, the shell passes it to the core as `--app-version`, and the release tag is `v` plus it. `tests/release/test_app_version.py` checks every copy and that it sorts above the Tk version. `5.0.0-alpha.0` is a placeholder that is never released (`release_tag.UNRELEASED_APP_VERSION`).
- Milestones from the changelog: 1.0.0 (2023-02-06, duckyScript 3 public beta), 2.0.0 (2024-11-21, duckyPad Pro), 3.0.0 (undated, unified configurator public beta), 4.0.0 (2025-12-25, DSVM v2), 4.0.1 (2026-01-17, "New HID command format"; the matching commit `083d386` is "new HID RTC set format"), 4.0.2 (2026-01-28, `SSL_CERT_FILE` fix), 4.0.3 (2026-01-30, dark mode).
- Firmware window: `3.0.0`-`3.10.0` for both models (`fw_window.FW_WINDOWS`).
- Bytecode: `dsvm_make_bytecode.DS_VM_VERSION = 2`, unused duplicate `dsvm_common.DSVM_VERSION = 2`.

## 6. Update checks (`src/dpconfig/adapters/check_update.py`)

| Function | Endpoint | Parse | Timeout |
|---|---|---|---|
| `get_pc_app_update_status(v)` | `pc_app_release_url` = `api.github.com/repos/msetsma/duckyPad-Configurator/releases` (the fork's newest 30 releases, pre-releases included, B176) | highest `version_key(tag_name)` in the list (a pre-release tag sorts below its release, B44); an empty list is unknown | 2 s |
| `get_firmware_update_status_dpp` | `firmware_url_dpp` = `api.github.com/repos/dekuNukem/duckyPad-Pro/contents/firmware?ref=master` | files `DPP_FW_<ver>[_...].bin`, highest version by `version_key` (B44) | 2 s |
| `get_firmware_update_status_dp20` | `firmware_url_dp20` = `api.github.com/repos/dekuNukem/duckyPad/contents/firmware?ref=master` | files `duckypad_v<ver>.dfu`, highest version by `version_key` (B44) | 2 s |
| `get_firmware_update_status(info)` | dispatch on `dp_model` | | |

Each check returns `UpdateStatus` (an `IntEnum`): 0 = up to date, 1 = update available, 2 = unknown/error. Unknown/error covers the named errors in `_CHECK_ERRORS`: `NetworkError`, `ValueError`, `LookupError`, `TypeError` and `AttributeError`. These are logged with `logger.warning`, not printed; any other exception propagates. Each check takes an optional `fetch` (`http_fetch.HttpGet`, default `urllib_get`) and calls it with `UPDATE_CHECK_TIMEOUT_S` = 2 s. Versions compare with `version_order.version_key`, so a pre-release tag such as `4.1.0-beta` sorts below its release (B44). `version_key` builds on `version_order.versiontuple`. Unauthenticated GitHub API: 60 requests/hour per IP.

Other fetch: DPDS stdlib from `raw.githubusercontent.com/duckyPad/DPDS-Standard-Library/refs/heads/master/releases/duckypad_stdlib_latest.txt` (`ds_stdlib.stdlib_url`), at most every 12 h, stored as `dpds_stdlib_<unixtime>.txt`; the old copies are deleted after the new one is written. The built-in copy is `dpds_stdlib_0.txt` and does not count for the 12 h, so a first install downloads (B111). Timeouts (B20): the automatic startup fetch uses `ds_stdlib.STARTUP_FETCH_TIMEOUT_S` = 5 s; the "Fetch Latest" button (`force_fetch=True`) keeps `STDLIB_FETCH_TIMEOUT_S` = 30 s.

## 7. Updating the compiler

The compiler is the package `duckstack-compiler`, built from the root `pyproject.toml` of our fork `msetsma/DuckStack`. `pyproject.toml` and `src/requirements.txt` name a full commit (`https://github.com/msetsma/DuckStack/archive/<commit>.zip`), so pip users need no git. `uv.lock` also records the archive's hash. `tests/test_requirements.py` rejects a branch or tag URL.

> **Note.** The pinned commit is on fork branch `release/2.0` (tag `compiler-v2.0.6`): fork `master` with every compiler fix, minus upstream `e3054d2` (the `_DT_*` reserved variables). Those names are new reserved memory-map slots, so move to a commit that has them only as a deliberate change with a firmware-compat check and the compiler goldens. It also has the unused upstream helpers `compile_duckyscript*`.

To change the compiler:

1. Make the fix in the fork, never here. A fix goes to `master`; cherry-pick it to `release/2.0` while the Configurator stays on that branch. To take upstream changes, merge `upstream/master` into the fork. A new `ds_compiler` module must be added to `py-modules` in the fork's `pyproject.toml`.
2. Bump `version` in the fork's `pyproject.toml` and tag the commit `compiler-v<version>`. The tag keeps the pinned commit reachable; never move or delete it.
3. Put the new commit in `pyproject.toml` and `src/requirements.txt`, then run `uv lock` and `uv sync`.
4. Run the suite. Moving the pin is a behaviour change: review every changed compiler golden and ABI table, and check firmware compatibility.

To try a local checkout of the fork: `uv pip install -e <path to DuckStack>`, then run the tests with `uv run --no-sync`. `uv sync` restores the pin.

If GitHub ever repacks the archive, `uv sync --locked` fails on the hash. Check that the commit's content is unchanged, then lock again with `uv lock --upgrade-package duckstack-compiler --refresh-package duckstack-compiler`.

## 8. Release process

Releases go to GitHub Releases on the fork `msetsma/duckyPad-Configurator` (the app's update check reads them, §6). `.github/workflows/release.yml` does the work for both apps. They share one tag scheme, `v<version>`, and the version tells them apart (F2 decision D11): `tools/release/release_tag.py` builds the Tk app for `v<THIS_VERSION_NUMBER>` (`4.1.x`), the new app for `v<version in app/package.json>` (`5.0.0-alpha.N` and later), and refuses every other tag. Every new-app tag sorts above every Tk tag, so the update check of either app sees the new app as newer.

The first new-app release ends Tk builds (D12): once `app/package.json` holds anything but `5.0.0-alpha.0`, `release_tag.py` refuses Tk tags. The Tk path below stays in the workflow until Tk is removed (F2 phase 6.3).

### 8.1 Tk app

1. Bump `THIS_VERSION_NUMBER` and add a changelog entry in the docstring (§5). Merge to `master`.
2. Optionally move the compiler pin, but only as a deliberate change with a firmware-compat check (§7).
3. Tag the merge commit `v<THIS_VERSION_NUMBER>` (for example `git tag v4.1.0-alpha.1 && git push origin v4.1.0-alpha.1`).
4. The workflow checks the tag, runs `tests.yml` on all three OSes, then `frozen-build.yml` (build and a 15 s launch check on Windows, macOS and Linux). It attaches the Windows zip, the macOS zip, the Linux `.tar.gz` and `SHA256SUMS.txt` to a **draft** release with generated notes. A tag with a `-` (alpha, beta, rc) makes a pre-release.
5. Review the draft on GitHub and publish it. Only a published release reaches the update check.

### 8.2 New app (F2)

1. Set the version in `app/package.json` and `app/src-tauri/Cargo.toml`, then refresh `Cargo.lock` (`cargo update --workspace --offline` in `app/src-tauri` changes only the app's own entry). `uv run python -m pytest tests/release` checks that the copies agree. Merge to `master`.
2. Tag the merge commit `v<version>` (for example `git tag v5.0.0-alpha.1 && git push origin v5.0.0-alpha.1`).
3. The workflow checks the tag, runs `tests.yml`, then `app-package.yml` on Windows, macOS and Linux (the Linux packages on the `ubuntu-22.04` runner, so they start on glibc 2.35 and later; the `.deb` is repacked with `~` in its version, `5.0.0~alpha.1`, so the final release sorts above its pre-releases; Tauri writes the same `~` into the `.rpm` version, and the workflow checks that it sorts below the release): the core frozen with PyInstaller one-folder from `uv sync --locked --no-dev` and checked with `tools/release/core_hello.py`, `pnpm install --frozen-lockfile`, the type check and Vitest, then `pnpm tauri build` with `app/src-tauri/release.conf.json` (the core under `core/`, ad-hoc signing on macOS) and `cargo --locked`. The packages are `duckypad-configurator_<version>_windows_x64-setup.exe` (NSIS, per-user), `_macos_arm64.dmg` (ad-hoc signed, Apple Silicon only), `_linux_amd64.deb` and `_linux_x86_64.rpm` (no AppImage, F2 Q4). The `.deb` and `.rpm` install `tools/hw/41-duckypad.rules` as `/usr/lib/udev/rules.d/41-duckypad.rules` and run `app/src-tauri/linux/udev-reload.sh` after install and removal, which reloads udev and never fails the package operation (`bundle.linux` in `release.conf.json`; [f2-new-ui/05-non-root-and-platforms.md](f2-new-ui/05-non-root-and-platforms.md) §5.4). Each package's core gets the hello check again: on Windows after a silent install, on macOS inside the mounted `.dmg` after `codesign --verify` and a check that the signature is ad hoc, on Linux unpacked from both packages, where the workflow also checks the rule (byte for byte, mode `0644`) and the hook as `postinst`/`postrm` and `%post`/`%postun`. Then `tools/release/app_smoke.py` launches the app itself (smoke test, below): the installed Windows app (the runner's screen set to 1920 x 1080 first), the app copied from the `.dmg` to `/Applications` (run in place from a mount under `/var`, the shell finds no core: Tauri refuses an exe path with a symlink in it on macOS), and the `.deb` installed with apt and run under Xvfb at 1920 x 1080.
4. It attaches the packages and `SHA256SUMS.txt` to a **draft** release. The text starts with `app/release-notes.md` (the unsigned-app steps per OS, the macOS Input Monitoring grant, "Linux (untested)" with the udev rule the packages install, linked at the tag), then GitHub's generated notes.
5. Review the draft on GitHub and publish it.

**Dry run:** a manual run of `.github/workflows/app.yml` (Actions, app, Run workflow, pick the branch) also calls `app-package.yml`. The packages land in the run's artifacts (`app-windows-latest`, `app-macos-latest`, `app-ubuntu-latest`), the smoke test's screenshots in `app-smoke-<os>` (also when it fails); nothing is released. The packages carry the branch's version, so a dry run of `5.0.0-alpha.0` is fine.

**Smoke test:** `tools/release/app_smoke.py` starts the app, takes a screenshot of the whole screen every 3 s (PowerShell's System.Drawing on Windows, `screencapture` on macOS, ImageMagick's `import` on Linux) and checks each with `main_screen.check`: layout B in the light or dark theme colours of `app/src/styles.css` (the stage, the top and bottom bars), the centred "No duckyPad loaded" card, no `--err` or `--err-bg` pixel (the red dot of a stopped or refused core, an error card), and only Save disabled in the bottom bar (Open folder and Connect turn on once the core has answered `hello`). Two passing screenshots in a row pass it; the app exiting, a screenshot that cannot be taken, or 180 s without a pass fail it, and the step fails the job. `tests/release/test_main_screen.py` pins the theme colours to `styles.css`, so a token change there fails the Python suite before it can break a release. A change to the main screen (another button in the bottom bar, a different start screen) needs `main_screen.py` updated with it. The screenshots, the check of each (`verdicts.txt`) and the app's output (`app.log`) are uploaded as `app-smoke-<os>`.

**Running the smoke test on a Mac by hand:** build the `.dmg` as the workflow does, copy the app to `/Applications` with `ditto`, then run `uv run --locked --no-dev python tools/release/app_smoke.py --shots <dir> "/Applications/duckyPad Configurator.app/Contents/MacOS/duckypad-configurator"`. Do not run the app from the mounted `.dmg` or from any path with a symlink in it (such as `/var`, `/tmp`): the app then cannot find its bundled core ("unknown path") and the check fails on the error dot. Keep the screen unlocked and the Mac awake (`caffeinate -d`): a locked screen makes the `.dmg` step's Finder AppleScript time out and `screencapture` sees only the lock screen. The app that runs the commands (the terminal, or the agent's host) needs Automation permission for Finder, for the `.dmg` step, and Screen Recording permission. Turn off a tiling window manager such as AeroSpace for the run: it can make the window narrower than its 900 pt minimum width, which pushes Connect and Save off the screen and fails the check. `screencapture` captures only the main display, so the window must open there.

### 8.3 Not built by the workflow

The source zip (`_zip_source.py`) is not built by the workflow; run it by hand if a release needs it (it deletes every `*.zip` in `src/` first). Do not commit build zips. Git history still holds old release zips (the 3.0.0, 3.1.0 and 4.0.2 Windows builds, about 13 MB each), the profile autoswitcher zip (27.5 MB) and a whole PyInstaller output folder (`50d1969`); removing them needs a history rewrite, which was decided against on 2026-12-03 because it changes every commit hash.

## 9. Git history

History moved to [archive](archive/build-and-release-history.md#9-git-history).

## 10. External URLs

| URL | Where |
|---|---|
| `github.com/duckyPad/duckyPad-Configurator/releases/latest` | `README.md`, `web_links.app_update_click` |
| `dekunukem.github.io/duckyPad-Pro/doc/getting_started.html`, `duckyscript_info.html`, `linux_macos_notes.html`, `troubleshooting.html`, `store_links.html`, `README.html` | the `web_links` link wrappers |
| `dekunukem.github.io/duckyPad-Pro/doc/fw_update.html`, `dekunukem.github.io/duckyPad/firmware_updates_and_version_history.html` | `fw_window.FW_UPDATE_URLS` |
| `github.com/duckyPad/duckyPad-profile-autoswitcher` | `web_links.open_profile_autoswitcher_url` |
| `discord.gg/4sJCBx5` | `README.md`, `web_links.open_discord_link` |
| GitHub API (releases, firmware listings) | `check_update.pc_app_release_url`, `firmware_url_dpp`, `firmware_url_dp20` |
| DPDS-Standard-Library raw file and README | `ds_stdlib.stdlib_url`, `web_links.stdlib_readme_url` |

## 11. The new UI's toolchains (F2, `app/`)

The new UI adds two toolchains beside uv. The Tk app and its builds do not use them.

| Tool | Version | Used for |
|---|---|---|
| Node | 26 | Vite, Vitest, Playwright, the Tauri CLI |
| pnpm | `packageManager` in `app/package.json` | Installs `app/` from `app/pnpm-lock.yaml` |
| Rust | stable (rustup) | The Tauri shell `app/src-tauri/` (`Cargo.lock` checked in) |
| WebKitGTK 4.1 and friends | system packages (Linux only) | Building the shell on Linux; the package list is in `app/README.md` |

- Versions are exact: `app/package.json` (with `save-exact` in `app/.npmrc`) and `=` pins in `app/src-tauri/Cargo.toml`, both locked.
- The app version is `version` in `app/package.json` (`5.0.0-alpha.0` until the first new-app release, §5); `tauri.conf.json` reads it and `Cargo.toml` repeats it.
- The `v5.*` tag that equals `app/package.json`'s version builds the release packages (§8.2); any other tag is refused: `.github/workflows/app-package.yml` freezes the core and bundles it with `app/src-tauri/release.conf.json`. A manual run of `app.yml` is its dry run.
- `pnpm tauri dev` starts the core from source with `uv run python duckypad_core.py` in `src/`, so it needs `uv sync` first. The Windows test installer bundles the PyInstaller one-folder build under `core/`.
- On changes under `app/`, `.github/workflows/app.yml` runs type checks, Vitest, `cargo fmt --check`, a shell build and Rust unit tests on Windows, macOS and Linux. Playwright exercises the fake backend on Linux. A manual run also builds and checks the [Windows test installer](../app/README.md#try-a-windows-test-build) and uploads it to the run's artifacts.
