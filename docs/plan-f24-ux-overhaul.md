# Plan: F24, the UX overhaul (layout, look and themes)

Goal: a new app that the owner finds easy to navigate, where editing a script is the main job of the screen, and that has a look of its own with more than one colour theme. F24 takes in F23 (colour themes). F7 and F1 are out of scope. See the F24 row in [roadmap.md](roadmap.md).

This plan is a checklist. Nothing in it runs until the owner says go.

## Why F18 did not get there

F18 drew four static mockups, and the owner picked direction D, a mix of A, B and C. The result kept the parts of each layout and no single idea of what the screen is for. Every pane got equal weight, and the inspector collected everything that had no other home.

This plan changes three things:

1. It starts from the jobs the owner does, measured on today's app, not from a layout.
2. It compares interactive prototypes that run on real profile data, not static pictures.
3. The owner picks one prototype. The plan does not mix prototypes. A good part of a losing prototype moves to the winner only when it fits the winner's idea of the screen.

## What changes

- The main screen is built around one job: pick a key and edit what it does. The script editor gets the space.
- The key, profile, snippet and device actions each get one clear place. No action appears twice.
- Firmware update, flashing and backups move out of the status bar to a device view.
- The pad shows what each key and knob does.
- A new visual style and a theme system with at least three themes in light and dark.
- Every flow in `app/e2e/COVERAGE.md` keeps working and keeps its end-to-end spec.

The core process, the protocol and the save and load code do not change. F24 is a page-only change. If a PR needs a protocol change, it stops and the plan gets a new PR for that change.

## Steps

Five steps: two design steps, done, one design step with prototypes, and three build PRs.

| Step | What it delivers | Depends on | Owner gate |
|---|---|---|---|
| D1 | Jobs, targets and a measured baseline (done) | | approve the targets |
| D2 | References, directions and the polish bar (done) | D1 | pick the directions |
| D3 | Interactive prototypes, then the style and themes on the winner | D2, F8's design written | pick a layout, then a style and themes |
| B1 | Foundation: tokens, themes, polish checks; no visual change | D3, F8 merged | no |
| B2 | The new screen: layout, editor-first key workspace, pad that shows actions | B1 | yes |
| B3 | Device view, empty states, the new style, old code deleted | B2 | yes, plus a real Pro check |

```mermaid
flowchart LR
    D1 --> D2 --> D3 --> B1 --> B2 --> B3
    F8d["F8 design written"] --> D3
    F8m["F8 merged"] --> B1
```

The steps run in a line. D3 writes no production code, so it cannot conflict with F8.

### Status on 2026-12-14

D1 and D2 are written on branch `feat/f24-d1-d2` by the owner's go of 2026-12-14: [jobs.md](ui-redesign/f24/jobs.md), `app/shots/tasks.spec.ts`, [references.md](ui-redesign/f24/references.md), [polish.md](ui-redesign/f24/polish.md) and [guides.md](ui-redesign/f24/guides.md). The owner passed both gates on 2026-12-15 (decisions in jobs.md and references.md). D3 waits for F8's Save and Deploy design, which decides where Save and Deploy sit.

## Checks every build PR runs

- **Task script** (`pnpm shots --tasks`, built in D1). Each B PR brings its jobs to their [jobs.md](ui-redesign/f24/jobs.md) target and leaves no other job worse than its baseline. A PR that changes a job's steps edits that job in `tasks.spec.ts` in the same commit. Its latency probes stay at or below the D1 medians (median of two runs).
- **Pixel diff** (`app/shots/diff.mjs`, built in B1). Compares two `pnpm shots` runs and lists the changed scenes.
- **Contrast check** (`app/src/tokens.test.ts`). Every text and background pair in every theme meets WCAG AA.
- **Polish checks** (built in B1). `app/src/polish.test.ts` fails on a raw colour outside the theme files and on a `font-size`, `border-radius` or `box-shadow` that is not a token. `app/shots/polish.spec.ts` counts text sizes and weights on the main screen (at most 4 and 2), lists what is painted in the accent (only Save, Deploy and the selection), and fails a Tab walk on a control with no visible focus. B1 records today's offenders as a known list (on 2026-12-14: 1 raw font size and 10 raw radii in `styles.css`); B2 may only shrink it, and B3 empties it.
- **Polish review** (manual). Each B PR runs the Vercel Web Interface Guidelines over the regions it changes and lists any item it fails, with the reason. [guides.md](ui-redesign/f24/guides.md) names what each step reads first.
- `bash tools/pre-push`, which runs Python, the app tests, Playwright with the fake backend, and the light and dark screenshots. Every flow in `app/e2e/COVERAGE.md` keeps a passing spec.

