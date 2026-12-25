# Plan: F24, the UX overhaul (layout, look and themes)

Goal: a new app that the owner finds easy to navigate, where editing a script is the main job of the screen, and that has a look of its own with more than one colour theme. F24 takes in F23 (colour themes). F7 and F1 are out of scope. See the F24 row in roadmap.md.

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

The core process, the protocol and the save and load code do not change. F24 is a page-only change. If a PR needs a protocol change, it stops and the plan gets a new PR for that change.

## Steps

Five steps: two design steps, done, one design step with prototypes, and three build PRs.

| Step | What it delivers | Depends on | Owner gate |
|---|---|---|---|
| D1 | Jobs, targets and a measured baseline (done) | | approve the targets |
| D2 | References, directions and the polish bar (done) | D1 | pick the directions |
| D3 | Interactive prototypes, then the style and themes on the winner | D2, F8's design written | pick a layout, then a style and themes |
| B1 | Foundation: tokens and themes; no visual change | D3, F8 merged | no |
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

D1 and D2 are written on branch `feat/f24-d1-d2` by the owner's go of 2026-12-14: [jobs.md](../ui-redesign/f24/jobs.md), `app/shots/tasks.spec.ts`, [references.md](../ui-redesign/f24/references.md), [polish.md](../ui-redesign/f24/polish.md) and [guides.md](../ui-redesign/f24/guides.md). The owner passed both gates on 2026-12-15 (decisions in jobs.md and references.md). D3 waits for F8's Save and Deploy design, which decides where Save and Deploy sit.

### Status on 2026-12-15

F8's design is merged (#251), so D3 started. The first half is written: `app/shots/export-fixture.mjs` and the two layouts in `proto/` (now in history: `git show d9571e3a:docs/ui-redesign/f24/proto/README.md`), Explorer and Pad navigator, both on direction A with direction D's rooms and F8's status bar. J2 and the new J19 (Deploy) have their targets in [jobs.md](../ui-redesign/f24/jobs.md). B1 still waits for F8's code (S1 to S4).

