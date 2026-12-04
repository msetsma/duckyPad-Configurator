# Phase 0: layout mockups

**Goal:** the owner picks one new layout before any UI code is written.

## Input

- The feature checklist: every feature of today's UI, without its placement. Sources: [user-flows.md](../user-flows.md), the Tk modules under `dpconfig/entrypoints/tk`, and the research inventory ([research.md](research.md) §3).
- Both models: a duckyPad Pro (20 keys, 2 encoders, up to 4 expansion modules of 8 channels) and a duckyPad 2020 (15 keys, no encoders, no expansion). The layout must show a 2020 without empty Pro parts.
- Light and dark theme.

## Work

1. Write the feature checklist as `feature-checklist.md` in this folder. Each row: the feature, where the rule lives in the code, and the phase 4 slice that delivers it.
2. Make 2 or 3 clearly different layouts as static HTML pages (no backend), each in light and dark, each with a Pro and a 2020 view. Show at least: the profile list, the key grid with encoders and expansion channels, the key settings, the script editor with one error line, and Connect and Save with their status.
3. The owner compares them and picks one, or asks for a mix.
4. Record the choice here. The editor scope and the keyboard goals are decided: D9 and D10 in [README.md](README.md) §1. The mockups follow them: a plain script editor with the error line marked, and a visible keyboard focus on the key grid.

## Done when

- The owner has picked a layout.
- `feature-checklist.md` exists, and every row has a place in the chosen layout.

## Not in this phase

Real data, a backend, or production UI code. The mockup pages are throwaway.

## Result

- **2026-12-04:** the owner picked layout B, [mockups/b-device-centric.html](mockups/b-device-centric.html): the pad drawn large in the centre, with the key editor opening in a panel. Layouts A (three panes) and C (compact list and detail) were deleted.
- Before more UI work, the owner asked for three follow-ups:
  - a todo list for drawing both pads accurately ([device-drawing.md](device-drawing.md)), for later;
  - better dark-mode contrast and coloured knobs in mockup B;
  - a list of edge cases ([edge-cases.md](edge-cases.md)), starting with how the profile strip at the top holds many profiles.
- The follow-ups are done (#118).
- **2026-12-04:** the owner decided the edge cases ([edge-cases.md](edge-cases.md) §6). The script editor shows line numbers with wrapping off, and Connect and Save move to a bottom bar under the pad.
