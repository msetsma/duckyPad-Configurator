# Technical debt, bugs and refactor plan

Paths are under `src/`. "Confirmed" means an earlier reader reproduced it by running the compiler modules, or it is unambiguous from the code. "Plausible" means traced in code but not run. Firmware-dependent effects are UNCERTAIN. IDs (B1...) are stable labels for discussion.

Line citations are against commit `e8d5d58` unless a row says "now". Refactor steps S1-S3 on branch `refactor/extract-core` moved code without changing behaviour: every bug below is still present, is recorded in the characterization goldens under `tests/fixtures/`, and is tagged with its ID in a comment at its new location (`grep -rn "B<N>" src`). Rows whose code moved give the new location as "now ...".

## 1. Ranked findings

### Critical: wrong code on the device or data loss

| ID | Finding | Where | Status |
|---|---|---|---|
| B1 | **Nested WHILE breaks LBREAK/CONTINUE.** `ctx_dict['while_start_label'/'while_end_label']` are overwritten by an inner loop and never restored. A `LBREAK`/`CONTINUE` in the outer loop placed after an inner loop jumps to the inner loop's labels; one repro produced `JMP` to the inner `While_end` NOP right before it, an infinite loop. Re-verified: `VAR a = 0 / WHILE a < 3 / (inner WHILE b < 2 ... END_WHILE) / a = a + 1 / CONTINUE / END_WHILE` compiles the outer `CONTINUE` to `JMP 21`, the inner `While_start@4`, not the outer `While_start@2` (addr 7). | `dsvm_myast.py:135-146`; consumers `dsvm_make_bytecode.py:242-249` | Confirmed |
| B2 | **Import dict reused for press and release compile.** `compile_all_scripts` builds one `import_to_lineobj_dict` per key and passes it to both compiles. Each compile negates imported line numbers in place (`flip_import_line_number`), and the preprocessor splices the same `ds_line` objects, which `dsvm_ds2py.run_all` then mutates (lstrip, strips `VAR`, `replace_operators`, `_DSVM_DUMMY =` prefix). The second compile sees `i = 0` instead of `VAR i = 0` and fails with `Unknown symbol "i" in function "MEMSET()"`. Trigger: a key with both press and release scripts that use an imported function with locals. The live check shows "Code seems OK" because it builds a fresh dict (`duckypad_config.py:1876`). Re-verified with a stdlib-style `MEMSET` import: first compile succeeds, second raises exactly that `ValueError`. | `duckypad_config.py:895,903` (now `compile_service.py:79-89`); `dsvm_make_bytecode.py:572-587`; `dsvm_preprocessor.py:668-673,687-712` (splices and mutates the shared objects); `dsvm_ds2py.py:62-68,126-131` | Confirmed |
| B3 | **64th profile dropped on load, then deleted on save.** Save writes 1-based numbers 1..64; load skips `n >= 64`. The sync then sees the folder only on the device and emits `rmdir`. | `duck_objs.py:152`; `duckypad_config.py:929` (now `profile_store.py:162-166`) | Plausible (clear from code) |
| B4 | **Anything not loaded is deleted on save.** `read_config` abandons the file at the first bad line; `load_from_path` reads `key<N>.txt` only for keys with a `z<N>` line; profile folders not in `profile_info.txt` are ignored; `config.txt`/`profile_info.txt` were read with the locale encoding (that part is fixed as B54, `9b6ca72`: a UTF-8 non-ASCII name on Windows no longer drops the profile). The diff then makes the device equal to the reduced tree. | `duck_objs.py:52-97,107-112,161-178`; `my_compare.py:37-111` (now `sync_plan.py:120-205`) | Plausible |
| B5 | **Stale on-release bytecode.** `binary_array_on_release` is set only when the release script is non-empty and never reset. After clearing a release script, Save still writes the old `key<N>-release.dsb` (no `.txt`), so the device keeps running the deleted script. | `duckypad_config.py:900-906`, `~1007-1013` (now `compile_service.py:83-89`, `profile_store.py:217-236`) | Plausible |
| B6 | **Cancelled Connect saves in 2020 layout.** `connect_button_click` sets `device_type = unknown` and `connection_type = local_dir` before scanning. Cancelling leaves the old profiles loaded and Save enabled. Save then uses the 2020 mapping (anything not `dp24`), skipping Pro column 4, encoders and expansion keys, and the filesystem sync deletes those files from a still-mounted Pro drive. | `duckypad_config.py:545-546`, `868-871`, `950-951`, `975-976` (now `duckypad_config.py:580-581`, `key_layout.py:29-36`, `profile_store.py:181-182,245-247`) | Plausible |

