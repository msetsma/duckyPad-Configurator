# Archive: history from docs/build-and-release.md

Moved out of [docs/build-and-release.md](../build-and-release.md) on 2026-12-03. History of finished work, not current guidance.

## §4 Build scripts: Windows note

-  (checked with `domain` in step L2: the built exe launched). The subpackages `adapters` (step L3), `service_layer` (step L4a) and `entrypoints.tk` (step L5a) are found the same way: at L5b a Windows build with the script's PyInstaller arguments (into a scratch folder) stayed up for 12 s with no traceback. After L6 the Windows and macOS builds both launched with no traceback (`frozen-build.yml` run 46934995364 on `cd97cde`).

- Old wording: `--noconsole` is commented out, so the console with debug prints stays.

## §4 Build scripts: Entry point note

- (step 7.10)

- Checked for step 7.10: the Windows build (the script's exact PyInstaller arguments into a scratch folder) stays up, prints no traceback, and its live process has `SSL_CERT_FILE` pointing at the bundled `_internal/certifi/cacert.pem`; its startup stdlib fetch succeeded. macOS is checked by the manual `frozen-build` workflow (§1).

## §5 Versioning: App version

- (at `e8d5d58` it was `'4.0.2'`, at line 204)

- Until step 2 the constant was still `'4.0.2'` (never bumped for 4.0.3 "Dark mode detect") and a leftover merge-conflict marker `<<<<<<< HEAD` from merge `4ba535e` sat in the docstring; both were fixed in B25, and

## §7 Updating the compiler: vendored compiler

History: until 2026-12-02 the six `dsvm_*.py` files were copied into `src/` by `resources/_pull_dsvm.py`, with no recorded revision; commits like `e19397b` "latest dsvm", `38bcf37` "updated to latest compiler" and `b584eb9` "latest vm" are such syncs. The startup line "NOTE TO MYSELF: Don't forget to include latest DSVM compiler! Copy and replace." was the reminder for that step and went with it.

## §8 Release process: step 5 (old wording)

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

Large binaries in history: Windows build zips 3.0.0 (`73b6b0e`, 12.3 MB), 3.1.0 (`7a9e52e`, 12.3 MB), 4.0.2 (`99955c7`, 13.1 MB); `duckyPad-profile-autoswitcher.zip` (27.5 MB) plus `duckyPad_Profile_Firefox.zip` (4 KB) (`5f0b895`); a whole PyInstaller output folder in `50d1969` (995 files, including a 2.3 MB `duckypad_config.exe` and 1.4 MB `_internal/base_library.zip`); `sample_profiles.zip` (0.23 MB, `4f769f2`). Sizes are from `git show --stat`. Removing them needs a history rewrite. Cause: `push.sh` runs `git add --all`, and `.gitignore` did not exclude build outputs. It does now (build-and-release.md §1).

## Inline history notes (sentence-level pass, 2026-12-03)

### Build, run and release (intro)

- ; line numbers appear only for history and are at `e8d5d58`

### 1. Repo layout (tooling view)

- History: at `e8d5d58` it was upstream's 15-line user README (download, docs, feedback), whose link `[duckyPad Macropads](duckypad.com)` at line 3 had no scheme, so GitHub treated it as a relative path; the fork's README links `https://duckypad.com`.
- (step 7.10)

### 2. Run from source on Windows

- (before the uv move CI also tested 3.12)
- That began as a 3.11 workaround (bug sweep, B56) and stays on 3.13, because `rmtree` drops `FileNotFoundError` before it calls `onexc` (B92, closed). (Current text keeps the reason and "(B92)".)
- The local interpreter used during this audit was 3.13.1.
- (PR #55)
- since step L1b
- (step 7.10)
- (step L5b)
- (step L1b; before it `shared.py` did so at its first import)
- since step 8.5
- 30 s until step 6
- Until step 8.5 both calls blocked startup on the main thread (at module import until step 7.10).
- (the 2020 check had none until step 2, B20)
- since step 8.4

### 3. Dependencies (`pyproject.toml`, unpinned there except `duckstack-compiler`, versions locked in `uv.lock`; `src/requirements.txt` mirrors them for pip; the dev group adds `pytest`, `pytest-xdist` and `packaging`)

- ; since step L1b). At `e8d5d58` `scan_md5.py` also star-imported it, unused; it no longer does.
- since the B41 fix
- (since step L1b; was `shared.py:3-4` at `e8d5d58`)
- ; removed from requirements in `2a06cdd`, restored with a platform marker in step 2 (B23)
- (step 6)

### 4. Builds

- (B91, fixed)
- , rewritten in step L0
- (before L0 it excluded every top-level `_*` name, which also missed nested `__pycache__`)

### 5. Versioning

- ; lines 208-211 of `duckypad_config.py` at `e8d5d58`

### 6. Update checks (`src/dpconfig/adapters/check_update.py`)

- (none before step 2, B20)
- (B44, fixed). History: at `e8d5d58` every check compared with `check_update.versiontuple` (lines 9-10), which strips `v` from both ends (`str.strip('v')`) and requires all-integer parts, so such a tag yielded "Unknown". `versiontuple` now lives in `version_order` (step L1d), and `version_key` builds on it.
- (step 8.5)
- step 6 (from "Timeouts (step 6, B20)"; B20 kept)

### 7. Updating the compiler

- , which the copies once vendored here lacked

### 8. Release process (manual)

- `check_update.version_key` before step L1d;
- on 2026-12-03

### 10. External URLs

- (`shared.py:46` at `e8d5d58`)
- (`shared.py` at `e8d5d58`)
- (`duckypad_config.py:363,365` at `e8d5d58`)
- (`shared.py:49` at `e8d5d58`)
- (`shared.py:43` at `e8d5d58`)
- (`ds_stdlib.py:108,113` at `e8d5d58`)
