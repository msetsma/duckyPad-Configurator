# Tests

Characterization tests: they lock the app's **current** behaviour byte for byte, known bugs included, so the code can be refactored safely. A failing test means behaviour changed. They do not say the behaviour is right; the bugs they record are listed in [`docs/tech-debt.md`](../docs/tech-debt.md) and tagged with their IDs (B1..B53) in the tests and at their location in `src/`.

## Running

From the repo root, with the repo venv (`.venv/Scripts/python` on Windows, `.venv/bin/python` elsewhere):

```sh
pip install -r src/requirements-dev.txt   # plus: pip install pywin32 (Windows)
python -m pytest -q -p no:cacheprovider
```

`pyproject.toml` holds the pytest config: `testpaths = tests`, `pythonpath = src, tests` (so tests import app modules by their plain names), and `--strict-markers`. `tests/conftest.py` points `HOME`, `APPDATA`, `XDG_DATA_HOME` and the other home variables at a throwaway folder before any app module is imported, so no test reads or writes your real backups, `hid_dump` or stdlib cache. No test needs a display or a device by default. CI (`.github/workflows/tests.yml`) runs the suite on Windows, macOS and Linux with Python 3.12 and 3.13.

## Suites

| Folder | What it locks | How |
|---|---|---|
| `compiler/` | duckyScript -> `.dsb` bytes for 159 scripts, error messages and lines, compiler ABI tables (opcodes, key names, memory map, reserved vars), the Save compile path (`compile_service`), the live-check and header-editor call sequences, size limits | `compiler_harness.py` drives the compiler the way the GUI does; `compiler_goldens.py` compares with JSON goldens |
| `profile/` | Profile load from fixture SD trees, `config.txt` / `profile_info.txt` save output, load -> save round trips, zip import/export, the GUI's save/import/export glue | Real `profile_store` / `compile_service` / `profile_transfer` (`profile_services.py`) checked against goldens **and** against `legacy_oracle.py`; `gui_glue_extract.py` lifts the GUI glue out of `src/duckypad_config.py` with `ast` and runs it with Tk stubs |
| `sync/` | Sync op plans for pairs of trees, the trees after an MSC/local sync, HID sync transcripts | `sync_plan`, `sync_exec`, `file_sync` on temp-dir trees; `sync_helpers.py` serializes ops and trees |
| `device/` | HID enumeration, info query, RTC sync, reset/MSC reboot, file ops packet by packet, 2020 SD dump, MD5 cache, drive find/eject per OS | `fake_hid.py` replaces `hid.enumerate` / `hid.device` with an in-memory bus and a scripted firmware (firmware replies are modelled; UNCERTAIN choices are noted in the code) |
| `services/` | Update checks, stdlib ensure/fetch/load, `shared` helpers and URL openers, `dp_global_settings` | `fakes.py` records calls to `urlopen` / `requests.get`; nothing touches the network |
| `test_smoke.py` | The legacy and S3 device/sync modules import cleanly in the sandbox, and app data is sandboxed | The S2 service modules are imported by the `profile/` and `compiler/` suites |

## Goldens

Expected output lives under `tests/fixtures/<suite>/` as JSON (sorted keys, LF line endings, so it is byte-identical on every platform), plus input fixtures such as SD trees (`fixtures/profile/trees/`) and scripts (`fixtures/compiler/scripts/`).

`DUCKYPAD_REGEN_GOLDENS=1` makes the golden helpers rewrite the files instead of asserting. Rules:

- **Never regenerate for a refactor.** If a refactor changes a golden, the refactor changed behaviour: fix the code, not the golden.
- Regenerate only for a **deliberate, documented behaviour change**: a bug fix listed in `docs/tech-debt.md` (mark it fixed there), or a new test. Run the regeneration on the changed code, then review every changed golden in the diff; each change must be explained by that fix. Commit the goldens with the fix.
- A missing golden fails the test with a hint to regenerate; that is how new tests record their first expected output.

## The legacy oracle

`profile/legacy_oracle.py` is a faithful copy of the GUI's original profile load/save/import/export code (from `src/duckypad_config.py` at commit `63a9fb0`, before refactor step S2), minus Tk. Its docstring lists every function with its original line range and the few adaptations made (globals become parameters, dialogs become exceptions with the same text, status updates dropped), none of which changes the bytes written. It is the reference implementation: the fidelity and scenario tests run the real services and the GUI glue side by side with the oracle and require identical files, models and messages. Do not "fix" or refactor the oracle: it records the original behaviour. When a deliberate bug fix changes behaviour, keep the oracle as it is and make the affected comparison expect the documented difference.

## Hardware and local-only tests

- **Hardware** (`@pytest.mark.hardware`, `device/test_hardware_readonly.py`): needs a real duckyPad plugged in and runs only with `DUCKYPAD_HW_TESTS=1`. It sends only enumeration and the info query (opcode 0) and reads with a 3 s timeout, so a silent device fails instead of hanging (B11). It must stay read-only: no reset, RTC, file, dump or mass-storage command.
- **Real corpus** (`compiler/test_compiler_real_corpus.py`): set `DUCKYPAD_REAL_CORPUS` to a profile tree written by the app (a device drive, a local folder or one backup folder) to check that recompiling every `key<N>.txt` reproduces its `.dsb`. Set `DUCKYPAD_REAL_STDLIB` to a cached `dpds_stdlib_<time>.txt` if the scripts use `USE_STDLIB`. The corpus is private user data: it is read in place, never copied, and never committed. CI never sets it.

## GUI

`src/duckypad_config.py` builds the UI and enters `mainloop` at import time, so no test imports it. Its logic lives in Tk-free modules that the suites import directly; only its thin glue is tested, via `profile/gui_glue_extract.py`. After changing the GUI, check by hand: `python -m py_compile src/duckypad_config.py`, then launch it and look for a traceback. Do not press Connect or Save with a real device plugged in unless that is what you are testing.
