# Epic F18: redesign the new app

**Goal:** the new app looks like a finished product, keeps the pad in view while the user edits it, and has room for the features that follow F2. Audit, flows and principles: [README.md](README.md). Proposed 2026-12-08; the owner confirms the order and picks the direction (R1).

Rules for every package:

- No feature or platform is removed. Every row of [f2-new-ui/feature-checklist.md](../f2-new-ui/feature-checklist.md) has a place in the new layout before the old one goes.
- The core process and the Save safety rules do not change for looks. A package that needs a protocol change says so and goes through [f2-new-ui/core-protocol.md](../f2-new-ui/core-protocol.md) and `ts_types`.
- Tests assert behaviour by role and accessible name (`app/src/*.test.tsx`, `app/e2e/`). A package keeps those names, or changes the tests in the same PR as a deliberate rename.
- Each PR adds or updates its `app/shots/scenes.spec.ts` scenes and puts the before and after `pnpm shots` images in the PR description.

## 1. Packages

| ID | Package | Fixes | Needs | Done when |
|---|---|---|---|---|
| R0 | Feedback loop: `pnpm shots` scenes, mockup renders, tour contact sheet, video | (tooling) | | Done 2026-12-08 ([README.md §1](README.md)) |
| R1 | Pick the direction from the four mockups (A, B, C, D), or a mix; record it here as a decision | | R0 | Owner choice recorded; the chosen mockup covers every feature-checklist row |
| R2 | Visual identity and tokens: colour palettes for light and dark, type scale, spacing, radii, elevation, one icon set (inline SVG or one pinned package), button tiers (primary, secondary, quiet, danger) | UA-4, UA-12 | R1 | `styles.css` tokens replaced; one shared button component in use; contrast rules (4.5:1 text, 3:1 controls) checked in both themes |
| R3 | App shell: fixed regions (profile list, pad stage, inspector, bottom bar), the pad never scrolls away, panes collapse below about 1100 px, no reflow when a key is selected or a menu opens | UA-1, UA-2, UA-3, UA-7 | R2 | `11-narrow` shows every control at 900x640; tour frames show the pad in the same place in every frame |
| R4 | Pad render: hardware-true Pro and 2020 (body, OLED with the profile name, caps in the profile's colours, knobs with their three actions, expansion module strip), empty keys recede, rotate for landscape | UA-6 | R3, [device-drawing.md](../f2-new-ui/device-drawing.md) | Pro and 2020 scenes match the device drawing list; drag, carry and undo e2e tests pass unchanged |
| R5 | Inspector: one panel driven by the selection. Key: name with the 2x5 counter, colour, abort, no-repeat, remove, On Press and On Release scripts. Knob action and expansion channel: their own fields. Nothing selected: the profile's settings | UA-2, UA-5 | R3 | Key, knob and profile scenes; `KeySettings`, `ProfileSettings` and `ScriptEditor` tests pass |
| R6 | Profile list: holds 30+ profiles, search, colour swatch, key count, problem count, drag and Alt+arrow reorder, context menu with new, duplicate, rename, move, delete, import, export | UA-7 | R3 | A 30-profile fake scene; `ProfileGrid`, `ProfileReorder` and `ProfileActions` tests pass |
| R7 | Questions that say what they do: buttons carry the action ("Use as Pro", "Delete 3 profiles") instead of Yes/No; Open folder asks for the model only when the folder's layout does not tell it | UA-8 | R2; core change (button labels in `Question`; model detection in the open flow) | Every question in [f2-new-ui/edge-cases.md](../f2-new-ui/edge-cases.md) and the Save dialogs has labelled buttons; dialog-order tests unchanged |
| R8 | Empty state and first run: Connect, Open folder and Open a backup as real buttons in the centre; a hint when no device is found (driver, udev, Input Monitoring texts the core already has) | UA-9 | R2 | `01-empty` scene; first-run path tested against the fake core |
| R9 | Save feedback: unsaved count in the bottom bar, progress steps during Save (compile, backup, write, eject, reboot), a result line that says what changed | UA-11 | R3; core change if the step list or the change summary is not in the state yet | Save scenes for success, refusal and a failed eject |
| R10 | App menu and Settings: Theme moves into Settings, a separate shortcuts sheet, no environment variable names in the UI, Ctrl+K freed for F20 | UA-10, UA-13 | R2 | `10-settings` scene; `Settings` and `Shortcuts` tests updated deliberately |
| R11 | Shots in CI: a workflow job runs `pnpm shots --app` on PRs that touch `app/` and uploads the PNGs and the tour sheet as an artifact. Lands with R12 at the first new-UI release, not before (no UI jobs in CI before that release, D21 in [the F2 decisions](../f2-new-ui/README.md)) | (tooling) | R0, R12 | The artifact appears on a PR; no pixel comparison (renders differ across OSes) |
| R12 | UI test suite, finished when the new UI releases (owner, 2026-12-09, D21 in [f2-new-ui/README.md](../f2-new-ui/README.md)): Playwright end-to-end tests of the core loop and every flow in README §3 against the fake core, built up as each package lands; at the first new-UI release the suite is complete and joins CI | (quality) | R3 to R10 as they land | Every flow of §3.2 and §3.3 has an end-to-end test; the release does not ship without it |

## 2. Features the new layout makes room for

New feature IDs (the next free ID is in [roadmap.md](../roadmap.md)). Each starts with research and an owner decision, as the roadmap's rules say.

| ID | Feature | Why | Depends on |
|---|---|---|---|
| F19 | Action builder: ready-made actions (keyboard shortcut with a key recorder, type text, media key, mouse, delay, switch profile, OLED text) that write duckyScript, with raw duckyScript always one click away | The first-time owner can program a key without learning the language; the tinkerer still sees the script | R5; round trip only for scripts that match a form, the rest open as raw text |
| F20 | Command palette (Ctrl+K): every command, profile and key by name | Fast for the profile collector; replaces hunting through menus | R10 |
| F21 | Save preview: before writing, list what Save changes on the pad (files added, changed, deleted per profile) | Makes the B4 delete rule and the sync visible before it happens; builds trust in Save | R9; reads the existing sync plan (`domain.sync_plan`), core change to send it |
| F22 | Key clipboard and snippets: copy and paste a key (look and scripts) within and across profiles, a small library of saved snippets | The most common profile-collector task has no tool today | R5, R6 |

Roadmap features that land in the new layout (rows in [roadmap.md](../roadmap.md); the layout reserves their place, the features keep their own order):

- **F8** Save and Deploy: the bottom bar holds two actions; R9's feedback covers both.
- **F7** OLED preview: the OLED of the R4 pad render shows it.
- **F1** language tooling: the R5 script editor.
- **F9** autoswitcher and **F11** MCP setup: pages behind the app menu (R10).

## 3. Order and parallel work

```mermaid
flowchart LR
    R0["R0 shots tool (done)"] --> R1["R1 owner picks direction"]
    R1 --> R2["R2 identity and tokens"]
    R2 --> R3["R3 app shell"]
    R2 --> R7["R7 labelled questions<br/>(core change)"]
    R2 --> R8["R8 empty state"]
    R2 --> R10["R10 app menu, settings"]
    R3 --> R4["R4 pad render"]
    R3 --> R5["R5 inspector"]
    R3 --> R6["R6 profile list"]
    R3 --> R9["R9 save feedback"]
    R5 --> F19["F19 action builder"]
    R10 --> F20["F20 command palette"]
    R9 --> F21["F21 save preview"]
    R5 --> F22["F22 key clipboard"]
    R6 --> F22
    R3 --> R12["R12 UI test suite<br/>(done by the release)"]
    R12 --> R11["R11 shots in CI<br/>(at the release)"]
```

- **Now:** R1 (owner).
- **UI tests:** R12 grows with each package and is finished when the new UI releases; it and R11 join CI at that release, not before.
- **After R1:** R2 alone; it sets the tokens every other package uses.
- **After R2:** R3 first, then R4, R5, R6 and R9 side by side (they touch different components: `KeyGrid`/`ProfileGrid` for R4, `KeySettings`/`ProfileSettings`/`editor/` for R5, the profile tabs and `ProfileActions` for R6, `SaveButton` and the status for R9). R7, R8 and R10 can run beside R3.
- **Phase 6 of F2** (release, Tk retirement) does not wait for the redesign packages, except R12: the UI test suite is finished when the new UI releases (D21); the redesign ships in the release after it reaches parity with today's page.
