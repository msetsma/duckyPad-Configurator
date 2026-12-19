# F24 D1: jobs, targets and today's baseline

This page lists the jobs the new layout must serve, ranked by how often the owner does them, with a measurable target for each and today's numbers beside it. It is step D1 of [plan-f24-ux-overhaul.md](../../archive/plan-f24-ux-overhaul.md). The owner approves the ranking and the targets before D2 and D3 use them.

## How the numbers are measured

The task script `app/shots/tasks.spec.ts` drives each job in the new app against the fake backend. Run it from `app/` with `pnpm shots --tasks`. It writes `app/shots-out/tasks.md` and `tasks.json`.

- **Clicks** and **key presses** are the input the job takes from its start state. Typing counts one press per character. A shortcut such as `Ctrl+End` counts as one press.
- **Scrolls** counts the controls whose centre was off screen or covered when the job had to click them.
- **Lines in view** (J4 only) counts the lines of a 30-line script that are fully visible, with no scroll, right after the key is selected.
- Each job runs at 1920 by 1080 (the app full screen on a 1080p monitor) and at 960 by 1080 (the app in half of that screen). The owner chose these sizes on 2026-12-15.
- A drag counts as one click.
- Each job names its controls by role and accessible name, as the e2e specs do. A redesign that keeps those names keeps the script working. A redesign that changes a step, such as putting the cursor in the script when a key is selected, edits that job's steps in the same PR.

Two latency probes run in the page, 20 samples each at 1920 by 1080:

- **Key to editor**: from a click on a key until the On Press editor is editable and shows that key's script.
- **Profile to pad**: from a click on a profile until the pad's heading names it and its key 1 shows that profile's label.

The fake backend replies with no delay, so the probes measure the page's own work (state update, React render, CodeMirror), not the round trip to the core process. A probe polls once per animation frame and adds one frame for the paint, so its resolution is one frame (16.7 ms at 60 Hz). Today's 45 ms is about three frames.

The baseline below comes from two runs on 2026-12-15 on branch `feat/f24-d1-d2`, which has no app changes over `master`. Both runs passed all 37 tests and gave the same counts.

## Ranked jobs

The owner approved this ranking and the J1 and J4 targets on 2026-12-15, and added J15 to J18. Targets apply at both sizes unless the row says otherwise. "No scroll" means 0 scrolls at both sizes.

| Rank | Job | Start state | Target | Today, 1920x1080 | Today, 960x1080 |
|---|---|---|---|---|---|
| 1 | J1. Change what one key does: add a line to its script | Folder open, profile shown, no key selected | 1 click (selecting the key puts the cursor in its script), no scroll | 2 clicks, 9 presses, 0 scrolls | 2 clicks, 9 presses, 0 scrolls |
| 2 | J4. Read a 30-line script | As J1, key 1 holds 30 lines | All 30 lines in view | 18 of 30 lines in view | 18 of 30 lines in view |
| 3 | J2. Save the change | J1 done | 1 click (Save or Ctrl+S; a pad copy has no Save preview), from F8's design | 2 clicks (Save, then Save in the preview) | 2 clicks |
| 4 | J3. Edit a key in another profile | Folder open on the first profile | 2 clicks, no scroll | 3 clicks, 9 presses | 3 clicks, 9 presses |
| 5 | J7. Add an action with the action builder (a media key) | Folder open, no key selected | 3 clicks, no scroll; the action goes in at the cursor | 4 clicks | 4 clicks |
| 6 | J6. Set a knob action (name and script) | Folder open, no knob selected | 2 clicks, no scroll; the knob's action shows on the pad | 3 clicks, 13 presses | 3 clicks, 13 presses |
| 7 | J8. Find and fix a script error in another profile | Error in key 1 of the second profile, first profile shown | 2 clicks (one click on the error opens the key at the failing line), no scroll | 3 clicks, 4 presses | 3 clicks, 4 presses |
| 8 | J10. Read what each key and knob of a profile does | 30 profiles, Discord (17 assigned keys) not shown | 1 click (open the profile); every assigned key and knob shows a hint of its action | 18 clicks (one per key) | 18 clicks |
| 9 | J5. Rename a key | Folder open, no key selected | 2 clicks, no scroll (keep) | 2 clicks, 7 presses | 2 clicks, 7 presses |
| 10 | J9. Copy a key to another profile | Folder open, no key selected | 4 clicks, no scroll | 5 clicks | 5 clicks |
| 11 | J11. Pick a profile among 30 | 30 profiles, first one shown | 2 clicks, 4 presses (keep) | 2 clicks, 4 presses | 2 clicks, 4 presses |
| 12 | J12. Add a profile | Folder open | 1 click plus the name (keep) | 1 click, 6 presses | 1 click, 6 presses |
| 13 | J13. Connect the pad | Launch, a Pro plugged in | 1 click (keep); one Connect control on screen, not two | 1 click | 1 click |
| 14 | J14. Open the backups | Folder open | 3 clicks or fewer, from the device view; no firmware or flash control next to Save | 3 clicks (More, Backups, OK) | 3 clicks |
| 15 | J15. Move a key by drag | Folder open, key 1 assigned, slot 6 empty | 1 drag (keep) | 1 drag | 1 drag |
| 16 | J16. Edit the user header | Folder open | 1 click plus the text (keep) | 1 click, 11 presses | 1 click, 11 presses |
| 17 | J17. Set a profile's background colour and turn off Dim unused keys | Folder open, no key selected | 4 clicks or fewer, no scroll | 4 clicks, 8 presses | 4 clicks, 8 presses |
| 18 | J18. Start a firmware update | A Pro connected, an update available | 2 clicks or fewer, from the device view, not next to Save | 1 click (the status bar button next to Save) | 1 click |
| 19 | J19. Deploy the saved copy to the pad (new with F8) | J2 done, the pad connected | 2 clicks (Deploy, then Deploy in the preview), from F8's design | No Deploy today | No Deploy today |

