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

## Order and timing

The owner placed F24 after F8. The design steps (D1 to D4) write no production code, so they cannot conflict with F8. This plan proposes that D1 to D4 start once F8's Save and Deploy design is written down, and that U0 to U8 start after F8 merges. The owner confirms or moves this.

### Status on 2026-12-14

- D1 and D2 are written on branch `feat/f24-d1-d2`, ahead of F8's design by the owner's go of 2026-12-14: [jobs.md](ui-redesign/f24/jobs.md), `app/shots/tasks.spec.ts`, [references.md](ui-redesign/f24/references.md), [polish.md](ui-redesign/f24/polish.md) and [guides.md](ui-redesign/f24/guides.md). Both wait at their owner gates.
- D3 waits for three things: the owner approves the D1 targets, picks the D2 directions, and F8's Save and Deploy design is written (it decides where Save and Deploy sit in every layout).
- Nothing in `app/src` changes before U0.

| Step | Title | Depends on | Owner gate |
|---|---|---|---|
| D1 | Jobs, success criteria and a measured baseline | F8 design written | yes, approve the criteria |
| D2 | References and direction | D1 | yes, pick one or two directions |
| D3 | Three interactive layout prototypes | D2 | yes, pick one layout |
| D4 | Visual style and themes on the chosen prototype | D3 | yes, pick the style and themes |
| U0 | refactor: token tiers and a pixel diff check, no visual change | F8 merged, D4 | no |
| U1 | feat(app): theme registry and theme picker, today's palette as one theme | U0 | yes |
| U2 | feat(app): new shell and navigation | U1 | **yes** |
| U3 | feat(app): editor-first key workspace | U2 | **yes** |
| U4 | feat(app): the pad shows key and knob actions | U2 | **yes** |
| U5 | feat(app): device view for connect, firmware, flash and backups | U2 | **yes**, plus a real Pro check |
| U6 | feat(app): empty, loading and error states | U3, U4, U5 | **yes** |
| U7 | feat(app): the new visual style and the extra themes | U6 | **yes** |
| U8 | refactor(app): delete the old components and styles | U7 | no |

```mermaid
flowchart LR
    F8d["F8 design written"] --> D1 --> D2 --> D3 --> D4
    D4 --> U0
    F8m["F8 merged"] --> U0
    U0 --> U1 --> U2
    U2 --> U3
    U2 --> U4
    U2 --> U5
    U3 --> U6
    U4 --> U6
    U5 --> U6
    U6 --> U7 --> U8
```

U3, U4 and U5 can run side by side. Each one branches from `master` after U2 merges.

### Files that more than one PR edits

| File | PRs | How to handle it |
|---|---|---|
| `app/src/App.tsx` | U2, U3, U4, U5 | U2 splits the layout into one component per region. U3, U4 and U5 then edit only their own region. |
| `app/src/styles.css` | U0, U1, U2 to U7 | U0 splits it into one file per tier and one per region. Later PRs edit only their region's file. |
| `app/e2e/COVERAGE.md` | U2 to U8 | Each PR edits only the rows of the flows it moves. |
| `app/shots/scenes.spec.ts` | U1 to U7 | Each PR adds its own scenes. It never edits another PR's scenes. |

## Verification that every PR uses

These checks are built once, in D1 and U0, and every later PR reruns them.

- **Task script** (`app/shots/tasks.spec.ts`, built in D1). It drives each job in the D1 list against the fake backend. It records the number of clicks and key presses, and whether the editor or the inspector had to scroll. Its output is a table in `app/shots-out/tasks.md`.
- **Pixel diff** (`app/shots/diff.mjs`, built in U0). It compares two `pnpm shots` runs and lists the scenes that changed. A refactor PR passes only when no scene changed.
- **Contrast check** (in `app/src/tokens.test.ts`, extended in U0). It fails when any text and background token pair in any theme is below WCAG AA (4.5:1 for body text, 3:1 for large text and controls).
- **Latency probe** (in `tasks.spec.ts`). It measures the time from a click on a key to an editor that accepts input, and from a click on a profile to a drawn pad. Measure `master` first and record the baseline in D1.

- **Polish checks** (built in U0; owner request 2026-12-14). The polish bar in [polish.md](ui-redesign/f24/polish.md) runs as two checks, so no PR relies on a reviewer remembering it:
  - `app/src/polish.test.ts` reads the style files. It fails on a raw colour outside the theme files, a `font-size` or `border-radius` that is not a token, and a `box-shadow` outside the floating-surface rules. Today's count, measured on 2026-12-14 in `app/src/styles.css`: 1 raw `font-size` (10px) and 10 raw radii (3px, 2px, 5px); raw colours still to be split from the token blocks in U0. U0 records today's offenders as a known list; each later PR may only shrink it, and U7 empties it.
  - `app/shots/polish.spec.ts` loads the main scenes against the fake backend and reads computed styles: the number of distinct text sizes and weights on the main screen (bar: at most 4 sizes and 2 weights), the elements painted in the accent colour (bar: only Save, Deploy and the selection), and a Tab walk that fails when a focused control shows no visible focus ring. U0 records today's numbers as the baseline.
