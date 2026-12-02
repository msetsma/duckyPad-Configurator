# Build, run and release

Paths are relative to the repo root.

## 1. Repo layout (tooling view)

| Path | Purpose |
|---|---|
| `README.md` | 15-line user README (no trailing newline, so `wc -l` reports 14) (download, docs, feedback). The link `[duckyPad Macropads](duckypad.com)` at line 3 has no scheme, so GitHub treats it as a relative path. |
| `LICENSE` | Licence file. |
| `.gitignore` | `src/sample_*`, `src/test.txt`, `src/out.dsb`, `.venv/`, `__pycache__/`, `.pytest_cache/`, `src/pgmlst*`, `build/`, `dist/`, `tests/ui/_actual/`. Does **not** ignore `*.zip` or `*.spec`, or `pgmlst*` files outside `src/`. |
| `push.sh` | Deletes generated files (`*.dsb`, `*.b#*`, `*.s#*`, `*.l#*`, `*.csv#*`, `.DS_Store`, `*.eggs*`, `__pycache__`, ESP-IDF `.component_hash`; `push.sh:6-14`), then `git add --all`, commits with the given message, pushes the current branch to `origin` (`push.sh:16-20`), and stops there (`push.sh` ends at line 20). It does not run `git reset --hard HEAD; git clean -f -d`; that is `reset.sh`. |
| `reset.sh` | `git reset --hard HEAD; git clean -f -d`. **Destroys uncommitted work and untracked files.** |
| `src/` | All app code; also the working directory for every script. Untracked debug outputs `src/pgmlst0_preprocessed.txt`, `src/pgmlst1_unoptimized.py`, `src/pgmlst2_optimized.py` (from the compiler CLI) are gitignored (`src/pgmlst*`). |
| `pyproject.toml`, `uv.lock`, `.python-version` | uv project (not a package, `tool.uv.package = false`): `[project].dependencies` (8 unpinned packages, `pywin32` with a `sys_platform == 'win32'` marker), dev group `pytest`, `pytest-xdist` and `packaging`, `requires-python = ">=3.13"`, pytest config. `uv.lock` pins the resolved versions; `.python-version` is `3.13`. |
| `src/requirements.txt` | The same 8 packages for pip users of the source zip (the zip holds `src/` only), ends with a newline. `tests/test_requirements.py` keeps it equal to `pyproject.toml`. |
| `src/_build_windows.py`, `src/_build_mac_pyinstaller.py`, `src/_zip_source.py` | Packaging. |
| `src/_icon.ico`, `src/_icon.icns` | Icons. |
| `resources/_pull_dsvm.py` | Pulls the compiler from DuckStack. |
| `resources/_scrap.py` | 1913 lines of dead scratch code. |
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
- Python version: `requires-python = ">=3.13"` in `pyproject.toml`; `.python-version` pins `3.13`, the one version CI tests (before the uv move CI also tested 3.12). The code itself needs at least 3.11 (`hashlib.file_digest` in `scan_md5.py:8`; `str | None` in `dsvm_make_bytecode.py:138` needs 3.10). `sync_exec._delete_tree` walks the folder itself instead of `shutil.rmtree(onexc=...)` so it keeps working on 3.11 (bug sweep, B56). `_build_mac_pyinstaller.py:76` nests double quotes inside an f-string, which needs 3.12+ (PEP 701). The local interpreter used during this audit was 3.13.1.
- No admin rights needed on Windows. Linux needs root (or udev rules) for HID; the app tells the user to "run me in sudo". macOS builds run via `sudo ./app`.
- Environment variables: `DUCKYPAD_UI_SCALE`, `DUCKYPAD_MS_MOUNTPOINT`, `DUCKYPAD_MS_TIMEOUT` (see [architecture.md §5](architecture.md)).
- User data: `%APPDATA%\dekuNukem\duckypad_config\` (`user_data_dir(appname, appauthor, roaming=True)`, `shared.py:36-42` since step L1b), with subfolders `profile_backups`, `hid_dump`, `temp_dir`, `dpds_libs`.
- Entry point: `python duckypad_config.py` and both PyInstaller builds run the file as `__main__`, whose last statement is `if __name__ == '__main__': main()` (step 7.10). Importing the module builds nothing; `main()` calls `start_gui()` (dark-mode check, app-data folders and welcome lines, stdlib load, `ui_app.build_app`), arms the 500 ms timer and runs `mainloop`. `app_bootstrap.configure_process()` sets `SSL_CERT_FILE` (and prints the "NOTE TO MYSELF" line) at import of `duckypad_config`, right after its import block, so it is in place before the first fetch (step L1b; before it `shared.py` did both at its first import).
- Startup does blocking network I/O on the main thread, inside `main()` before the Tk main loop (at module import until step 7.10): stdlib fetch (`load_stdlib`, `duckypad_config.py:299`; up to 30 s at commit `e8d5d58`, 5 s since step 6, B20; skipped if a copy younger than 12 h exists) and app update check (`show_app_update`, `duckypad_config.py:740`, called while `ui_app.build_app` builds the footer; 2 s timeout). Offline starts can therefore be slow. The firmware check on connect (`dpp_is_fw_compatible`, `duckypad_config.py:461`, through `fw_gate.print_fw_update_label`, `fw_gate.py:41`) uses a 2 s timeout for both models (the 2020 check had none until step 2, B20).
- To compile a script without the GUI: `python dsvm_make_bytecode.py myscript.txt out.dsb` (writes `pgmlst*.txt/.py` debug files into the cwd).

## 3. Dependencies (`pyproject.toml`, unpinned there, versions locked in `uv.lock`; `src/requirements.txt` mirrors them for pip; dev group adds `pytest`)

| Package | Used for | Where |
|---|---|---|
| `platformdirs` | App-data path | `shared.py:9,38` (step L1b), `scan_md5.py:4` (star import, appears unused there: UNCERTAIN) |
| `hidapi` | `hid` module, USB HID | `hid_common.py:1`, `hid_op.py:2`, `dp20_dumpsd.py:2` |
| `psutil` | List partitions to find the Pro's drive | `hid_op.py:5,36,48` |
| `pyinstaller` | Builds only | `_build_*.py` |
| `requests` | stdlib download; `_pull_dsvm.py` | `ds_stdlib.py:3`, `resources/_pull_dsvm.py` |
| `darkdetect` | OS dark mode at startup | `duckypad_config.py:82,848` (one call in `start_gui`, since step 7.10; was at import) |
| `certifi` | CA bundle; `SSL_CERT_FILE` set at import so `urllib` works in the frozen app | `app_bootstrap.py:21` (since step L1b; was `shared.py:3-4`) |
| `pywin32` (`; sys_platform == "win32"`, Windows only) | `win32api.GetVolumeInformation` for the drive label | `hid_op.py:11-12`; removed from requirements in `2a06cdd`, restored with a platform marker in step 2 (B23) |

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
    Z["_zip_source.py"] --> Z1["rm -fv ./*.zip<br/>(also deletes the Windows/mac build zips)"]
    Z1 --> Z2["Windows: 7z a duckypad_config_4.0.3_source.zip ./ -x!_* -x!setup.py<br/>other: zip -r ... -x '_*' -x 'setup.py'"]
    W4 & M3 & Z2 -.manual upload.-> R["GitHub Release on duckyPad/duckyPad-Configurator"]
```

