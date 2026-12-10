# duckyPad Configurator

[![tests](https://github.com/msetsma/duckyPad-Configurator/actions/workflows/tests.yml/badge.svg)](https://github.com/msetsma/duckyPad-Configurator/actions/workflows/tests.yml)

The desktop app that configures [duckyPad](https://duckypad.com) macropads: the original **duckyPad (2020)** and the **duckyPad Pro**. It edits macro profiles, compiles each key's duckyScript to bytecode, and writes the result to the device.

![The new app in use: open a profile folder, select a key, add a line to its script and save](docs/images/new-app-demo.gif)

*The new app (Tauri + React, in development, not released yet). The screenshots below show the current Tk app.*

> [!NOTE]
> This is a fork of [duckyPad/duckyPad-Configurator](https://github.com/duckyPad/duckyPad-Configurator) by dekuNukem. The fork keeps every feature and platform, adds a large test suite and fixes listed bugs; the code-quality refactor is done and work now goes to new features. To download the official app, use the [upstream releases](https://github.com/duckyPad/duckyPad-Configurator/releases/latest).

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
- **Platforms**: Windows, macOS and Linux from source; PyInstaller builds for Windows, macOS and Linux. The new app builds a Windows installer, a macOS `.dmg` and Linux `.deb` and `.rpm` packages.

## The refactor

The upstream app works, but most of it lives in one large Tkinter file that builds the whole UI at import time, keeps its state in module globals and has no tests. A Save makes the device equal to the in-memory model, so a bug on the load or save path can delete data on the device.

The goals of this fork, in order:

1. **Keep every feature working.** duckyPad 2020 and Pro, local-folder mode, backups, import/export, user header, stdlib, encoders, expansion modules and update checks.
2. **Keep every platform.** Windows, macOS and Linux, including the PyInstaller builds.
3. **Features now.** The refactor and audit bug fixes are done; work goes to the features in [`docs/roadmap.md`](docs/roadmap.md). Bugs that risk data loss are still fixed first.

### How

- **Audit first.** [`docs/`](docs/README.md) documents how the app works today: architecture, SD card data model, device protocol, the duckyScript compiler and the user flows. [`docs/tech-debt.md`](docs/tech-debt.md) lists the open bugs; fixed ones are in [the archive](docs/archive/tech-debt-fixed.md).
- **Lock behaviour with tests.** A characterization suite of about 4,300 tests locks the current behaviour byte for byte, known bugs included: compiler output, load/save round trips, sync plans and dialogs. The Tk UI has no tests. Pull-request CI runs a quick tier on Linux; the full suite runs on Windows, macOS and Linux with Python 3.13 at release.
- **Small steps.** Each step (or, for the larger steps, each slice of one) lands as a reviewed PR that keeps the suite green without changing a golden file. A bug is fixed only on purpose, with a test and a `docs/tech-debt.md` entry.

Refactor steps 1 to 8 and L are done; their plans and history are in [`docs/archive/`](docs/archive/).

Data-safety work done along the way: Save never deletes what the load skipped, asks before it deletes profiles on the device, and copies the device's current files to a backup before each sync.

Features (the new UI first) are listed in priority order in [`docs/roadmap.md`](docs/roadmap.md).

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
uv run python -m pytest -n auto
```

Run every test before you push: pull-request CI runs only a quick tier on Linux, and the full tests run at release. Goldens, hardware tests, CI tiers and the regeneration rules: [`tests/README.md`](tests/README.md).

## Documentation

| Doc | What it covers |
|---|---|
| [architecture.md](docs/architecture.md) | Module map, dependencies, runtime model, state |
| [data-model.md](docs/data-model.md) | SD card layout, `config.txt` grammar, key slots, 2020 vs Pro mapping |
| [device-protocol.md](docs/device-protocol.md) | USB HID packets and opcodes, mass-storage mode, SD dump |
| [duckyscript-compiler.md](docs/duckyscript-compiler.md) | duckyScript language, compiler pipeline, instruction set, `.dsb` format |
| [user-flows.md](docs/user-flows.md) | Launch, Connect, Save, backups, import/export |
| [build-and-release.md](docs/build-and-release.md) | Running from source, dependencies, builds, versioning |
| [roadmap.md](docs/roadmap.md) | Features in priority order |
| [tech-debt.md](docs/tech-debt.md) | Open bugs, bugs owed a device test |
| [archive/](docs/archive/) | Finished work: fixed bugs, the step 7, L and 8 plans |

## Upstream links

- [Download the official app](https://github.com/duckyPad/duckyPad-Configurator/releases/latest)
- [Full instructions](https://dekunukem.github.io/duckyPad-Pro/doc/getting_started.html)
- Upstream feedback: [issues](https://github.com/duckyPad/duckyPad-Configurator/issues), the [official duckyPad Discord](https://discord.gg/4sJCBx5)

## License

See [LICENSE](LICENSE).
