# Build, run and release

Paths are relative to the repo root. Current-code references name the module and symbol (for example `ds_stdlib.fetch_update`) or a file; line numbers appear only for history and are at `e8d5d58`.

## 1. Repo layout (tooling view)

| Path | Purpose |
|---|---|
| `README.md` | The fork's README (about 120 lines): what the app does, screenshots, the refactor's goals and roadmap, run from source, tests, a docs index, upstream links and the licence. History: at `e8d5d58` it was upstream's 15-line user README (download, docs, feedback), whose link `[duckyPad Macropads](duckypad.com)` at line 3 had no scheme, so GitHub treated it as a relative path; the fork's README links `https://duckypad.com`. |
| `LICENSE` | Licence file. |
| `.gitignore` | `src/sample_*`, `src/test.txt`, `src/out.dsb`, `.venv/`, `__pycache__/`, `.pytest_cache/`, `src/pgmlst*`, `build/`, `dist/`, `tests/ui/_actual/`, and the build scripts' outputs `src/*.zip`, `src/*.spec` and `src/duckypad_config_*/` (the macOS build leaves its folder there). Does **not** ignore zips outside `src/`, or `pgmlst*` files outside `src/`. |
| `push.sh` | Deletes generated files (`*.dsb`, `*.b#*`, `*.s#*`, `*.l#*`, `*.csv#*`, `.DS_Store`, `*.eggs*`, `__pycache__`, ESP-IDF `.component_hash`), then `git add --all`, commits with the given message, pushes the current branch to `origin`, and stops there. It does not run `git reset --hard HEAD; git clean -f -d`; that is `reset.sh`. |
| `reset.sh` | `git reset --hard HEAD; git clean -f -d`. **Destroys uncommitted work and untracked files.** |
| `src/` | All app code; also the working directory for every script. Untracked debug outputs `src/pgmlst0_preprocessed.txt`, `src/pgmlst1_unoptimized.py`, `src/pgmlst2_optimized.py` (from the compiler CLI) are gitignored (`src/pgmlst*`). |
| `pyproject.toml`, `uv.lock`, `.python-version` | uv project (not a package, `tool.uv.package = false`): `[project].dependencies` (9 packages, unpinned except `duckstack-compiler`, which names a commit; `pywin32` with a `sys_platform == 'win32'` marker), dev group `pytest`, `pytest-xdist` and `packaging`, `requires-python = ">=3.13"`, pytest config. `uv.lock` pins the resolved versions; `.python-version` is `3.13`. |
| `src/requirements.txt` | The same 9 packages for pip users of the source zip (the zip holds `src/` only), ends with a newline. `tests/test_requirements.py` keeps it equal to `pyproject.toml`. |
| `src/_build_windows.py`, `src/_build_mac_pyinstaller.py`, `src/_zip_source.py` | Packaging. |
| `src/_icon.ico`, `src/_icon.icns` | Icons. |
| `resources/dumpsd_standalone.py` | Old standalone 2020 SD dumper. |
| `resources/notes.md` | Release notes, todo, migration notes. |
| `resources/dpp convert.odt` | LibreOffice doc, probably about profile conversion (UNCERTAIN, not opened). |

