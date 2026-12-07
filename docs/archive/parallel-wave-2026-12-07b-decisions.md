# Archive: decisions of the second parallel wave of 2026-12-07

## Slice 4.8, local Save

The owner was away; the agent decided and recorded each choice. History, not current guidance.

| Decision | Why |
|---|---|
| The page adds no Save check or question of its own; it sends `save` and shows the core's questions in the existing question dialog | Edge-case rule: the UI never moves a core check into its own code. The core already asks every Save question in Tk's order, tested in Python (`test_operations.py`). |
| Save is on while `State.editable` and the page is idle, also with zero profiles or with too many | B1 (Tk: off until a load). PR-5: an empty model is valid. The core refuses too many profiles (B4). |
| Device targets are not blocked in the page | Connect stays off until 4.9, so only a local folder can be loaded. The core's Save is the same for every target. |
| Ctrl+S and Cmd+S (B24) are done here, not in 4.10 | The kickoff named the shortcut. 4.10's thread covers the close guard, the window size and K10. |
| The shortcut does nothing while a dialog of the page is open (rename, move, export picker, header editor), but always blocks the browser's "Save page as" | Such a dialog holds an edit that is not in the model yet. A Save under it would write without that edit. |
| Key repeat of the shortcut is ignored | Holding the keys must not send a second Save, which the core would refuse with an error card. |
| New `State.target_unknown` (core change), `PROTOCOL` stays 3 | DV-29 and DV-31 ask for an error state after a sync that failed part way. Without the flag the page could only guess from status text. An older page ignores an extra field, so no peer breaks. |
| While `target_unknown`, the status line says "Save did not finish" with a red dot and "The folder (or the duckyPad) may hold old and new files. Save again." | The core's dialog already says why. The line says what to do, and it stays until a Save ends well (B144). |
| After a Save the status line keeps the core's last line ("Done!", "Save cancelled", "Save FAILED!") under the target, until `unsaved` changes | B17 and DV-35 want "Done!" shown. Tk keeps the line forever. Once the next edit makes the model unsaved, "Done!" would mislead. |
| A last line that ends in "..." is not shown as the outcome | Every in-progress status in the core ends in "...". B25 before the sync leaves one ("Writing ..."). DV-31 says not to copy that stale line. |
| The client records the finished operation (`CoreView.finished`) when `State.operation` goes back to null | The status texts arrive during the operation. The page needs them after it, and a reload starts empty, as it should. |
| Long question texts scroll inside the dialog; the title and buttons stay in view | WN-18: Save's lists (skipped paths, old key files, long names) can run past the window. |
| Warning questions keep No as the first button, which gets the focus | DV-23: Enter must not delete. A test checks the focus and Enter. |
| The fake core's Save lives in `app/src/transport/fake-save.ts`, with `saveSetup` for skipped paths, old key files and a failing sync | It keeps `fake.ts` small. Tests and a browser session can reach every question and outcome without a real target. |
| The fake asks "Delete profiles?" from the names the target held at the load or the last Save | It behaves like the real plan. Removing a profile in the page leads to the question with no test hook. |
| The fake does not raise the 2020 dropped-keys question or the link refusal | Its sample profiles have no hidden keys and no links. The page shows these like any other warning or error, and Python tests cover their order. |
| The UI control for the kept backup count (B23) is left open | It is a new setting with its own design, not part of showing Save's questions. The prune already runs in the core after every finished Save. |