### High

| ID | Finding | Where |
|---|---|---|
| B7 | Constant `%` crashes: `c_style_mod` uses `math.fmod`, `math` not imported (`dsvm_optimizer.py` imports only `ast`, `operator`, `dsvm_common *`; `dsvm_common` does not import `math`); `NameError` not in the caught exceptions (`ZeroDivisionError, OverflowError`). `VAR x = 7 % 3` raises `NameError: name 'math' is not defined`. | Fixed in step 2: `import math` added and `c_style_mod` raises `ZeroDivisionError` for a zero divisor (`math.fmod(a, 0)` raises `ValueError`), so constant `%` folds C-style (sign of the dividend) and `% 0` is left to the runtime; tests `tests/compiler/test_constant_modulo.py`. Send upstream to DuckStack (`ds_compiler`). Was `dsvm_optimizer.py:1-3,72-73,131` |
| B8 | Empty-block `pass` insertion shifts Python line numbers; `py_lnum_sf1` is assigned (line 129) before insertion (line 134), so later `lineno` values map to the wrong DS line or `None`. Labels `If_end@None` can collide, so jumps go to the wrong place; error highlighting is off after an empty block. Re-run: after an empty `IF` on DS line 2, IFs on DS lines 5 and 8 get labels `If_end@6` and `If_end@9`. | `dsvm_ds2py.py:28-56,128-134`; `dsvm_myast.py:120-121,136-137`; `dsvm_common.py:841-849` (Confirmed) |
| B9 | HID file writes ignore device replies; ERROR/BUSY still ends in "Done!", and `hid_dump` is then replaced by the backup, hiding the divergence. | `hid_op.py:97-139`; `hid_common.py:78-83`; `duckypad_config.py:1045-1046` (now `hid_op.py:105-164`, `sync_exec.py:60-71`, `duckypad_config.py:929-932`) |
| B10 | Sync is non-atomic and delete-first (changed files are deleted, then re-written). Interruption leaves files missing on the device. | `my_compare.py:61-63,75-111` (now `sync_plan.py:133,161-169`; executors `sync_exec.py`) |
| B11 | All I/O on the Tk thread; HID reads have no timeout; `root.update()` re-entrancy lets the user trigger Save/Connect/edits mid-operation (mutating `profile_list` while `save_everything` iterates it). Observed while testing the refactor branch (2026-11-30): the plugged-in duckyPad Pro, in normal (not MSC) mode, did not answer the HID info query (opcode 0, an all-zero 64-byte report) within 3 s on its usage-58 interface; cause unknown (firmware state, another program holding the interface, or Windows HID routing). The app's own scan would block forever on that read; `tests/device/test_hardware_readonly.py` reads with a 3 s timeout so it fails instead of hanging. | `hid_common.py:53,81`; `dp20_dumpsd.py:48,59,85`; `shared.py:184-188` (progress now via `progress_report` callback; `root.update()` still runs in the GUI's `show_device_progress` and `_show_save_status`) |

### Medium