Owner gate 1 (2026-12-15): the owner picked the **Pad navigator** and asked for these changes, now in the prototype: the pad drawn as the hardware (portrait by default, the knobs and the square OLED in the case's right column, as the app draws it; Rotate turns it), a collapsible Problems panel under the editor, splitters to resize the panes, and the Explorer's editor tabs with split editor groups, as a code editor has. The Explorer's text tree is removed. Next: the style and themes.

The style half is written: the Soft style (after Apple's desktop apps and the owner's ask for a softer look) and twelve published themes (One, Catppuccin, Tokyo Night, Gruvbox, Dracula, Solarized, Rosé Pine, GitHub, Everforest, Cobalt2, Nord, and today's duckyPad palette), each with its official light version where one exists (owner request: no made-up themes), as three token tiers that `proto/themes.mjs` writes from `proto/themes.data.mjs` and tints the drawn pad with. The owner passed gate 2 on 2026-12-15: Soft ships (Studio dropped), every theme ships in a Settings menu with Catppuccin Mocha the default, themes keep their own colours with no contrast rule, Soft keeps its pill buttons and card panes, and the pad takes the theme's colours (a silver case in light, a lifted dark case in dark). [style.md](../ui-redesign/f24/style.md) has the decisions, the scales, every token and the polish bar. The prototype also gained the user header's card, tab and links (owner request).

### Status on 2026-12-16

B1 to B3 are built on branch `feat/f24-new-ui`, in one PR (owner decision 2026-12-16), which waits for the owner's review. The page follows the prototype: the rooms rail, the Pad navigator (header card, profile list, the pad with Rotate and Pad or Flat, knobs and modules under it), editor tabs in up to three groups with a path row, a one-line key strip and a Problems panel, the Device and Settings rooms, the Soft style and the twelve themes with Catppuccin Mocha the default. The core and its protocol did not change, so these stay out until a protocol change brings them: a hint on every key (the page shows a hint only for scripts it has seen), the header's "used by N keys", and live text in groups that are not focused (they show the last text the page saw, read-only). The PR lists every deviation from the prototype.

Each B step brings its jobs to their [jobs.md](../ui-redesign/f24/jobs.md) target. Tests follow [testing.md](../testing.md); this plan carries no test plan.

## D1. Jobs, targets and a measured baseline (done)

- [x] Files: [jobs.md](../ui-redesign/f24/jobs.md), `app/shots/tasks.spec.ts`.
- [x] 18 jobs ranked, a target each, today's numbers at 1920 by 1080 and 960 by 1080 (a 1080p screen, full and half; owner decision 2026-12-15). Two runs gave the same counts. The Save job waits for F8.
- [x] Owner approved the ranking and the targets (2026-12-15) and added J15 to J18.

## D2. References, directions and the polish bar (done)

- [x] Files: [references.md](../ui-redesign/f24/references.md), [polish.md](../ui-redesign/f24/polish.md), [guides.md](../ui-redesign/f24/guides.md), screenshots in `docs/ui-redesign/f24/refs/` (closed-source ones local only, in the git-ignored `refs-closed/`).
- [x] Owner picked direction A (the script is the screen) with direction D (separate rooms for device and settings), the mood "quiet code tool", and a pad that is realistic by default with a compact flat mode for editing (2026-12-15).

## D3. Prototypes, then style and themes

- [x] Depends on: D2, and F8's Save and Deploy design (merged in #251).
- [x] Files: `docs/ui-redesign/f24/proto/` (throwaway, never imported by `app/src`), `app/shots/export-fixture.mjs`, `docs/ui-redesign/f24/style.md`.
- [x] Change: `export-fixture.mjs` dumps the fake backend's profiles, keys, scripts and knob actions to JSON, so the prototypes show real data.
- [x] Change: read the layout guides in [guides.md](../ui-redesign/f24/guides.md). Build two layouts behind one switcher, in neutral grey: the owner's picks from D2: direction A (the script is the screen) with direction D's separate device and settings views. The owner picked one editing direction, so the two layouts are two takes on A. Each one supports picking a profile, a key or a knob, editing the script, and reaching Save.
- [x] Owner gate 1: the owner uses both and picks one layout (the Pad navigator, 2026-12-15; changes in `git show d9571e3a:docs/ui-redesign/f24/proto/README.md`).
- [x] Change: read the style guides in [guides.md](../ui-redesign/f24/guides.md). Give the chosen layout two or three styles, then draft at least three themes for the chosen style, each in light and dark, as tokens in three tiers (base colours, semantic roles, component roles) shaped after Radix Colors and Material Design 3 (the themes became published ones at the owner's request). Every style meets the polish bar.
- [x] Owner gate 2: the owner picks the style and the themes that ship. Picked 2026-12-15: Soft; every theme, Catppuccin Mocha the default; no contrast rule; pills and cards kept; the pad tinted by the theme ([style.md](../ui-redesign/f24/style.md)).
- [x] Result: the prototype page, and `style.md` with the type scale, spacing, radius, motion and every token in each theme.

## B1. refactor(app): foundation, no visual change

- [x] Depends on: D3, F8 merged.
- [x] Files: `app/src/styles.css` (split into `app/src/styles/`), `app/src/theme.ts`, `app/src/themes/`, `app/src/LookSettings.tsx`, `app/src/SettingsDialog.tsx`.
- [x] Change: delete unused rules and tokens first. Move today's tokens into the three tiers from D3, with today's values. Add a theme registry and a theme picker in Settings, with today's palette as the default. The registry ports the D3 generator (`themes/build.ts`) and writes the chosen theme's base and semantic tiers into the page; all twelve published themes are in it from B1, since B3 ships them in the same PR (owner decision 2026-12-16: B1 to B3 in one PR).
- [x] Result: the app looks as it did, in the duckyPad theme, except the new theme list in Settings and the drawn pad, which takes the theme's colours (owner gate 2).

## B2. feat(app): the new screen

- [x] Depends on: B1.
- [x] Files: `app/src/App.tsx`, new region components in `app/src/shell/`, `app/src/Inspector.tsx`, `app/src/KeySettings.tsx`, `app/src/builder/`, `app/src/editor/ScriptEditor.tsx`, `app/src/SnippetLibrary.tsx`, `app/src/PadStage.tsx`, `app/src/PadSide.tsx`, `app/src/ProfileGrid.tsx`, `app/src/ProfileList.tsx`, `app/src/keyGrid.ts`.
- [x] Change: build the chosen layout's regions and navigation. Selecting a key puts the cursor in its script with the whole script in view. Key name, colour and flags move to a compact strip; the action builder and snippets insert at the cursor from one place; the Key, Script, Profile and Snippets tabs go. Each key shows its name and a hint of its action, each knob its turn and press actions, and the expansion module its channels.
- [x] Result: the editor-first screen with a pad that reads as the profile.
- [ ] Owner review before merge.

## B3. feat(app): device view, states, new style, cleanup

- [x] Depends on: B2.
- [x] Files: `app/src/DeviceControls.tsx`, `app/src/DevicePicker.tsx`, `app/src/StatusBar.tsx`, `app/src/MoreMenu.tsx`, a new `app/src/device/` view, `app/src/EmptyState.tsx`, `app/src/styles/`, `app/src/styles/themes/`, `app/src/icons.tsx`, dead components and styles.
- [x] Change: Connect, Open folder, firmware, flashing and backups move to one device view; the status bar keeps the device name, the unsaved state, Save and Deploy. Each region gets empty, loading and error states. Apply the D3 style as the default theme and add the picked themes. Delete what no region imports (`pnpm depcruise`, `tsc`).
- [x] Result: the app matches the D3 screenshots, with every action in one place.
- [ ] Owner review before merge.
- [x] Records: move the F24 and F23 rows from roadmap.md to the archive.

## What stays unproven

- Whether the result is good. Only the owner's picks at D3 and the reviews of B2 and B3 decide that. The checks prove fewer clicks, less scrolling and a consistent style, not taste.
- How the new layout renders in the macOS and Linux webviews. The linked Mac checks them at release ([testing.md](../testing.md)). Linux stays deferred (D15).
- The 2020 on a real device. B2 and B3 use the 2020 fake only.