- **Polish review** (manual). The items no check can judge: every U PR from U2 on runs the Vercel Web Interface Guidelines over the regions it changes, and lists in its description any item it fails, with the reason. [guides.md](ui-redesign/f24/guides.md) names the guides each step reads first.

### Job targets per PR

Each U PR moves the jobs of its region to their [jobs.md](ui-redesign/f24/jobs.md) target, and every other job stays at or below its baseline. The task script (`pnpm shots --tasks`) is the check. A PR that changes a job's steps edits that job in `tasks.spec.ts` in the same commit.

| PR | Jobs it must bring to target |
|---|---|
| U2 shell and navigation | J3 (another profile), J11 (pick among 30), J12 (add a profile) |
| U3 editor-first workspace | J1 (edit a script), J4 (30 lines in view), J5 (rename), J7 (action builder), J8 (find and fix an error), J9 (copy a key) |
| U4 pad shows actions | J6 (knob action), J10 (read a profile) |
| U5 device view | J13 (connect), J14 (backups); J2 (Save, Deploy) once F8 sets its target |
| U6 to U8 | no job moves; all stay at target |

Every U PR also passes `bash tools/pre-push`, which runs Python, the app tests, Playwright with the fake backend, and the light and dark screenshots.

## D1. Jobs, success criteria and a measured baseline

- [ ] Depends on: the F8 Save and Deploy design is written in the F8 row.
- [ ] Files: `docs/ui-redesign/f24/jobs.md`, `app/shots/tasks.spec.ts`.
- [ ] Change: list the jobs from [user-flows.md](user-flows.md) and the owner's own use, ranked by how often the owner does them. The likely top job is "change what one key does, then save". For each job, write a measurable target, such as "from launch with a folder open, edit key 5's script in 2 clicks or fewer".
- [ ] Change: write the task script. Run it on `master` and record the baseline.
- [ ] Result: a ranked job list with a target per job, and today's numbers beside each target.
- [ ] Verification: the owner approves the list and the targets. The task script runs green on `master` twice and gives the same counts both times.

## D2. References and direction

- [ ] Depends on: D1.
- [ ] Files: `docs/ui-redesign/f24/references.md`, screenshots in `docs/ui-redesign/f24/refs/`.
- [ ] Change: collect screenshots of 8 to 12 apps that solve a close problem, such as macro pad and keyboard configurators, code editors with a side panel, and launcher apps. For each one, note the one idea worth taking and how it maps to a D1 job.
- [ ] Change: group the ideas into three or four directions. Each direction is a short statement of what the screen is for, with a mood for the look.
- [ ] Result: one page the owner reads in five minutes.
- [ ] Verification: the owner picks one or two directions for D3, and the mood for D4.

## D3. Three interactive layout prototypes

- [ ] Depends on: D2.
- [ ] Files: `docs/ui-redesign/f24/proto/` (throwaway, never imported by `app/src`), `app/shots/export-fixture.mjs`.
- [ ] Change: write `export-fixture.mjs`, which dumps the fake backend's profiles, keys, scripts and knob actions to JSON. The prototypes load that JSON, so they show real profile data.
- [ ] Change: unless the owner picks otherwise at the D2 gate, the three layouts are direction A (the script is the screen), direction B (the pad tells the story), and a third that is the better of the two after the owner's first look, each with direction D's separate device view. See [references.md](ui-redesign/f24/references.md).
- [ ] Change: build three layouts behind one switcher (keys 1, 2 and 3). Each one must support the top D1 jobs. A user can pick a profile, pick a key or a knob, edit the script, and reach Save. Plain HTML, CSS and JavaScript, with neutral grey styling so that the layout is judged and not the colour.
- [ ] Change: read the D3 guides in [guides.md](ui-redesign/f24/guides.md) first. Each layout notes which of them it follows.
- [ ] Change: at least one layout must differ from today's three panes in its main idea, for example a full-width editor with the pad as a navigator.
- [ ] Result: a page the owner opens and uses, at 1280 by 800 and at 900 by 640.
- [ ] Verification: screenshots of each layout at both sizes. A short recording of the top job in each layout. A table of clicks per D1 job for each layout, made by pointing `tasks.spec.ts` at the prototype page (a `TASKS_URL` setting), so the prototypes are measured by the same script as the app. The owner picks one layout and names any part of another one that must move into it.