| ID | Finding | Where |
|---|---|---|
| B12 | Duplicate (or case-only different) profile names from New/Duplicate/Import make Save fail on `os.mkdir`. Rename blocks exact duplicates only (case-sensitive `in` check). New checks `MAX_PROFILE_COUNT` (line 792); Duplicate and Import skip the 64 limit. | `duckypad_config.py:792,807,841,860,942,1937` (`os.mkdir` now `profile_store.py:253-258`) |
| B13 | 2020 mode still shows and lets you edit column 4 (portrait placement always places all `MECH_OBSW_COUNT` = 20 keys) and expansion channels (frame always placed); they are silently not saved because `dp24_to_dp20_lookup_1idx` has no entry for them. The rotary-encoder frame, by contrast, is hidden in 2020 mode via `hide_relf`. | `duckypad_config.py:865,950,975`, `1405-1413`, `1562-1565`, `2066-2067` |
| B14 | `state.sps` delete for files *added* to an existing profile targets the backup folder on MSC, so the device's stale `state.sps` survives when the only change is new files. HID path is correct. | `my_compare.py:84-92,168-180` (now `sync_plan.py:207-223`) |
| B15 | `user_header.txt` not force-fetched in the 2020 dump (3-tuple, only `item[1]` read). If missing from the mirror, the next save could delete it from the device. | `dp20_dumpsd.py:125-128` (effect UNCERTAIN) |
| B16 | Missing `user_header.txt` keeps the previous folder's header in memory; it is then written into the new target. | `duckypad_config.py:393-400` (now `profile_store.py:108-116`, `duckypad_config.py:458-460`) |
| B17 | Windows: scan exception (`None`) produces no message; Connect does nothing. | `duckypad_config.py:548-558`; `hid_common.py:62-71` |
| B18 | `save_click` ignores the drive path returned after re-entering MSC mode; with `local_dir` and `info_dict=None` it raises `TypeError`. | `duckypad_config.py:1035-1036` |
| B19 | Windows "eject" is `time.sleep(1)`; macOS/Linux use `os.system` with unquoted paths (`diskutil unmountDisk force {vol_str}`, `umount -l {vol_str}`), so a mount path with spaces breaks and shell metacharacters in it are interpreted. The path is the psutil mountpoint found by `get_duckypad_drive` (`DUCKYPAD_MS_MOUNTPOINT` is only the substring used to find it), so injection needs a crafted volume/mount name; exploitability UNCERTAIN. | `hid_op.py:65-72`; `duckypad_config.py:442-448,1041` |
| B20 | Startup blocks on network: stdlib fetch (`requests.get`, 30 s timeout, only when the cached copy is older than `STDLIB_CHECK_INTERVAL_HOURS`) and app update check (2 s). The 2020 firmware check (runs on Connect via `print_fw_update_label`, not at startup) has no timeout. | `duckypad_config.py:254,369,1904`; `ds_stdlib.py:140-146`; `check_update.py:19,49` |
| B21 | Compile errors are flattened to "Compile failed" on Save (no line or message). | `duckypad_config.py:897-914` (now `compile_service.py:64-67`) |
| B22 | File handles for `profile_info.txt` and `config.txt` opened without `with`; leak on exception (Windows file locks). | `duckypad_config.py:927-930,945-1016` (now `profile_store.py:162-166,253-265`). Resolved in S2 (`90f20a1`): both files are now written inside `with` blocks, so no handle leaks on an exception; the written bytes are unchanged |
| B23 | `pywin32` missing from `requirements.txt` although `hid_op.py` imports `win32api` on Windows. | `requirements.txt`; `hid_op.py:11-12` |
| B24 | Constant folding uses Python big integers and folds signedness-sensitive ops; does not match 32-bit VM semantics; `2 ** huge` can stall the UI. | `dsvm_optimizer.py:118-207` |

### Low