CI: `.github/workflows/tests.yml` sets up uv (`astral-sh/setup-uv`, which installs the Python of `.python-version`), runs `uv sync --locked` and `uv run --locked python -m pytest` on Windows, macOS and Linux with Python 3.13 only. It skips pushes and pull requests that change only Markdown files or `docs/` (Markdown under `tests/fixtures/` is test data and still triggers it). On Linux it runs under `xvfb-run` and also installs the hidapi system libraries. When a run fails, it uploads `tests/ui/_actual/` as an artifact. `.github/workflows/frozen-build.yml` (step 7.10) runs only by hand (`workflow_dispatch`): on `macos-latest` and `windows-latest` it runs `uv sync --locked --no-dev` (the runtime deps, PyInstaller included), runs the repo's own build script through `uv run` (`_build_mac_pyinstaller.py` / `_build_windows.py`), launches the result for 15 s (macOS through the generated `run.sh`, in the background; Windows from the unzipped build), fails if the app exited or printed a `Traceback`, then kills it and uploads the launch logs (artifact `frozen-launch-*`). Only stderr reaches those logs: the frozen app's stdout, redirected to a file, is block-buffered (the PyInstaller bootloader ignores `PYTHONUNBUFFERED`) and the forced kill drops the buffer, so the welcome lines and the stdlib fetch never show. Tracebacks go to stderr, which Python line-buffers, so the `Traceback` check still sees a startup or Tk-callback crash. The tests are in `tests/` (see `tests/README.md`). `pyproject.toml` holds the dependencies and the pytest config. There is still no `setup.py`, no lint config and no release automation.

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
- Python version: `requires-python = ">=3.13"` in `pyproject.toml`; `.python-version` pins `3.13`, the one version CI tests (before the uv move CI also tested 3.12). The code itself needs at least 3.11 (`hashlib.file_digest` in `scan_md5.get_md5_str`; `str | None` in `dsvm_make_bytecode.classify_name` needs 3.10). `sync_exec._delete_tree` walks the folder itself instead of using `shutil.rmtree(onexc=...)`. That began as a 3.11 workaround (bug sweep, B56) and stays on 3.13, because `rmtree` drops `FileNotFoundError` before it calls `onexc` (B92, closed). `_build_mac_pyinstaller.py` nests double quotes inside an f-string (the `chmod` line), which needs 3.12+ (PEP 701). The local interpreter used during this audit was 3.13.1.
- No admin rights needed on Windows. Linux needs root (or udev rules) for HID; the app tells the user to "run me in sudo". macOS builds run via `sudo ./app`.
- **Linux fonts with uv:** the Linux Python that uv downloads (measured with 3.13.18) bundles Tk 9.0.4 built without Xft, so the app shows coarse X11 bitmap fonts and narrower tab stops. For normal fonts, install a system Python 3.13 with Tk 8.6 and set `UV_PYTHON_PREFERENCE=only-system` for `uv sync` and `uv run`; delete a `.venv` made with the uv Python first. This is for running the app: the Linux UI goldens match the uv Python (PR #55), so the snapshot tests fail on Tk 8.6.
- Environment variables: `DUCKYPAD_UI_SCALE`, `DUCKYPAD_MS_MOUNTPOINT`, `DUCKYPAD_MS_TIMEOUT` (see [architecture.md §5](architecture.md)).
- User data: `%APPDATA%\dekuNukem\duckypad_config\` (`user_data_dir(appname, appauthor, roaming=True)`, `shared.app_save_path` since step L1b), with subfolders `profile_backups`, `hid_dump`, `temp_dir`, `dpds_libs`.
- Entry point: `python duckypad_config.py` and both PyInstaller builds run the file as `__main__`, whose last statement is `if __name__ == '__main__': main()` (step 7.10). Importing the module builds nothing; `main()` calls `tk_gui.main(THIS_VERSION_NUMBER)` (step L5b), which calls `start_gui(version)` (dark-mode check, app-data folders and welcome lines, load of the cached stdlib, `ui_app.build_app`), arms the 500 ms timer and runs `mainloop`. `app_bootstrap.configure_process()` sets `SSL_CERT_FILE` at import of `tk_gui`, right after its import block, so it is in place before the first fetch (step L1b; before it `shared.py` did so at its first import).
- Startup makes two network calls, each on a daemon thread since step 8.5 (B20), so the window opens without waiting, offline too: the stdlib fetch (`startup_checks.load_stdlib`; 5 s timeout, 30 s until step 6; skipped if a downloaded copy younger than 12 h exists) and the app update check (`tk_gui.show_app_update`, called while `ui_app.build_app` builds the footer; 2 s timeout). Save and Export wait for a running fetch. Until step 8.5 both calls blocked startup on the main thread (at module import until step 7.10). The firmware check on connect (`tk_gui.dpp_is_fw_compatible`, through `fw_gate.print_fw_update_label`) uses a 2 s timeout for both models (the 2020 check had none until step 2, B20) and runs on the worker since step 8.4.
- To compile a script without the GUI: `uv run python -m dsvm_make_bytecode myscript.txt out.dsb` (writes `pgmlst*.txt/.py` debug files into the cwd).

## 3. Dependencies (`pyproject.toml`, unpinned there except `duckstack-compiler`, versions locked in `uv.lock`; `src/requirements.txt` mirrors them for pip; the dev group adds `pytest`, `pytest-xdist` and `packaging`)

| Package | Used for | Where |
|---|---|---|
| `platformdirs` | App-data path | `shared` (`user_data_dir` for `shared.app_save_path`; since step L1b). At `e8d5d58` `scan_md5.py` also star-imported it, unused; it no longer does. |
| `hidapi` | `hid` module, USB HID | `hid_common`, `hid_find`, `hid_op`, `sync_exec`, `dp20_dumpsd` |
| `psutil` | List partitions to find the Pro's drive | `hid_op.get_duckypad_drive_windows` and `hid_op.get_duckypad_drive_mac` (`psutil.disk_partitions`) |
| `pyinstaller` | Builds only | `_build_*.py` |
| `requests` | stdlib download | `http_fetch.requests_get` (the default fetch of `ds_stdlib.fetch_update`), `ds_stdlib` (only to catch `RequestException`) |
| `darkdetect` | macOS dark mode at startup | `tk_gui.is_window_dark` (one `darkdetect.isDark()` call, on macOS only since the B41 fix) |
| `certifi` | CA bundle; `SSL_CERT_FILE` set at import so `urllib` works in the frozen app | `app_bootstrap.configure_process` (since step L1b; was `shared.py:3-4` at `e8d5d58`) |
| `duckstack-compiler` (a commit of `msetsma/DuckStack`) | The duckyScript compiler, the `dsvm_*` modules (§7) | `compile_service`, `syntax_check`, `ui_header_editor` |
| `pywin32` (`; sys_platform == "win32"`, Windows only) | `win32api.GetVolumeInformation` for the drive label; `win32file` for the eject (B76) | `hid_op` (imported only on `win32`, used by `get_duckypad_drive_windows`) and `win_volume` (`win32file`, same condition); removed from requirements in `2a06cdd`, restored with a platform marker in step 2 (B23) |

Two HTTP stacks are used, both wrapped by `http_fetch` (step 6): `urllib_get` (`urllib.request`, default for `check_update`) and `requests_get` (`requests`, default for `ds_stdlib.fetch_update`). Each caller takes a `fetch` parameter. `ds_stdlib` still imports `requests` itself, only to catch `RequestException` from an injected fetch.

## 4. Builds

```mermaid
flowchart TD
    V["duckypad_config.py<br/>THIS_VERSION_NUMBER = '4.0.3'"] -->|"text scan, split on single quote"| W & M & Z
    W["_build_windows.py (win32 only)"] --> W1["clean: __pycache__, build, dist, *.spec, duckypad*.zip"]
    W1 --> W2["PyInstaller duckypad_config.py --icon=_icon.ico --collect-all=certifi<br/>one-folder, console kept"]
    W2 --> W3["rename dist/duckypad_config -> dist/duckypad_config_4.0.3_win10_x64"]
    W3 --> W4["zip -> src/duckypad_config_4.0.3_win10_x64.zip"]
    W4 --> W5["clean again (removes dist)"]
    M["_build_mac_pyinstaller.py (darwin only)"] --> M1["PyInstaller --onefile --icon=_icon.icns<br/>name duckypad_config_4_0_3_macOS_ARM"]
    M1 --> M2["rename dist/ to folder duckypad_config_4_0_3_macOS_ARM<br/>add run.sh (sudo ./exe) + README.txt"]
    M2 --> M3["zip duckypad_config_4_0_3_macOS_ARM.zip<br/>then clean (folder is left in src)"]
    Z["_zip_source.py"] --> Z1["delete every *.zip in src/ (Path.glob, unlink)<br/>(also deletes the Windows/mac build zips)"]
    Z1 --> Z2["Windows: 7z.exe a duckypad_config_4.0.3_source.zip ./<br/>-x!name for each EXCLUDED_TOP_LEVEL entry, -xr!__pycache__<br/>macOS/Linux: zip -r ... ./ -x name for each entry, -x *__pycache__*"]
    W4 & M3 & Z2 -.manual upload.-> R["GitHub Release on duckyPad/duckyPad-Configurator"]
```

Notes:

- **Version** is scraped from the main file by one helper, `_zip_source.main_version` (the `THIS_VERSION_NUMBER =` line split on `'`, in `read_version`); `_build_windows.py` and `_build_mac_pyinstaller.py` import it (B91, fixed). It requires single quotes around the value. Without a version line every build script prints `could not find version number!` and exits with status 1, before it deletes anything. `tests/test_build_scripts.py` runs both PyInstaller scripts with a fake PyInstaller and pins their arguments and archive names.
- **Windows** (`src/_build_windows.py`): exits unless `win32`; `--noconsole` is commented out, so the console with debug prints stays; `clean()` uses a bare `except`. The script passes no `--paths`; PyInstaller finds the package `src/dpconfig/` because the entry script's folder is on its search path (checked with `domain` in step L2: the built exe launched). The subpackages `adapters` (step L3), `service_layer` (step L4a) and `entrypoints.tk` (step L5a) are found the same way: at L5b a Windows build with the script's PyInstaller arguments (into a scratch folder) stayed up for 12 s with no traceback. After L6 the Windows and macOS builds both launched with no traceback (`frozen-build.yml` run 46934995364 on `cd97cde`).
- **macOS** (`src/_build_mac_pyinstaller.py`): no `--collect-all=certifi` (whether the mac build hits the SSL error is UNCERTAIN).
- **Source zip** (`src/_zip_source.py`, rewritten in step L0): needs `7z.exe` on PATH on Windows and `zip` on macOS/Linux, run without a shell (`subprocess.run(..., check=True)`, so a failed archiver stops the script). It leaves out the named top-level build files in `EXCLUDED_TOP_LEVEL` (the three `_*.py` scripts, both `_icon.*` files and a nonexistent `setup.py`) and every `__pycache__` folder at any depth; package folders and their `__init__.py` files are kept (before L0 it excluded every top-level `_*` name, which also missed nested `__pycache__`). `tests/test_zip_source.py` pins both argvs and fails when a new top-level `_*` file is not in the list. It first deletes every `*.zip` in the working directory, which removes any build zip already in `src/`, so run it before the platform builds or after uploading their zips. A missing version line or an unsupported OS exits with status 1. Anything else in `src/` (e.g. `pgmlst*` debug files, a `.venv`) is zipped too.
- Both PyInstaller scripts start with `clean(additional='duckypad*.zip')`, so they also delete earlier zips in `src/`; the final `clean()` keeps the new zip.
- **Entry point** (step 7.10): both scripts give PyInstaller `duckypad_config.py`, which the frozen app runs as `__main__`, so `if __name__ == '__main__': main()` starts it. Checked for step 7.10: the Windows build (the script's exact PyInstaller arguments into a scratch folder) stays up, prints no traceback, and its live process has `SSL_CERT_FILE` pointing at the bundled `_internal/certifi/cacert.pem`; its startup stdlib fetch succeeded. macOS is checked by the manual `frozen-build` workflow (§1).
- **Linux**: no build script; users run from source.
- No code signing, no Windows version resource.

## 5. Versioning

- App version: single constant `duckypad_config.THIS_VERSION_NUMBER = '4.0.3'` (at `e8d5d58` it was `'4.0.2'`, at line 204). The changelog is the bare string after the import in `duckypad_config.py`, running 0.13.5 to 4.0.3. Until step 2 the constant was still `'4.0.2'` (never bumped for 4.0.3 "Dark mode detect") and a leftover merge-conflict marker `<<<<<<< HEAD` from merge `4ba535e` sat in the docstring; both were fixed in B25, and `tests/test_release_version.py` checks that the constant equals the last changelog entry, that the file has no conflict markers, and that the build scripts' scrape rule returns the constant.
- Milestones from the changelog: 1.0.0 (2023-02-06, duckyScript 3 public beta), 2.0.0 (2024-11-21, duckyPad Pro), 3.0.0 (undated, unified configurator public beta), 4.0.0 (2025-12-25, DSVM v2), 4.0.1 (2026-01-17, "New HID command format"; the matching commit `083d386` is "new HID RTC set format"), 4.0.2 (2026-01-28, `SSL_CERT_FILE` fix), 4.0.3 (2026-01-30, dark mode).
- Firmware window: `3.0.0`-`3.10.0` for both models (`fw_window.FW_WINDOWS`; lines 208-211 of `duckypad_config.py` at `e8d5d58`).
- Bytecode: `dsvm_make_bytecode.DS_VM_VERSION = 2`, unused duplicate `dsvm_common.DSVM_VERSION = 2`.

## 6. Update checks (`src/dpconfig/adapters/check_update.py`)

| Function | Endpoint | Parse | Timeout |
|---|---|---|---|
| `get_pc_app_update_status(v)` | `pc_app_release_url` = `api.github.com/repos/duckyPad/duckyPad-Configurator/releases/latest` | `version_key(tag_name)` (a pre-release tag sorts below its release, B44) | 2 s |
| `get_firmware_update_status_dpp` | `firmware_url_dpp` = `api.github.com/repos/dekuNukem/duckyPad-Pro/contents/firmware?ref=master` | files `DPP_FW_<ver>[_...].bin`, highest version by `version_key` (B44) | 2 s |
| `get_firmware_update_status_dp20` | `firmware_url_dp20` = `api.github.com/repos/dekuNukem/duckyPad/contents/firmware?ref=master` | files `duckypad_v<ver>.dfu`, highest version by `version_key` (B44) | 2 s (none before step 2, B20) |
| `get_firmware_update_status(info)` | dispatch on `dp_model` | | |

Each check returns `UpdateStatus` (an `IntEnum`): 0 = up to date, 1 = update available, 2 = unknown/error. Unknown/error covers the named errors in `_CHECK_ERRORS`: `NetworkError`, `ValueError`, `LookupError`, `TypeError` and `AttributeError`. These are logged with `logger.warning`, not printed; any other exception propagates. Each check takes an optional `fetch` (`http_fetch.HttpGet`, default `urllib_get`) and calls it with `UPDATE_CHECK_TIMEOUT_S` = 2 s. Versions compare with `version_order.version_key`, so a pre-release tag such as `4.1.0-beta` sorts below its release (B44, fixed). History: at `e8d5d58` every check compared with `check_update.versiontuple` (lines 9-10), which strips `v` from both ends (`str.strip('v')`) and requires all-integer parts, so such a tag yielded "Unknown". `versiontuple` now lives in `version_order` (step L1d), and `version_key` builds on it. Unauthenticated GitHub API: 60 requests/hour per IP.

Other fetch: DPDS stdlib from `raw.githubusercontent.com/duckyPad/DPDS-Standard-Library/refs/heads/master/releases/duckypad_stdlib_latest.txt` (`ds_stdlib.stdlib_url`), at most every 12 h, stored as `dpds_stdlib_<unixtime>.txt`; the old copies are deleted after the new one is written (step 8.5). The built-in copy is `dpds_stdlib_0.txt` and does not count for the 12 h, so a first install downloads (B111). Timeouts (step 6, B20): the automatic startup fetch uses `ds_stdlib.STARTUP_FETCH_TIMEOUT_S` = 5 s; the "Fetch Latest" button (`force_fetch=True`) keeps `STDLIB_FETCH_TIMEOUT_S` = 30 s.

## 7. Updating the compiler

The compiler is the package `duckstack-compiler`, built from the root `pyproject.toml` of our fork `msetsma/DuckStack`. `pyproject.toml` and `src/requirements.txt` name a full commit (`https://github.com/msetsma/DuckStack/archive/<commit>.zip`), so pip users need no git. `uv.lock` also records the archive's hash. `tests/test_requirements.py` rejects a branch or tag URL.

> **Note.** The pinned commit is on fork branch `release/2.0` (tag `compiler-v2.0.6`): fork `master` with every compiler fix, minus upstream `e3054d2` (the `_DT_*` reserved variables). Those names are new reserved memory-map slots, so move to a commit that has them only as a deliberate change with a firmware-compat check and the compiler goldens. It also has the unused upstream helpers `compile_duckyscript*`, which the copies once vendored here lacked.

To change the compiler:

1. Make the fix in the fork, never here. A fix goes to `master`; cherry-pick it to `release/2.0` while the Configurator stays on that branch. To take upstream changes, merge `upstream/master` into the fork. A new `ds_compiler` module must be added to `py-modules` in the fork's `pyproject.toml`.
2. Bump `version` in the fork's `pyproject.toml` and tag the commit `compiler-v<version>`. The tag keeps the pinned commit reachable; never move or delete it.
3. Put the new commit in `pyproject.toml` and `src/requirements.txt`, then run `uv lock` and `uv sync`.
4. Run the suite. Moving the pin is a behaviour change: review every changed compiler golden and ABI table, and check firmware compatibility.

To try a local checkout of the fork: `uv pip install -e <path to DuckStack>`, then run the tests with `uv run --no-sync`. `uv sync` restores the pin.

If GitHub ever repacks the archive, `uv sync --locked` fails on the hash. Check that the commit's content is unchanged, then lock again with `uv lock --upgrade-package duckstack-compiler --refresh-package duckstack-compiler`.

History: until 2026-12-02 the six `dsvm_*.py` files were copied into `src/` by `resources/_pull_dsvm.py`, with no recorded revision; commits like `e19397b` "latest dsvm", `38bcf37` "updated to latest compiler" and `b584eb9` "latest vm" are such syncs. The startup line "NOTE TO MYSELF: Don't forget to include latest DSVM compiler! Copy and replace." was the reminder for that step and went with it.

## 8. Release process (manual)

1. Bump `THIS_VERSION_NUMBER` and add a changelog entry in the docstring.
2. Optionally move the compiler pin, but only as a deliberate change with a firmware-compat check (§7).
3. In `src/`: optionally run `python _zip_source.py` **first** (it deletes every `*.zip` in `src/`). Then on Windows run `python _build_windows.py`; on macOS run `python _build_mac_pyinstaller.py`. Each build deletes `duckypad*.zip` before building, so copy each platform's zip out of `src/` before running the next script there.
4. Upload the zips to a GitHub Release on `duckyPad/duckyPad-Configurator`; the tag must parse with `version_order.version_key` (`check_update.version_key` before step L1d; digits and dots, optional leading `v`, optionally a pre-release suffix such as `-beta.1` or `rc1`, B44) for the in-app update check.
5. Do not commit the zips (history already carries several; see below).

## 9. Git history

- At the audit snapshot (`e8d5d58`): 184 commits reachable from `HEAD`, all authored by `dekuNukem` (upstream maintainer); the "dark mode" and "ssl cert" commits are upstream work. Since then the fork owner has added the refactor commits (204 reachable from `HEAD` at step 7.5b, `5e06a40`; 235 at `56fa9ae`, the uv move). Remotes: `origin` = `msetsma/duckyPad-Configurator` (the fork, push here), `upstream` = `https://github.com/duckyPad/duckyPad-Configurator`.
- Root commits 2024-09-13; real work begins 2025-03-20 with `da5da9b` "copied over current configurator". Versions 0.x-2.x were developed in another repo (probably `dekuNukem/duckyPad-Pro`, UNCERTAIN).
- Activity: 2025-03 (62 commits), 2025-04 (41), 2026-01 (54) are the bursts; otherwise a few per month.

Recent commits:

| Commit | Date | Change |
|---|---|---|
| `e8d5d58` | 2026-03-15 | requirements: + `darkdetect`, + `certifi` (both were already imported before this) |
| `9a31185` | 2026-02-09 | Removed the committed 4.0.2 Windows zip from the tree (the blob stays in history) |
| `4ba535e` | 2026-02-09 | Merge "dark"; left the `<<<<<<< HEAD` marker at `src/duckypad_config.py:196` |
| `99955c7` | 2026-02-09 | `certifi` + `SSL_CERT_FILE`; `--collect-all=certifi`; committed a 13 MB release zip |
| `fa70805`..`0558bee` | 2026-01-30 | Dark mode: `darkdetect`, three theme colour variables |
| `2a06cdd` | 2026-01-28 | requirements: removed `pywin32`, added `requests` |
| `1df4a6e` | 2026-01-28 | Version 4.0.2 |
| `79bf8a6`..`c268465` | 2026-01-28 | `open_url_safe` for Linux sudo |
| `e19397b`, `38bcf37`, `b584eb9` | 2026-01 | Compiler syncs from DuckStack |
| `083d386` | 2026-01-17 | New HID RTC set format |
| `d399707`..`0a257ed` | 2026-01-07..10 | User header (import) editor with periodic syntax check ("half second check", `a12b1ab`), right-click menu, stdlib load/fetch/docs buttons |

Large binaries in history: Windows build zips 3.0.0 (`73b6b0e`, 12.3 MB), 3.1.0 (`7a9e52e`, 12.3 MB), 4.0.2 (`99955c7`, 13.1 MB); `duckyPad-profile-autoswitcher.zip` (27.5 MB) plus `duckyPad_Profile_Firefox.zip` (4 KB) (`5f0b895`); a whole PyInstaller output folder in `50d1969` (995 files, including a 2.3 MB `duckypad_config.exe` and 1.4 MB `_internal/base_library.zip`); `sample_profiles.zip` (0.23 MB, `4f769f2`). Sizes are from `git show --stat`. Removing them needs a history rewrite. Cause: `push.sh` runs `git add --all`, and `.gitignore` did not exclude build outputs. It does now (§1).

## 10. External URLs

| URL | Where |
|---|---|
| `github.com/duckyPad/duckyPad-Configurator/releases/latest` | `README.md`, `web_links.app_update_click` (`shared.py:46` at `e8d5d58`) |
| `dekunukem.github.io/duckyPad-Pro/doc/getting_started.html`, `duckyscript_info.html`, `linux_macos_notes.html`, `troubleshooting.html`, `store_links.html`, `README.html` | the `web_links` link wrappers (`shared.py` at `e8d5d58`) |
| `dekunukem.github.io/duckyPad-Pro/doc/fw_update.html`, `dekunukem.github.io/duckyPad/firmware_updates_and_version_history.html` | `fw_window.FW_UPDATE_URLS` (`duckypad_config.py:363,365` at `e8d5d58`) |
| `github.com/duckyPad/duckyPad-profile-autoswitcher` | `web_links.open_profile_autoswitcher_url` (`shared.py:49` at `e8d5d58`) |
| `discord.gg/4sJCBx5` | `README.md`, `web_links.open_discord_link` (`shared.py:43` at `e8d5d58`) |
| GitHub API (releases, firmware listings) | `check_update.pc_app_release_url`, `firmware_url_dpp`, `firmware_url_dp20` |
| DPDS-Standard-Library raw file and README | `ds_stdlib.stdlib_url`, `web_links.stdlib_readme_url` (`ds_stdlib.py:108,113` at `e8d5d58`) |
