# Phase 2: shared refactor (in review)

**Goal:** move the toolkit-neutral code out of `dpconfig/entrypoints/tk`, with no behaviour change, so that a second entrypoint does not depend on the Tk package. Tk stays the only UI.

This phase does not depend on the UI stack. It reopens step L decision 4 (owner, 2026-12-03; see [step-l-layered-layout-plan.md](../archive/step-l-layered-layout-plan.md) §6).

## Status

Four stacked PRs on the fork, opened 2026-12-03, not merged. The owner decides on the merge; merge them in order.

| PR | Content |
|---|---|
| #107 | `AppState`, the GUI flows and their text move to the service layer |
| #108 | `web_links`, `app_bootstrap` and `backup_folder` move to `dpconfig.entrypoints.common` |
| #109 | The device wiring, export, header check and close logic are extracted from the Tk modules |
| #110 | The update label port becomes toolkit-neutral |

Each PR describes what moved and why. After the merge, `docs/architecture.md` and `CLAUDE.md` are the reference for the new module homes, not this file.

## Rules it followed

- No change under `tests/fixtures/` or `tests/ui/golden/`.
- Dialog order, the Save refusal order, and the `run_exclusive`, `offload` and `<<Modified>>` rules stay exactly as they were.
- No layer contract in `tests/test_layer_contract.py` is loosened to make a move pass.

## Left for later phases

- The four editor flows still read values from view ports and push widget-shaped calls. Phase 3 puts commands and snapshots over them.
- The selected profile is still only the list selection, not a field of the state. Phase 3 needs it as state or as a command argument.
- A finding from this work, not fixed here: on macOS and Linux `hid_op.eject_drive` only logs a failed unmount, and Save then still reboots the Pro. Fixed since as B174 (device-protocol.md §6); the hardware checks stay in [phase 5](05-non-root-and-platforms.md).

## Done when

PRs #107 to #110 are merged and the full suite is green on Windows, macOS and Linux.