## D4. Visual style and themes on the chosen prototype

- [ ] Depends on: D3.
- [ ] Files: `docs/ui-redesign/f24/proto/`, `docs/ui-redesign/f24/style.md`.
- [ ] Change: read the D4 guides in [guides.md](ui-redesign/f24/guides.md) first (Refactoring UI, Practical Typography, Radix Colors, Emil Kowalski). Every style meets the polish bar in [polish.md](ui-redesign/f24/polish.md).
- [ ] Change: give the chosen prototype two or three visual styles behind the same switcher. Vary the type, the density, the surfaces and the accent use. Each style defines its colours only as tokens in three tiers: base colours, semantic roles (surface, text, border, accent, danger, warning, success), and component roles.
- [ ] Change: for the chosen style, draft at least three themes, each in light and dark. Run the contrast check on each theme.
- [ ] Result: `style.md` says how its scales and tokens follow the D4 guides, and lists the type scale, the spacing scale, the radius, the motion and every token with its value in each theme.
- [ ] Verification: screenshots of every style and every theme in light and dark. The contrast check passes. The owner picks one style and the themes that ship.

## U0. refactor: token tiers and a pixel diff check, no visual change

- [ ] Depends on: F8 merged, D4 approved.
- [ ] Files: `app/src/styles.css` (split into `app/src/styles/`), `app/src/tokens.test.ts`, `app/src/polish.test.ts`, `app/shots/polish.spec.ts`, `app/shots/diff.mjs`.
- [ ] Change: delete unused rules and tokens first. Shape the tiers after Radix Colors' scale and Material Design 3's token roles ([guides.md](ui-redesign/f24/guides.md)). Then move today's tokens into the three tiers from D4, with today's values. Split the styles into one file per tier and one per region.
- [ ] Result: the app looks exactly as it does today.
- [ ] Change: add the two polish checks (see "Verification that every PR uses"), with today's offenders and numbers as their known list and baseline.
- [ ] Unit: `pnpm test` passes. The contrast check runs on today's palette and records any pair that fails, as a known list. `polish.test.ts` passes with today's known list.
- [ ] Live: `pnpm shots` on `master` and on the branch, then `diff.mjs` reports zero changed scenes in light and dark.
- [ ] Perf: the latency probe is within 5% of the D1 baseline.

## U1. feat(app): theme registry and theme picker

- [ ] Depends on: U0.
- [ ] Files: `app/src/theme.ts`, `app/src/SettingsDialog.tsx`, `app/src/styles/themes/`, new scenes in `app/shots/scenes.spec.ts`, `app/e2e/settings.spec.ts`.
- [ ] Change: a theme is a named set of semantic token values for light and dark. Settings gets a theme list next to the light and dark choice. Today's palette becomes the first theme and the default. The choice is stored like the light and dark choice.
- [ ] Result: the owner can switch themes. Only one theme exists, so the look does not change yet.
- [ ] Unit: tests for loading, storing and applying a theme, and for an unknown stored name.
- [ ] Live: an e2e spec picks the theme, restarts the page and sees the theme kept. `diff.mjs` shows changes only in the Settings scenes.
- [ ] Perf: switching themes repaints in under 100 ms in the Playwright trace.

## U2. feat(app): new shell and navigation

- [ ] Depends on: U1.
- [ ] Files: `app/src/App.tsx`, new region components in `app/src/shell/`, `app/src/ProfileList.tsx`, `app/src/StatusBar.tsx`, `app/src/TitleBar.tsx`, `app/src/styles/regions/`, `app/e2e/`.
- [ ] Change: build the chosen D3 layout's regions and the way a user moves between profiles, keys and knobs. Existing panels move into the new regions unchanged. U3, U4 and U5 rebuild them.
- [ ] Result: the app has the new layout with today's panels inside it.
- [ ] Unit: `pnpm test` passes. Tests that checked the old layout move to the new regions.
- [ ] Live: every flow in `COVERAGE.md` passes. The task script shows the navigation targets from D1 met.
- [ ] Perf: the profile switch latency is at or below the D1 baseline.
- [ ] Owner review before merge.

## U3. feat(app): editor-first key workspace

- [ ] Depends on: U2.
- [ ] Files: `app/src/Inspector.tsx`, `app/src/KeySettings.tsx`, `app/src/builder/`, `app/src/editor/ScriptEditor.tsx`, `app/src/SnippetLibrary.tsx`, `app/e2e/`.
- [ ] Change: the script editor gets the main space of the key workspace. The action builder and snippets insert into the editor from one place, as D3 chose. The key name, colour and flags move to a compact strip. The Key, Script, Profile and Snippets tabs go away, and profile settings move to the profile.
- [ ] Result: selecting a key puts the cursor in its script with the whole script in view.
- [ ] Unit: tests for each moved control.
- [ ] Live: the e2e specs for the action builder, the key clipboard, snippets and script errors pass. The task script shows that the editor does not scroll at 1280 by 800 for a 30-line script.
- [ ] Perf: the key-to-editor latency is at or below the D1 baseline.
- [ ] Owner review before merge.

