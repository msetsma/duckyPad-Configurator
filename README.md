# duckyPad Configurator

[![tests](https://github.com/msetsma/duckyPad-Configurator/actions/workflows/tests.yml/badge.svg)](https://github.com/msetsma/duckyPad-Configurator/actions/workflows/tests.yml)

The desktop app that configures [duckyPad](https://duckypad.com) macropads: the original **duckyPad (2020)** and the **duckyPad Pro**. It edits macro profiles, compiles each key's duckyScript to bytecode, and writes the result to the device.

> [!NOTE]
> This is a fork of [duckyPad/duckyPad-Configurator](https://github.com/duckyPad/duckyPad-Configurator) by dekuNukem. The fork is a **code-quality refactor**: it keeps every feature and platform, adds a large test suite and fixes listed bugs. To download the official app, use the [upstream releases](https://github.com/duckyPad/duckyPad-Configurator/releases/latest).

![duckyPad Pro profile loaded in the Configurator, landscape layout](docs/images/pro_loaded.png)

<details>
<summary>More screenshots</summary>

**duckyPad Pro, portrait layout (Rotate off)**

![duckyPad Pro profile in portrait layout](docs/images/pro_rotated.png)

**duckyPad (2020)**: 15 keys, no rotary encoders

![duckyPad 2020 profile loaded in the Configurator](docs/images/dp20_loaded.png)

</details>

## What the app does

- **Profiles**: create, duplicate, rename, reorder, import and export (zip) profiles.
- **Keys**: name, colour and duckyScript for every key, on press and on release; drag a key to move it.
- **Pro extras**: two rotary encoders, up to four expansion modules, landscape or portrait layout.
- **duckyScript**: live syntax check, a shared user header and the duckyScript stdlib.
- **Save**: compiles every key to DSVM bytecode (`.dsb`), writes a timestamped backup, then copies only the changed files to the device. A Pro is reached over USB mass storage, a 2020 over USB HID. A local folder works too.
- **Platforms**: Windows, macOS and Linux from source; PyInstaller builds for Windows and macOS.

## The refactor

The upstream app works, but most of it lives in one large Tkinter file that builds the whole UI at import time, keeps its state in module globals and has no tests. A Save makes the device equal to the in-memory model, so a bug on the load or save path can delete data on the device.

The goals of this fork, in order:

1. **Keep every feature working.** duckyPad 2020 and Pro, local-folder mode, backups, import/export, user header, stdlib, encoders, expansion modules and update checks.
2. **Keep every platform.** Windows, macOS and Linux, including the Windows and macOS PyInstaller builds.
3. **Improve code quality and fix bugs first.** New features come only after that.

### How

- **Audit first.** [`docs/`](docs/README.md) documents how the app works today: architecture, SD card data model, device protocol, the duckyScript compiler and the user flows. [`docs/tech-debt.md`](docs/tech-debt.md) ranks the known bugs and risks (B1..B114).
- **Lock behaviour with tests.** A characterization suite of about 2,700 tests locks the current behaviour byte for byte, known bugs included: compiler output, load/save round trips, sync plans, dialogs and the UI's widget tree on each OS. CI runs it on Windows, macOS and Linux with Python 3.13.
- **Small steps.** Each step (or, for the larger steps, each slice of one) lands as a reviewed PR that keeps the suite green without changing a golden file. A bug is fixed only on purpose, with a test and a `docs/tech-debt.md` entry.

### Roadmap

```mermaid
graph LR
    S1["1. Characterization tests"]:::done --> S2["2. Quick fixes"]:::done
    S2 --> S3["3. Compiler purity"]:::done
    S3 --> S4["4. Model + codec"]:::done
    S4 --> S5["5. Device layer"]:::done
    S5 --> S6["6. Services"]:::done
    S6 --> S7["7. UI split"]:::done
    S7 --> SL["L. Layered package"]:::wip
    SL --> S8["8. Background worker"]
    classDef done fill:#2e7d32,color:#fff
    classDef wip fill:#f9a825,color:#000
```

| Step | What it does | Status |
|---|---|---|
| 1. Characterization tests | Golden files for the compiler, load/save trees and sync plans | Done |
| 2. Quick fixes | Isolated bug fixes behind tests (B1, B2, B3, B5, B7, B17, B23, ...) | Done |
| 3. Compiler purity | No module globals in the compiler, unique labels, logging | Done |
| 4. Model + codec | `config.txt` / `profile_info.txt` grammar in a Tk-free module; one 2020 <-> Pro key table | Done |
| 5. Device layer | HID frames with timeouts and reply checks; a pure sync planner with separate MSC/HID executors | Done |
| 6. Services | Update check and stdlib fetch with injectable HTTP and timeouts | Done |
| 7. UI split | `AppState` replaces the globals; Connect and Save move to Tk-free flows; then frames and a real `main()` ([plan](docs/step7-ui-split-plan.md)) | Done through 7.11; 7.12 in part (B12 rest and B69 done; B41, B42 with B52, B43, the rest of B46 and B67 stay open as bugs) |
| L. Layered package | Move `src/` into a `dpconfig` package of domain, adapters, service layer and entrypoints ([plan](docs/step-l-layered-layout-plan.md)) | Done (L0 to L6) |
| 8. Concurrency | One operation at a time with the input locked (8.1), repaints during the compile (8.2), a worker for the dump, load, backup and sync (8.3) and for the rest of the device I/O and the firmware check (8.4), then the startup network calls off the Tk thread (8.5) ([plan](docs/step8-concurrency-plan.md)) | 8.1 to 8.5 done |

Data-safety work done along the way: Save never deletes what the load skipped, asks before it deletes profiles on the device, and copies the device's current files to a backup before each sync.

Feature ideas (F1..F6: duckyScript editor tooling, a modern UI with full dark mode, host-to-pad HID control, an MCP server, git-backed profiles, running without root) wait until the refactor is done. See [`docs/tech-debt.md` §5](docs/tech-debt.md#5-deferred-features-after-the-codebase-is-in-good-shape).

## Run from source

Python 3.13. With [uv](https://docs.astral.sh/uv/), from the repo root:

```sh
uv sync
cd src
uv run python duckypad_config.py
```

Without uv: `pip install -r src/requirements.txt` into a Python 3.13 environment, then `python duckypad_config.py` from `src/`.

On Linux, HID access needs root (or a udev rule). The macOS build runs with `sudo` and needs extra permissions. Builds and release details: [`docs/build-and-release.md`](docs/build-and-release.md).

## Tests

```sh
uv sync
uv run python -m pytest
```

Goldens, UI snapshots, hardware tests and the regeneration rules: [`tests/README.md`](tests/README.md).

## Documentation

| Doc | What it covers |
|---|---|
| [architecture.md](docs/architecture.md) | Module map, dependencies, runtime model, state |
| [data-model.md](docs/data-model.md) | SD card layout, `config.txt` grammar, key slots, 2020 vs Pro mapping |
| [device-protocol.md](docs/device-protocol.md) | USB HID packets and opcodes, mass-storage mode, SD dump |
| [duckyscript-compiler.md](docs/duckyscript-compiler.md) | duckyScript language, compiler pipeline, instruction set, `.dsb` format |
| [user-flows.md](docs/user-flows.md) | Launch, Connect, Save, backups, import/export |
| [build-and-release.md](docs/build-and-release.md) | Running from source, dependencies, builds, versioning |
| [tech-debt.md](docs/tech-debt.md) | Known bugs B1..B114, refactor order, deferred features |
| [step7-ui-split-plan.md](docs/step7-ui-split-plan.md) | The UI split, slice by slice |
| [step-l-layered-layout-plan.md](docs/step-l-layered-layout-plan.md) | Step L: the layered `src/dpconfig/` package layout, slice by slice |

## Upstream links

- [Download the official app](https://github.com/duckyPad/duckyPad-Configurator/releases/latest)
- [Full instructions](https://dekunukem.github.io/duckyPad-Pro/doc/getting_started.html)
- Upstream feedback: [issues](https://github.com/duckyPad/duckyPad-Configurator/issues), the [official duckyPad Discord](https://discord.gg/4sJCBx5)

## License

See [LICENSE](LICENSE).