## D1. Jobs, targets and a measured baseline (done)

- [x] Files: [jobs.md](ui-redesign/f24/jobs.md), `app/shots/tasks.spec.ts`.
- [x] 18 jobs ranked, a target each, today's numbers at 1920 by 1080 and 960 by 1080 (a 1080p screen, full and half; owner decision 2026-12-15). Two runs gave the same counts. The Save job waits for F8.
- [x] Owner approved the ranking and the targets (2026-12-15) and added J15 to J18.

## D2. References, directions and the polish bar (done)

- [x] Files: [references.md](ui-redesign/f24/references.md), [polish.md](ui-redesign/f24/polish.md), [guides.md](ui-redesign/f24/guides.md), screenshots in `docs/ui-redesign/f24/refs/` (closed-source ones local only, in the git-ignored `refs-closed/`).
- [x] Owner picked direction A (the script is the screen) with direction D (separate rooms for device and settings), the mood "quiet code tool", and a pad that is realistic by default with a compact flat mode for editing (2026-12-15).

## D3. Prototypes, then style and themes

- [ ] Depends on: D2, and F8's Save and Deploy design.
- [ ] Files: `docs/ui-redesign/f24/proto/` (throwaway, never imported by `app/src`), `app/shots/export-fixture.mjs`, `docs/ui-redesign/f24/style.md`.
- [ ] Change: `export-fixture.mjs` dumps the fake backend's profiles, keys, scripts and knob actions to JSON, so the prototypes show real data.
- [ ] Change: read the layout guides in [guides.md](ui-redesign/f24/guides.md). Build two layouts behind one switcher, in neutral grey: the owner's picks from D2: direction A (the script is the screen) with direction D's separate device and settings views. The owner picked one editing direction, so the two layouts are two takes on A. Each one supports picking a profile, a key or a knob, editing the script, and reaching Save.
- [ ] Owner gate 1: the owner uses both and picks one layout.
- [ ] Change: read the style guides in [guides.md](ui-redesign/f24/guides.md). Give the chosen layout two or three styles, then draft at least three themes for the chosen style, each in light and dark, as tokens in three tiers (base colours, semantic roles, component roles) shaped after Radix Colors and Material Design 3. Every style meets the polish bar.
- [ ] Owner gate 2: the owner picks the style and the themes that ship.
- [ ] Result: the prototype page, and `style.md` with the type scale, spacing, radius, motion and every token in each theme.
- [ ] Verification: screenshots of each layout at 1920 by 1080 and 960 by 1080, and of every theme in light and dark. The task script pointed at the prototype page (a `TASKS_URL` setting) gives clicks per job for each layout. The contrast check passes for every theme.

## B1. refactor(app): foundation, no visual change

