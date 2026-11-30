# duckyPad Configurator: agent orientation

Fork `msetsma/duckyPad-Configurator` (git remote `fork`) of upstream `duckyPad/duckyPad-Configurator` (git remote `origin`, author dekuNukem). Push work to `fork`, never to `origin`. The owner uses a **duckyPad Pro** and wants to improve this codebase. Read `docs/README.md` first; it indexes the full audit.

## What this is

A single-process Python 3 / Tkinter app that edits macro profiles for duckyPad 2020 (15 keys, HID-only) and duckyPad Pro (20 keys, 2 encoders, expansion modules, USB mass storage). On Save it compiles every key's duckyScript to DSVM bytecode (`.dsb`), writes a timestamped backup tree to app data, MD5-diffs that tree against the device, and applies the differences (Pro: file copy to the mounted drive; 2020: HID file commands; local folder: file copy).

## Where things are

| Need | Go to |
|---|---|
| Module map, globals, import web | `docs/architecture.md` |
| SD layout, `config.txt` grammar, 68-slot key index, 2020 vs Pro mapping | `docs/data-model.md` |
| HID packets, opcodes, MSC reboot, SD dump | `docs/device-protocol.md` |
| duckyScript language, compiler pipeline, instruction set, `.dsb` format | `docs/duckyscript-compiler.md` |
| Launch / Connect / Save / backup / import-export flows | `docs/user-flows.md` |
| Run from source, deps, builds, versioning | `docs/build-and-release.md` |
| Known bugs (B1..B48) and safe refactor order | `docs/tech-debt.md` |

## Critical facts and gotchas

- `src/duckypad_config.py` (~2100 lines) builds the whole UI at import time. There is no `main()` and no threading. All I/O runs on the Tk thread.
- Modules are wired with `from x import *` chains through `shared.py`; dependencies are hidden. `hid_op` and `my_compare` import each other.
- `dsvm_*.py` files are vendored from `duckyPad/DuckStack` (`ds_compiler`) via `resources/_pull_dsvm.py`. Their constants (opcodes, `DS_VM_VERSION`, `MAX_BIN_SIZE`, memory map) must match the device firmware. Do not change bytecode output without a firmware-compat check.
- Save makes the device **equal** to the in-memory model. Anything the loader skipped is deleted on the device (see B3, B4, B6 in `docs/tech-debt.md`). Treat load/save changes as data-loss risk.
- Firmware compatibility window: `3.0.0`..`3.10.0` (`duckypad_config.py`).
- No tests exist. Before refactoring, add characterization tests (compiler output bytes, `config.txt` round-trip, sync-op planning). See the refactor order in `docs/tech-debt.md`.
- `pywin32` is needed on Windows but missing from `src/requirements.txt`.
- Running `dsvm_make_bytecode.py` as a CLI writes `pgmlst*` debug files into the working directory. Do not commit them.

## Running

From `src/` on Windows: `pip install -r requirements.txt pywin32`, then `python duckypad_config.py`. Details in `docs/build-and-release.md`.

## Keeping docs true

The docs cite `file:line` against commit `e8d5d58`. When you change code, update the matching doc section and any tech-debt entry you fix.