| ID | Finding | Where |
|---|---|---|
| B25 | `THIS_VERSION_NUMBER = '4.0.2'` vs changelog 4.0.3; merge marker `<<<<<<< HEAD` in docstring. The three build scripts scrape this line, so release artifacts are named 4.0.2. | `duckypad_config.py:196` (marker), `199-201` (4.0.3 entry), `204` (constant) |
| B26 | Key `index` 0-based after load, 1-based after edit/save. | `duck_objs.py:50`; `duckypad_config.py:884,1488` |
| B27 | `% 0xff` instead of `& 0xff` in key operand. | `dsvm_make_bytecode.py:199` |
| B28 | `make_dsb_no_exception` can report the previous compile's error line (global context set only after preprocessing succeeds). | `dsvm_make_bytecode.py:598,658` |
| B29 | REPEAT appends the same `ds_line` object N times; later per-line mutation hits all copies. | `dsvm_preprocessor.py:765-767` |
| B30 | DEFINE values cannot contain `//` (e.g. URLs). | `dsvm_preprocessor.py:70,697-700` |
| B31 | Command arguments split on single spaces (`DELAY 10 + 5` fails). | `dsvm_ds2py.py:11-17` |
| B32 | GUI blames `USE_UH` for any negative-line error, including stdlib errors. | `duckypad_config.py:1886-1889` |
| B33 | Fallback stdlib `ABS` uses undefined `_UNSIGNED_MATH`. | `ds_stdlib.py:28` |
| B34 | Legacy loader: directory named exactly `profile` raises `IndexError`. | `duck_objs.py:182` |
| B35 | Mutable default args in `dp_global_settings`. | `duck_objs.py:205` |
| B36 | Typo `dirs_to_add` (should be `dirs_to_create`), so subdirectory `dirs_to_create` is not cleared: a nested folder inside a profile gets an `mkdir` op but its files are never copied. | `my_compare.py:136`, `103-109` (now `sync_plan.py:182-191`) |
| B37 | `is_expansion_button` upper bound 68 (last slot 67); stale docstring "36 to 65". | `shared.py:84-104` |
| B38 | Size check `>` in compiler vs `>=` in GUI. | `dsvm_make_bytecode.py:568`; `duckypad_config.py:906` |
| B39 | Zip-slip check is a string prefix (`temp_dirX` passes); mitigated by `ZipFile.extract`. Comment says 50 MB, value is 10 MB. | `shared.py:224-231` |
| B40 | Profile remove has no confirmation; no undo; no unsaved-changes prompt on close. | `duckypad_config.py:818` |
| B41 | Dark mode: several labels hard-code `fg='black'`; theme detected once; `SystemButtonFace` on macOS UNCERTAIN. | `duckypad_config.py:371-377,1188,1907-1913` |
| B42 | `DUCKYPAD_UI_SCALE` applied unevenly: landscape key positions are scaled but their size (`ROTATED_BUTTON_WIDTH_HEIGHT = 53`) is not; expansion buttons use unscaled `CH_BUTTON_WIDTH = 85` and `height=25`. | `duckypad_config.py:1567-1596,2037-2044,2110` |
| B43 | Export appends selected profiles before the folder dialog, so cancelling and pressing Select again exports duplicates; export re-points every `profile.path` into `temp_dir` (via `save_everything` -> `validate_data_objs`). | `duckypad_config.py:1974-1984`, `876` |
| B44 | `versiontuple` cannot parse pre-release tags. | `check_update.py:9-10` |
| B45 | Volume label `DP{model}_{hid_msg[9]:02X}{hid_msg[10]:02X}` uses only the low 16 bits of the big-endian serial in `hid_msg[7:11]`. | `duckypad_config.py:446`; `hid_common.py:39` |
| B46 | Unconditional debug `print()` everywhere, including in every live syntax check (polled every 500 ms by `repeat_func`; recompiles only when the script text changed, `duckypad_config.py:1873,2127-2131`). | `dsvm_myast.py:82,112`; `dsvm_make_bytecode.py:455-459,634`; `dsvm_preprocessor.py:721`; `shared.py:12` |
| B47 | HID file paths are built with `os.path.join`; on Windows, files in new profile folders get `source_path = profile_x\keyN.txt`, so the device receives `/profile_x\keyN.txt` (only leading slashes are stripped). Firmware handling of `\` is UNCERTAIN. | `hid_op.py:74-80`; `my_compare.py:127` (now `hid_op.py:82-88`, `sync_plan.py:79-81,177`) |

### Added in the completeness pass

Severity is given per row because these were found after the ranked tables were written.

| ID | Severity | Finding | Where | Status |
|---|---|---|---|---|
| B48 | Medium | **Phantom on-release script.** Clicking "On Release" for a key with no release script stores `"\n"` in `script_on_release`, because the programmatic clear/insert fires `<<Modified>>` and the handler copies `get(1.0, END)`. Save treats `"\n"` as non-empty (`len(x.lstrip(" \t")) > 0`), writes `key<N>-release.txt` and a 4-byte `key<N>-release.dsb` (`ff 02 00 0b`), while the UI label still shows no release script (`len > 1`). Combined with B5, the file can never be removed again from the UI. Any clicked key also has its script normalised (leading whitespace of line 1 stripped, trailing newlines collapsed to one). Firmware effect UNCERTAIN. Fix: strip whitespace/newlines before the emptiness test and reset `binary_array_on_release` | `duckypad_config.py:900,988,1104,1809,1813-1817,1844-1854`; detail in [user-flows.md §4.1](user-flows.md) | Confirmed (Tk event behaviour and compile output checked) |
| B49 | Low | `dump_sd` keeps `current_dir = None` until the first `NEW_DIR` record. A `FILE_CONTENT` record before any `NEW_DIR` makes `save_to_file` call `None.lstrip` (`AttributeError`); a `FILE_MD5` miss is queued as `(None, name)` and read as `/None/<name>`. Depends on firmware walk order (UNCERTAIN) | `dp20_dumpsd.py:23-31,70,102-123,131` | Plausible |
| B50 | Low | The serializer writes `x<N>` (label line 2) for a 2020 target too, although the 2020 hint says "7 Letters/1 Line". Whether 2020 firmware ignores `x` lines is UNCERTAIN | `duckypad_config.py:953-954,1663` | Plausible |
| B51 | Low | User-header DEFINEs leak into every script that uses `USE_UH`, and a key script that DEFINEs the same name with a different value fails with "already defined", reported as "Errors in USE_UH" because the re-inserted DEFINE line carries an import (negative) line number | `dsvm_preprocessor.py:82-83,806-821`; `duckypad_config.py:1886-1889` | Plausible |
| B52 | Low | `DUCKYPAD_UI_SCALE` does not scale fonts (`font=(None, 13)` for key labels, size 10 monospace for editors), so large scales leave small text in large widgets | `duckypad_config.py:267,1550,1598` | Plausible |

### Added during the refactor (branch `refactor/extract-core`)

| ID | Severity | Finding | Where | Status |
|---|---|---|---|---|
| B53 | High | **A user header or stdlib that fails preprocessing breaks every compile.** `preprocess_import_str_dict` reads `rdict['define_dict']` before it checks `rdict['is_success']`, but `run_all` only sets `define_dict` on success. Any `USE_UH` header (or stdlib) with a preprocessor error (for example a lone `IF 1`) therefore raises `KeyError: 'define_dict'`, and the intended fallback (keep the raw lines and let the key compile report the error) never runs. Because the import dict is built for every compile, whether or not the script uses `USE_UH`/`USE_STDLIB`, every live syntax check (`check_syntax`, from the 500 ms timer) and every Save raises; the traceback goes to the console and Save shows no dialog. Vendored compiler code, so the fix belongs upstream in DuckStack too. Captured in `tests/compiler/test_compiler_save_path.py::test_broken_header_crashes_import_dict_build` | `dsvm_preprocessor.py:803,806-822` (vendored); callers `compile_service.build_import_dict` (`compile_service.py:41-47`), `duckypad_config.py:1762` | Confirmed (test) |
| B54 | High | **Inconsistent encodings and newlines between profile files; locale-dependent reads.** `profile_info.txt` and `user_header.txt` were written with the locale encoding and the platform newline (cp1252 and CRLF on Windows, UTF-8 and LF elsewhere), while `config.txt` and `key<N>.txt` were UTF-8 with LF; `config.txt`, `profile_info.txt` and `user_header.txt` were read with the locale encoding. On Windows a UTF-8 file with non-ASCII text (a card written on macOS/Linux, or a UTF-8 `config.txt` from any OS) was mis-decoded: a non-ASCII profile name in `profile_info.txt` no longer matched its `profile_<name>` folder, so the profile was dropped on load and deleted from the device on the next Save (the encoding part of B4); key names and the header came back as mojibake, and a header character outside cp1252 made Save fail. The stdlib cache had the same split (`ensure_dpds_stdlib` wrote with the locale encoding, the download kept the platform newline, so a CRLF download read back with blank lines on Windows). **Fixed** in `9b6ca72`: new Tk-free module `text_io`. Every text file the app writes (`profile_info.txt`, `user_header.txt`, `config.txt`, `key<N>[-release].txt`, the stdlib cache) is UTF-8 with LF on every OS, so saved bytes no longer depend on the platform. Every profile file is read as UTF-8 with universal newlines; a file that is not valid UTF-8 is re-read with the codec older Windows builds wrote with (`locale.getpreferredencoding(False)`, or cp1252 when that is UTF-8), so cards saved by older builds, CRLF included, still load. Key scripts get the same fallback (they used to load as empty on a decode error). The stdlib cache is still read as strict UTF-8 (it was never written in a non-UTF-8 encoding with non-ASCII text). Tests: `tests/profile/test_text_encoding.py`; every load/save golden is now checked under a UTF-8, a cp1252 and the native locale | `text_io.py`; `duck_objs.py:40-42,54-56,143-146`; `profile_store.py:108-112,162-171,210-213,261`; `ds_stdlib.py:69-70,160-161` | Fixed (`9b6ca72`) |

## 2. Structural debt

- **God module.** `duckypad_config.py` was 2142 lines mixing widget construction (at import time), global state, business logic (compile, serialize), device orchestration and network. Partly resolved in S2 (`90f20a1`): compile, load/save, key-slot mapping and zip import/export moved to `compile_service`, `profile_store`, `key_layout` and `profile_transfer`; it is now 2010 lines of UI, globals and glue. Still builds the UI at import time, so it is still not importable; its save/import/export glue is tested by lifting it out with `ast` (`tests/profile/gui_glue_extract.py`, `3e87d66`).
- **Globals.** See [architecture.md §4](architecture.md). The compiler has module-global state too (`global_context_dict`, `print_asm`, `already_imported_header_set`).
- **UI coupled into lower layers.** Resolved for compile and serialize in S2 (`90f20a1`: Tk-free `compile_service` / `profile_store` raise `domain_errors` instead of calling `messagebox`) and for the device and sync layer in S3 (`65b1af0`, `5d5afc3`: `dump_sd` and the sync take an optional progress callback instead of the Tk root and `StringVar`; see [architecture.md](architecture.md) §2). Still open: `is_dp_fw_valid` (in the GUI) calls `messagebox`, and `shared.open_url_safe` imports `tkinter.messagebox`.
- **Star imports without `__all__`**: resolved for the app modules in S1 (`7082544`: explicit imports; the `hid_op` <-> `my_compare` cycle is broken via `file_sync.py`; `resources/dumpsd_standalone.py` fixed in `1de2028`). `my_compare` itself was replaced by `sync_plan` + `sync_exec` in S3 (`65b1af0`). Every new module defines `__all__`. Still open: the vendored `dsvm_*` files keep their star imports, and the legacy modules (`shared`, `duck_objs`, `hid_common`, `hid_op`, ...) still lack `__all__`.
- **Duplication.** HID buffer sizes defined twice (resolved in S1, `7082544`: `hid_common` only); 2020 <-> Pro key tables now live once, in `key_layout` (S2, `90f20a1`); 64-byte buffers hand-built in `dp20_dumpsd.py` despite `get_empty_pc_to_duckypad_buf`; RTC opcode `0x1A` magic number; six hand-copied encoder label blocks and 20 hand-written landscape `.place` calls (`duckypad_config.py:1574-1650`); `EXPCH5_label` reused for CH6-CH8 (2100-2107); triplicated block checks in the preprocessor; version scraping copied into three build scripts; near-identical firmware check functions.
- **Dead code.** `resources/_scrap.py`; `if_skip_table`/`if_take_table` in the preprocessor; `fun_info`; duplicate `kw_SWCOLOR`; `DSVM_VERSION`; commented-out test calls in several modules.
- **Vendored compiler.** `dsvm_*.py` come from DuckStack (`resources/_pull_dsvm.py` downloads `duckyPad/DuckStack` `ds_compiler/*.py` from `master`) with no recorded revision; fixes here diverge from upstream (see [build-and-release.md §7](build-and-release.md)).
- **Tooling.** Tests and CI resolved in `fe4a1bf` (characterization suites under `tests/`, see [tests/README.md](../tests/README.md); GitHub Actions on Windows, macOS and Linux with Python 3.12 and 3.13; pytest config in `pyproject.toml`; dev deps in `src/requirements-dev.txt`). Still open: no pinned deps, no `python_requires`, no lint config in the repo, `.gitignore` too thin, release zips in git history.

## 3. Test gap

Resolved in `fe4a1bf` and extended through S1-S3: a characterization suite (about 1080 tests) now covers every target below, plus the GUI save/import/export glue. See [tests/README.md](../tests/README.md). The table is kept as the map of what each suite protects:

| Target | Kind | Protects against |
|---|---|---|
| `dsvm_make_bytecode.make_dsb_with_exception` | Golden files: script -> `.dsb` hex, plus expected error messages/lines | B1, B2, B7, B8, B27-B31; safe compiler refactors and DuckStack re-pulls |
| `dsvm_preprocessor.run_all` | Table tests per keyword and error | Preprocessor regressions |
| `duck_objs` loaders | Fixture SD trees: 64 profiles, non-ASCII, orphan key files, malformed lines, legacy layout | B3, B4, B34 |
| Serializer (`save_everything` body once extracted) | Round trip `load(save(x)) == x`, for both models | B5, B12, B13, B26 |
| `sync_plan.get_file_sync_ops` (was `my_compare`) | Temp-dir fixtures asserting exact op lists | B10, B14, B36 |
| `hid_op`, `sync_exec`, `dp20_dumpsd` with a fake HID device | Framing (64 bytes, 60-byte chunks, path <= 55), reply handling, path separators | B9, B15, B47 |
| `check_update.versiontuple`, `profile_store.clean_input` (extracted in S2), `shared.unzip_to_own_directory` | Unit | B39, B44 |

Golden output was recorded from the unmodified code **before** any change (characterization tests) and must not be regenerated for a refactor. Note that `ds_stdlib` imports `requests` at module top and `shared` imports `certifi` and `platformdirs`; the device modules import `hid`, so a test environment needs the runtime deps (`pip install -r src/requirements-dev.txt`).

## 4. Refactor seams and safe order

```mermaid
graph LR
    A["1. Characterization tests<br/>compiler golden files,<br/>load/save round trip, sync op lists"] --> B["2. Quick isolated fixes<br/>behind tests"]
    B --> C["3. Compiler purity<br/>no module globals, copy imports per compile,<br/>loop-label stack, unique labels, logging"]
    C --> D["4. Domain model + codec<br/>frozen dataclasses, config.txt parser/writer,<br/>one key-index mapping module"]
    D --> E["5. Device layer<br/>HidTransport with timeouts and status checks,<br/>pure SyncPlanner, MSC/HID executors"]
    E --> F["6. Services<br/>update checker, stdlib repo, compile service,<br/>no network at import"]
    F --> G["7. UI split<br/>AppState object, main(), frames per region,<br/>generated key grids"]
    G --> H["8. Background worker<br/>dump/sync/compile off the Tk thread,<br/>disable controls during operations"]
```

| Step | Seam | What changes | Why it is safe at this point |
|---|---|---|---|
| 1 | Characterization | Record `.dsb` output for a script corpus (`src/sample_*` is gitignored and may exist locally); record load->save trees and sync op lists for fixture trees. **Done** in `fe4a1bf` | Locks current behaviour, including bugs, before anything moves |
| 2 | Quick fixes | `import math` in `dsvm_optimizer.py` (B7, done); `>` instead of `>=` at `duck_objs.py:152`; reset `binary_array_on_release = None` when the release script is empty, and treat a whitespace/newline-only script as empty (B48); fresh import dict per compile in `compile_all_scripts`; add `pywin32` to requirements; remove merge marker and fix version; timeout on the 2020 firmware check; handle `None` on Windows in Connect; save/restore the while labels in `dsvm_myast.py`; check `is_success` before reading `define_dict` in `preprocess_import_str_dict` (B53) | Each is local and covered by step 1 (compiler fixes should also be sent upstream to DuckStack) |
| 3 | Compiler purity | Pass context explicitly; deep-copy imports inside `make_dsb_with_exception`; label by counter instead of line number; fix `pass` line mapping; gate prints behind `logging` | Compiler is already UI-free; golden tests guard output byte for byte |
| 4 | Model + codec | Extract the `config.txt`/`profile_info.txt` reader and writer from `duck_objs.read_config` and `duckypad_config.py:917-1022` into a Tk-free module; one module owns the 2020<->Pro tables (`duckypad_config.py:865-866`) with a single index convention; explicit encodings (S2 `90f20a1` did the writer and the tables: `profile_store`, `key_layout`; the reader is still `duck_objs.read_config`, indices still mix 0- and 1-based, encodings unchanged) | Round-trip tests from step 1 |
| 5 | Device layer | One frame builder with read timeout and reply-status checks; protocol ops as functions; pure planner (two trees -> ops; writes before deletes; correct `state.sps` targets) and separate executors; break the `hid_op`/`my_compare` cycle; progress via callback instead of Tk objects (S1 `7082544` broke the cycle; S3 `65b1af0` did the rest of the structural part: `sync_plan` planner, `sync_exec` executors, `progress_report` callback; the behaviour fixes are still open) | Planner is pure and testable; executors can use a fake transport |
| 6 | Services | Update checker and stdlib repository with injectable HTTP client and timeouts; compile service that builds imports once and correctly (S2 `90f20a1` added `compile_service`, still with B2 and B53 carried over) | Removes import-time network calls |
| 7 | UI split | `AppState` replaces globals; `main()`; frames: Dashboard, Profiles, KeyGrid (portrait/landscape/RE/expansion from tables), KeyConfig, ScriptEditor, HeaderEditor, dialogs; hide 2020-unsupported slots | Logic already moved out, so the UI becomes thin |
| 8 | Concurrency | Worker thread for dump/sync/compile-all with `root.after` polling; disable controls during operations | Removes `root.update()` re-entrancy and freezes |

Data-safety guardrails to add early (any step): refuse to sync if the loader reported dropped items; confirm before deleting profiles on the device; back up the device's current tree (not only the new one) before a sync.