- [ ] Depends on: D3, F8 merged.
- [ ] Files: `app/src/styles.css` (split into `app/src/styles/`), `app/src/theme.ts`, `app/src/SettingsDialog.tsx`, `app/src/tokens.test.ts`, `app/src/polish.test.ts`, `app/shots/polish.spec.ts`, `app/shots/diff.mjs`, `app/e2e/settings.spec.ts`.
- [ ] Change: delete unused rules and tokens first. Move today's tokens into the three tiers from D3, with today's values. Add a theme registry and a theme picker in Settings, with today's palette as the only theme and the default. Add the pixel diff and the polish checks with today's known list.
- [ ] Result: the app looks exactly as it does today, except the new theme list in Settings.
- [ ] Unit: `pnpm test` passes, including tests for loading, storing and applying a theme and an unknown stored name.
- [ ] Live: an e2e spec picks the theme, reloads and sees it kept. `diff.mjs` reports changes only in the Settings scenes, light and dark.
- [ ] Perf: latency probes within 5% of the D1 medians.

## B2. feat(app): the new screen

- [ ] Depends on: B1.
- [ ] Files: `app/src/App.tsx`, new region components in `app/src/shell/`, `app/src/Inspector.tsx`, `app/src/KeySettings.tsx`, `app/src/builder/`, `app/src/editor/ScriptEditor.tsx`, `app/src/SnippetLibrary.tsx`, `app/src/PadStage.tsx`, `app/src/PadSide.tsx`, `app/src/ProfileGrid.tsx`, `app/src/ProfileList.tsx`, `app/src/keyGrid.ts`, `app/e2e/`.
- [ ] Change: build the chosen layout's regions and navigation. Selecting a key puts the cursor in its script with the whole script in view. Key name, colour and flags move to a compact strip; the action builder and snippets insert at the cursor from one place; the Key, Script, Profile and Snippets tabs go. Each key shows its name and a hint of its action, each knob its turn and press actions, and the expansion module its channels.
- [ ] Result: the editor-first screen with a pad that reads as the profile.
- [ ] Unit: tests for each moved control, and for the label and hint of each action kind on the Pro and the 2020.
- [ ] Live: every flow in `COVERAGE.md` passes. The task script shows J1, J3 to J12 at target (J2 waits for F8, J13 and J14 come in B3). Screenshots at both window sizes, Pro and 2020, portrait and landscape.
- [ ] Perf: key-to-editor and profile-to-pad latency at or below the D1 medians.
- [ ] Owner review before merge. Check on the linked Mac.

## B3. feat(app): device view, states, new style, cleanup

- [ ] Depends on: B2.
- [ ] Files: `app/src/DeviceControls.tsx`, `app/src/DevicePicker.tsx`, `app/src/StatusBar.tsx`, `app/src/MoreMenu.tsx`, a new `app/src/device/` view, `app/src/EmptyState.tsx`, `app/src/styles/`, `app/src/styles/themes/`, `app/src/icons.tsx`, dead components and styles, `app/e2e/`.
- [ ] Change: Connect, Open folder, firmware, flashing and backups move to one device view; the status bar keeps the device name, the unsaved state, Save and Deploy. Each region gets empty, loading and error states. Apply the D3 style as the default theme and add the picked themes. Delete what no region imports (`pnpm depcruise`, `tsc`).
- [ ] Result: the app matches the D3 screenshots, with every action in one place.
- [ ] Unit: tests for each moved action and each region state. Contrast and polish checks pass with empty known lists, every theme, light and dark.
- [ ] Live: the connect, save, firmware, backup and empty-state specs pass. J13 and J14 at target, every other job still at target. `pnpm shots` for every theme, side by side with the D3 screenshots.
- [ ] Live, real device: Connect and Save on the owner's Pro through the new view, then return the pad to its profile. Needs the owner, because a Save writes the device.
- [ ] Perf: latency probes within 5% of B2.
- [ ] Owner review before merge. Check on the linked Mac.
- [ ] Records: move the F24 and F23 rows from [roadmap.md](roadmap.md) to the archive.

## What stays unproven

- Whether the result is good. Only the owner's picks at D3 and the reviews of B2 and B3 decide that. The checks prove fewer clicks, less scrolling and a consistent style, not taste.
- How the new layout renders in the macOS and Linux webviews. B2 and B3 are checked on the linked Mac. Linux stays deferred (D15).
- The 2020 on a real device. B2 and B3 use the 2020 fake only.
