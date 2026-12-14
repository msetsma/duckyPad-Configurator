# F24 D1: jobs, targets and today's baseline

This page lists the jobs the new layout must serve, ranked by how often the owner does them, with a measurable target for each and today's numbers beside it. It is step D1 of [plan-f24-ux-overhaul.md](../../plan-f24-ux-overhaul.md). The owner approves the ranking and the targets before D2 and D3 use them.

## How the numbers are measured

The task script `app/shots/tasks.spec.ts` drives each job in the new app against the fake backend. Run it from `app/` with `pnpm shots --tasks`. It writes `app/shots-out/tasks.md` and `tasks.json`.

- **Clicks** and **key presses** are the input the job takes from its start state. Typing counts one press per character. A shortcut such as `Ctrl+End` counts as one press.
- **Scrolls** counts the controls whose centre was off screen or covered when the job had to click them.
- **Lines in view** (J4 only) counts the lines of a 30-line script that are fully visible, with no scroll, right after the key is selected.
- Each job runs at 1280 by 800 and at 900 by 640.
- Each job names its controls by role and accessible name, as the e2e specs do. A redesign that keeps those names keeps the script working. A redesign that changes a step, such as putting the cursor in the script when a key is selected, edits that job's steps in the same PR.

Two latency probes run in the page, 20 samples each at 1280 by 800:

- **Key to editor**: from a click on a key until the On Press editor is editable and shows that key's script.
- **Profile to pad**: from a click on a profile until the pad's heading names it and its key 1 shows that profile's label.

The fake backend replies with no delay, so the probes measure the page's own work (state update, React render, CodeMirror), not the round trip to the core process. A probe polls once per animation frame and adds one frame for the paint, so its resolution is one frame (16.7 ms at 60 Hz). Today's 45 ms is about three frames.

The baseline below comes from two runs on 2026-12-14 at commit `0a56bff1` (branch `feat/f24-d1-d2`, which has no app changes over `master`). Both runs passed all 29 tests and gave the same counts.

## Ranked jobs

The ranking is an estimate from [user-flows.md](../../user-flows.md), the F24 row in [roadmap.md](../../roadmap.md) and the fact that the owner uses a duckyPad Pro. **The owner confirms or reorders it at the D1 gate.**

Targets apply at 1280 by 800 unless the row says otherwise. "No scroll" means 0 scrolls at both sizes.

| Rank | Job | Start state | Target | Today, 1280x800 | Today, 900x640 |
|---|---|---|---|---|---|
| 1 | J1. Change what one key does: add a line to its script | Folder open, profile shown, no key selected | 1 click (selecting the key puts the cursor in its script), no scroll | 2 clicks, 9 presses, 0 scrolls | 2 clicks, 9 presses, 1 scroll |
| 2 | J4. Read a 30-line script | As J1, key 1 holds 30 lines | All 30 lines in view at 1280x800; at least 15 at 900x640 | 9 of 30 lines in view | 0 of 30 lines in view |
| 3 | J2. Save the change | J1 done | **Pending F8.** F8 splits Save into Save (local copy) and Deploy (device). The target is set when F8's design is written. | 2 clicks (Save, then Save in the preview) | 2 clicks |
| 4 | J3. Edit a key in another profile | Folder open on the first profile | 2 clicks, no scroll | 3 clicks, 9 presses, 0 scrolls | 3 clicks, 9 presses, 1 scroll |
| 5 | J7. Add an action with the action builder (a media key) | Folder open, no key selected | 3 clicks, no scroll; the action goes in at the cursor | 4 clicks, 0 scrolls | 4 clicks, 1 scroll |
| 6 | J6. Set a knob action (name and script) | Folder open, no knob selected | 2 clicks, no scroll; the knob's action shows on the pad | 3 clicks, 13 presses, 0 scrolls | 3 clicks, 13 presses, 1 scroll |
| 7 | J8. Find and fix a script error in another profile | Error in key 1 of the second profile, first profile shown | 2 clicks (one click on the error opens the key at the failing line), no scroll | 3 clicks, 4 presses, 0 scrolls | 3 clicks, 4 presses, 1 scroll |
| 8 | J10. Read what each key and knob of a profile does | 30 profiles, Discord (17 assigned keys) not shown | 1 click (open the profile); every assigned key and knob shows a hint of its action | 18 clicks (one per key) | 18 clicks |
| 9 | J5. Rename a key | Folder open, no key selected | 2 clicks, no scroll (keep) | 2 clicks, 7 presses, 0 scrolls | 2 clicks, 7 presses, 0 scrolls |
| 10 | J9. Copy a key to another profile | Folder open, no key selected | 4 clicks, no scroll | 5 clicks, 0 scrolls | 5 clicks, 0 scrolls |
| 11 | J11. Pick a profile among 30 | 30 profiles, first one shown | 2 clicks, 4 presses (keep) | 2 clicks, 4 presses | 2 clicks, 4 presses |
| 12 | J12. Add a profile | Folder open | 1 click plus the name (keep) | 1 click, 6 presses | 1 click, 6 presses |
| 13 | J13. Connect the pad | Launch, a Pro plugged in | 1 click (keep); one Connect control on screen, not two | 1 click | 1 click |
| 14 | J14. Open the backups | Folder open | 3 clicks or fewer, from the device view; no firmware or flash control next to Save | 3 clicks (More, Backups, OK), 0 scrolls | 3 clicks, 0 scrolls |

### Latency

| Probe | Target | Run 1, median / p90 | Run 2, median / p90 |
|---|---|---|---|
| Key to editor | At or below the baseline median in B2; within 5% in B1 and B3 | 45.7 / 54.1 ms | 45.5 / 53.3 ms |
| Profile to pad | Same | 44.6 / 46.7 ms | 46.1 / 47.1 ms |

The median moved by up to 1.5 ms between the two runs, about 3%. That is inside the 5% the plan allows, so a 5% check is usable, but a single run can be off by a frame. A PR compares the median of two runs.

## What the numbers show

- The script editor is the weak spot. A 30-line script shows 9 lines at 1280 by 800 and none at 900 by 640, where the editor sits below the fold of the inspector. Every editing job (J1, J3, J6, J7, J8) needs a scroll at 900 by 640.
- Every editing job spends a click to put the cursor in the editor after the key is selected.
- Reading a profile costs one click per key, because the pad shows names only.
- The other jobs already take few clicks. Their targets keep today's count, so a redesign must not make them worse.

## What the task script does not measure

- Taste and clarity. The owner judges those at the D3 gates.
- Facts of the layout that are not a job: today Open folder and Connect each appear twice on the empty screen, and Update firmware and Flash a file sit next to Save in the status bar. J13 and J14 carry targets for them.
- The real core process and a real pad. The fake backend has no load time and writes nothing.
- J10's target needs the script to change when B2 adds the pad hints: a key whose hint shows on the pad then costs no click. B2 makes that change and keeps today's number as the baseline.

## Questions for the owner (D1 gate)

1. Is the ranking right? In particular, do you edit scripts more often than you rename keys, set knob actions or copy keys?
2. Are the targets the right bar? The two that drive the layout are J1 (selecting a key puts the cursor in its script, 1 click) and J4 (a 30-line script fully in view at 1280 by 800).
3. Is 900 by 640 the right small window, or should D3 aim at a different minimum size?
4. Are any jobs missing? Candidates left out: reorder keys by drag, edit the user header, change profile colours and options, update firmware.
5. J2 (Save) waits for F8's design. Is it right to leave its target open until then?