At 960 by 1080 the counts match the full screen: the window is tall enough that no control needs a scroll today. The editor still shows only 18 of 30 lines at both sizes, because it sits under the key's name, colour, flags and the action tiles.

### Latency

| Probe | Target | Run 1, median / p90 | Run 2, median / p90 |
|---|---|---|---|
| Key to editor | At or below the baseline median in B2; within 5% in B1 and B3 | 45.9 / 54.5 ms | 45.6 / 51.6 ms |
| Profile to pad | Same | 46.3 / 46.7 ms | 45.8 / 47.1 ms |

The median moved by up to 0.5 ms between the two runs, about 1%. A single run can be off by a frame, so a PR compares the median of two runs.

## What the numbers show

- The script editor is the weak spot. A 30-line script shows 18 lines at both sizes, because the editor sits last in the Key tab.
- Every editing job spends a click to put the cursor in the editor after the key is selected.
- Reading a profile costs one click per key, because the pad shows names only.
- Update firmware takes one click, but that button sits next to Save. The target moves it to the device view.
- The other jobs already take few clicks. Their targets keep today's count, so a redesign must not make them worse.

## What the task script does not measure

- Taste and clarity. The owner judges those at the D3 gates.
- Facts of the layout that are not a job: today Open folder and Connect each appear twice on the empty screen, and Update firmware and Flash a file sit next to Save in the status bar. J13, J14 and J18 carry targets for them.
- The real core process and a real pad. The fake backend has no load time and writes nothing. J18 stops at the first firmware question and flashes nothing.
- J10's target needs the script to change when B2 adds the pad hints: a key whose hint shows on the pad then costs no click. B2 makes that change and keeps today's number as the baseline.

## Owner decisions (D1 gate, 2026-12-15)

1. Ranking: approved as listed. Editing scripts is the main job.
2. Targets: J1 (1 click to a cursor in the script) and J4 (a 30-line script fully in view) approved.
3. Window sizes: the app must work on a 1080p monitor, full screen (1920 by 1080) and in half of the screen (960 by 1080). The owner runs a 4K monitor. These replace 1280 by 800 and 900 by 640.
4. Added jobs: J15 move a key by drag, J16 edit the user header, J17 profile colour and options, J18 start a firmware update.
5. J2 (Save) keeps no target until F8's design is written.

## Targets from F8's design (2026-12-15)

F8's design ([plan-f8-offline-save-deploy.md](../../archive/plan-f8-offline-save-deploy.md#what-f24-gets-from-this-design)) set J2 to 1 click and added J19, Deploy, at 2 clicks. `tasks.spec.ts` keeps today's J2 steps and gets J19 in F8's step S4, which adds Deploy to the app: until then the app has no Deploy to drive.