Notes:

- **Version** is scraped from the main file by every build script (`_build_windows.py:27-40` and copies in the other two). It requires single quotes around the value.
- **Windows** (`src/_build_windows.py`): exits unless `win32`; `--noconsole` is commented out, so the console with debug prints stays; `clean()` uses a bare `except`.
- **macOS** (`src/_build_mac_pyinstaller.py`): no `--collect-all=certifi` (whether the mac build hits the SSL error is UNCERTAIN); exception message still says `build_windows exception:` (copy-paste).
- **Source zip** (`src/_zip_source.py`, rewritten in step L0): needs `7z.exe` on PATH on Windows and `zip` on macOS/Linux, run without a shell (`subprocess.run(..., check=True)`, so a failed archiver stops the script). It leaves out the named top-level build files in `EXCLUDED_TOP_LEVEL` (the three `_*.py` scripts, both `_icon.*` files and a nonexistent `setup.py`) and every `__pycache__` folder at any depth; package folders and their `__init__.py` files are kept (before L0 it excluded every top-level `_*` name, which also missed nested `__pycache__`). `tests/test_zip_source.py` pins both argvs and fails when a new top-level `_*` file is not in the list. It first deletes every `*.zip` in the working directory, which removes any build zip already in `src/`, so run it before the platform builds or after uploading their zips. A missing version line or an unsupported OS exits with status 1. Anything else in `src/` (e.g. `pgmlst*` debug files, a `.venv`) is zipped too.
- Both PyInstaller scripts start with `clean(additional='duckypad*.zip')`, so they also delete earlier zips in `src/`; the final `clean()` keeps the new zip.
- **Entry point** (step 7.10): both scripts give PyInstaller `duckypad_config.py`, which the frozen app runs as `__main__`, so `if __name__ == '__main__': main()` starts it. Checked for step 7.10: the Windows build (the script's exact PyInstaller arguments into a scratch folder) stays up, prints no traceback, and its live process has `SSL_CERT_FILE` pointing at the bundled `_internal/certifi/cacert.pem`; its startup stdlib fetch succeeded. macOS is checked by the manual `frozen-build` workflow (§1).
- **Linux**: no build script; users run from source.
- No code signing, no Windows version resource.

## 5. Versioning

- App version: single constant `THIS_VERSION_NUMBER = '4.0.3'` (`src/duckypad_config.py:204` at `e8d5d58`). The changelog is the module docstring (25-202), running 0.13.5 to 4.0.3. Until step 2 the constant was still `'4.0.2'` (never bumped for 4.0.3 "Dark mode detect") and a leftover merge-conflict marker `<<<<<<< HEAD` from merge `4ba535e` sat in the docstring; both were fixed in B25, and `tests/test_release_version.py` checks that the constant equals the last changelog entry, that the file has no conflict markers, and that the build scripts' scrape rule returns the constant.
- Milestones from the changelog: 1.0.0 (2023-02-06, duckyScript 3 public beta), 2.0.0 (2024-11-21, duckyPad Pro), 3.0.0 (undated, unified configurator public beta), 4.0.0 (2025-12-25, DSVM v2), 4.0.1 (2026-01-17, "New HID command format"; the matching commit `083d386` is "new HID RTC set format"), 4.0.2 (2026-01-28, `SSL_CERT_FILE` fix), 4.0.3 (2026-01-30, dark mode).
- Firmware window: `3.0.0`-`3.10.0` for both models (`duckypad_config.py:208-211`).
- Bytecode: `DS_VM_VERSION = 2` (`src/dsvm_make_bytecode.py:35`), unused duplicate `DSVM_VERSION = 2` (`src/dsvm_common.py:7`).

## 6. Update checks (`src/check_update.py`)

| Function | Endpoint | Parse | Timeout |
|---|---|---|---|
| `get_pc_app_update_status(v)` (17-25) | `api.github.com/repos/duckyPad/duckyPad-Configurator/releases/latest` | `version_key(tag_name)` (a pre-release tag sorts below its release, B44) | 2 s |
| `get_firmware_update_status_dpp` (31-44) | `api.github.com/repos/dekuNukem/duckyPad-Pro/contents/firmware?ref=master` | files `DPP_FW_<ver>[_...].bin`, highest version by `version_key` (B44) | 2 s |
| `get_firmware_update_status_dp20` (46-59) | `api.github.com/repos/dekuNukem/duckyPad/contents/firmware?ref=master` | files `duckypad_v<ver>.dfu`, highest version by `version_key` (B44) | 2 s (none before step 2, B20) |
| `get_firmware_update_status(info)` (61-66) | dispatch on `dp_model` | | |

Each check returns `UpdateStatus` (an `IntEnum`): 0 = up to date, 1 = update available, 2 = unknown/error. Unknown/error covers the named errors in `_CHECK_ERRORS`: `NetworkError`, `ValueError`, `LookupError`, `TypeError` and `AttributeError`. These are logged with `logger.warning`, not printed; any other exception propagates. Each check takes an optional `fetch` (`http_fetch.HttpGet`, default `urllib_get`) and calls it with `UPDATE_CHECK_TIMEOUT_S` = 2 s. `versiontuple` (58-59; 9-10 at `e8d5d58`) strips `v` from both ends (`str.strip('v')`) and requires all-integer parts, so a tag like `4.1.0-beta` yields "Unknown". Unauthenticated GitHub API: 60 requests/hour per IP.

Other fetch: DPDS stdlib from `raw.githubusercontent.com/duckyPad/DPDS-Standard-Library/refs/heads/master/releases/duckypad_stdlib_latest.txt` (`src/ds_stdlib.py:113`), at most every 12 h, stored as `dpds_stdlib_<unixtime>.txt` after deleting old copies. Timeouts (step 6, B20): the automatic startup fetch waits `ds_stdlib.STARTUP_FETCH_TIMEOUT_S` = 5 s; the "Fetch Latest" button (`force_fetch=True`) keeps `STDLIB_FETCH_TIMEOUT_S` = 30 s.

## 7. Updating the vendored compiler

`resources/_pull_dsvm.py` lists `api.github.com/repos/msetsma/DuckStack/contents/ds_compiler?ref=master` and downloads every `*.py` into the **current directory**, overwriting same-named files. Run it from `src/` and commit. No revision or hash is recorded, so the vendored DuckStack version is unknown; commits like `e19397b` "latest dsvm", `38bcf37` "updated to latest compiler", `b584eb9` "latest vm" are such syncs. The startup print in `shared.py:12` is the maintainer's reminder. `msetsma/DuckStack` is our fork of `duckyPad/DuckStack`. Its `master` is upstream `master` plus our compiler fixes (B1, B7, B53 in [tech-debt.md](tech-debt.md)). Make every compiler fix in the fork first, then mirror it here; a local-only fix to `dsvm_*.py` is overwritten by the next pull. To take upstream changes, merge `upstream/master` into the fork, then re-pull. A re-pull is a behaviour change: run the suite, and review every changed compiler golden and ABI table (for example, upstream added the `_DT_*` reserved variables and `compile_duckyscript_from_str` after the copy vendored here).

## 8. Release process (manual)

1. Bump `THIS_VERSION_NUMBER` and add a changelog entry in the docstring.
2. Optionally pull the latest compiler (`resources/_pull_dsvm.py`).
3. In `src/`: optionally run `python _zip_source.py` **first** (it deletes every `*.zip` in `src/`). Then on Windows run `python _build_windows.py`; on macOS run `python _build_mac_pyinstaller.py`. Each build deletes `duckypad*.zip` before building, so copy each platform's zip out of `src/` before running the next script there.
4. Upload the zips to a GitHub Release on `duckyPad/duckyPad-Configurator`; the tag must parse with `version_order.version_key` (`check_update.version_key` before step L1d; digits and dots, optional leading `v`, optionally a pre-release suffix such as `-beta.1` or `rc1`, B44) for the in-app update check.
5. Do not commit the zips (history already carries several; see below).

## 9. Git history

- At the audit snapshot (`e8d5d58`): 184 commits reachable from `HEAD`, all authored by `dekuNukem` (upstream maintainer); the "dark mode" and "ssl cert" commits are upstream work. Since then the fork owner has added the refactor commits (204 reachable from `HEAD` at step 7.5b, `5e06a40`). Remotes: `origin` = `msetsma/duckyPad-Configurator` (the fork, push here), `upstream` = `https://github.com/duckyPad/duckyPad-Configurator`.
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

Large binaries in history: Windows build zips 3.0.0 (`73b6b0e`, 12.3 MB), 3.1.0 (`7a9e52e`, 12.3 MB), 4.0.2 (`99955c7`, 13.1 MB); `duckyPad-profile-autoswitcher.zip` (27.5 MB) plus `duckyPad_Profile_Firefox.zip` (4 KB) (`5f0b895`); a whole PyInstaller output folder in `50d1969` (995 files, including a 2.3 MB `duckypad_config.exe` and 1.4 MB `_internal/base_library.zip`); `sample_profiles.zip` (0.23 MB, `4f769f2`). Sizes are from `git show --stat`. Removing them needs a history rewrite. Cause: `push.sh` runs `git add --all` and `.gitignore` does not exclude build outputs.

## 10. External URLs

| URL | Where |
|---|---|
| `github.com/duckyPad/duckyPad-Configurator/releases/latest` | `README.md:7`, `src/web_links.py:69` (was `src/shared.py:46`) |
| `dekunukem.github.io/duckyPad-Pro/doc/getting_started.html`, `duckyscript_info.html`, `linux_macos_notes.html`, `troubleshooting.html`, `store_links.html`, `README.html`, `fw_update.html` | `src/web_links.py` (was `src/shared.py`), `src/duckypad_config.py:365` |
| `dekunukem.github.io/duckyPad/firmware_updates_and_version_history.html` | `src/duckypad_config.py:363` |
| `github.com/duckyPad/duckyPad-profile-autoswitcher` | `src/web_links.py:74` (was `src/shared.py:49`) |
| `discord.gg/4sJCBx5` | `README.md`, `src/web_links.py:64` (was `src/shared.py:43`) |
| GitHub API (releases, firmware listings, DuckStack) | `src/check_update.py:5-7`, `resources/_pull_dsvm.py` |
| DPDS-Standard-Library raw file and README | `src/ds_stdlib.py:108,113` |