## U4. feat(app): the pad shows key and knob actions

- [ ] Depends on: U2.
- [ ] Files: `app/src/PadStage.tsx`, `app/src/PadSide.tsx`, `app/src/ProfileGrid.tsx`, `app/src/keyGrid.ts`, `app/e2e/`.
- [ ] Change: each knob shows its turn and press actions on or beside the knob, and a click on an action selects it. Each key shows its name and a hint of its action, such as an icon. The expansion module shows its channels the same way.
- [ ] Result: the owner can read the whole profile from the pad without clicking.
- [ ] Unit: tests for the label and hint of each action kind, and for the knob action mapping on the Pro and the 2020.
- [ ] Live: the pad e2e specs pass on the Pro and the 2020 fake, in portrait and landscape. Screenshots at both window sizes.
- [ ] Perf: the profile switch latency is at or below the D1 baseline.
- [ ] Owner review before merge.

## U5. feat(app): device view for connect, firmware, flash and backups

- [ ] Depends on: U2.
- [ ] Files: `app/src/DeviceControls.tsx`, `app/src/DevicePicker.tsx`, `app/src/StatusBar.tsx`, `app/src/MoreMenu.tsx`, a new `app/src/device/` view, `app/e2e/`.
- [ ] Change: Connect, Open folder, Update firmware, Flash a file and the backups move to one device view. The status bar keeps the device name, the unsaved state and Save, plus Deploy if F8 adds it. Each action appears in one place only.
- [ ] Result: the dangerous actions are one step away from Save, not next to it.
- [ ] Unit: tests for each moved action.
- [ ] Live: the connect, save, firmware and backup e2e specs pass with the fake backend.
- [ ] Live, real device: Connect and Save on the owner's Pro through the new view, then return the pad to its profile. This step needs the owner, because a Save writes the device.
- [ ] Perf: none. The view does not change the load or save path.
- [ ] Owner review before merge.

## U6. feat(app): empty, loading and error states

- [ ] Depends on: U3, U4 and U5.
- [ ] Files: `app/src/EmptyState.tsx`, the region components, `app/e2e/empty-state.spec.ts`.
- [ ] Change: each region says what to do when it has nothing to show. Controls that cannot act are hidden or disabled with a reason. A folder does not show "Firmware: Unknown".
- [ ] Result: the first launch leads to one action.
- [ ] Unit: tests for each state of each region.
- [ ] Live: the empty-state, no-device and narrow-window scenes and specs pass.
- [ ] Perf: none.
- [ ] Owner review before merge.

## U7. feat(app): the new visual style and the extra themes

- [ ] Depends on: U6.
- [ ] Files: `app/src/styles/`, `app/src/styles/themes/`, `app/src/icons.tsx`, the shots scenes.
- [ ] Change: apply the D4 style and add the themes the owner picked. The new style becomes the default theme. Today's palette stays as a theme only if the owner wants it.
- [ ] Result: the app matches the D4 screenshots.
- [ ] Unit: the contrast check passes for every theme in light and dark, with an empty known-failures list.
- [ ] Polish: the full polish bar passes in every theme, light and dark, and the PR lists how it applied Refactoring UI.
- [ ] Live: `pnpm shots` for every theme in light and dark. Side-by-side images against the D4 screenshots.
- [ ] Perf: the latency probe is within 5% of U6.
- [ ] Owner review before merge.

## U8. refactor(app): delete the old components and styles

- [ ] Depends on: U7.
- [ ] Files: components and styles that no region imports, `app/e2e/COVERAGE.md`.
- [ ] Change: delete the dead code. Run `pnpm depcruise` and the TypeScript compiler to find it.
- [ ] Result: no change in behaviour or look.
- [ ] Unit: `pnpm test` and `pnpm typecheck` pass.
- [ ] Live: `diff.mjs` reports zero changed scenes. Every row of `COVERAGE.md` has a passing spec.
- [ ] Perf: none.
- [ ] Records: move the F24 and F23 rows from [roadmap.md](roadmap.md) to the archive.

## What stays unproven

- Whether the result is good. Only the owner's judgment at the D3, D4 and U2 to U7 gates decides that. The task script proves fewer clicks and less scrolling, not taste.
- How the new layout renders in the macOS and Linux webviews. Check U2 and U7 on the linked Mac. Linux checks stay deferred (D15).
- The 2020 on a real device. U4 and U5 use the 2020 fake only.
