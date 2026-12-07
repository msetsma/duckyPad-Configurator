# Archive: decisions of the parallel wave of 2026-12-07

The owner was away and asked the agents to decide for themselves and record each decision with its reason. History, not current guidance; the live docs describe the result.

Work items, each built in its own thread and branch, then merged into `feat/parallel-roadmap-work-items`: F2 slices 4.3 (rest), 4.4, 4.5, 4.6, 4.7, and F13's headless `push`.

## Orchestration

| Decision | Why |
|---|---|
| Run F2 slices 4.3 to 4.7 and F13 `push` side by side | `docs/roadmap.md` listed exactly these as able to start now and in parallel. |
| Leave out 4.8 to 4.10, F14 and F12's pending model run | 4.8 to 4.10 come after 4.3 to 4.7 in the slice order. F14 needs a firmware fork and owner answers. F12's run is a headless `claude -p` run the owner starts. |
| One integration branch and one PR, not one PR per item | The owner asked for one PR. It also avoids stacked PRs (owner rule). |
| Unify on 4.6's text sender (`app/src/editor/textSender.ts`, `pendingText.ts`) and remove 4.5's `pendingEdits.ts` | 4.5 and 4.6 each built a store for typed text that is not sent yet. 4.6's store already keyed key names, ran one command at a time, gave in-flight text to the flush and resent refused text. Two stores would race. |
| One `select_key` path in the fake core | 4.4, 4.5 and 4.6 each handled `select_key` in the fake. One path builds one key panel for the grid, the key settings and the script editor, as the real core does. |

## Slice 4.3, profile edits (rest)

| Decision | Why |
|---|---|
| New core command `move_profile_to {source, target}` | Drag and "Move to position" take one round trip and one state, not up to 40 swaps. The move reuses Tk's `shift_up` and `shift_down`, so Tk's order rules hold. |
| The command selects `source` first | A tab that is not selected can be dragged without two racing commands, and the moved profile ends up selected. |
| "Select the previous row after removing the last" lives in the core process editor, not in `profile_list_flow` | Owner answer 6.3 asks for it in the new UI; D16 forbids Tk changes. |
| Pointer events, not HTML drag and drop | On Windows the Tauri webview takes HTML drag and drop for file drops. |
| Alt+arrow keys and Alt+Home/End move a tab | Edge case PR-17 names Alt+Left/Right; the tabs component ignores Alt keys. |
| "Move to position" takes a 1-based number | It is the profile number on the device. |

## Slice 4.4, key grid edits

| Decision | Why |
|---|---|
| Pointer events instead of HTML5 drag and drop | WebKitGTK has none (edge-cases.md). |
| Click selects, drag moves | Tk selects on press; the end state is the same. |
| Arrow keys move the focus; Enter or Space selects; M carries a key | G16 to G18 and D10 (keyboard use). |
| A carry or an undo ends when its slot leaves the screen | The core accepts only shown slots (B82). |
| Undo stays in the page and sends the last swap back as a second `move_key` | No core change; it covers the last swap only. |
| Rotate is a two-state button | `config.txt` stores only two layouts (KY-16). |
| Module page buttons follow `State.editable` | The core refuses every edit before a load. |

## Slice 4.5, key settings

| Decision | Why |
|---|---|
| The name is sent after a 0.5 s pause, on Enter on a 2020, and on blur | `core-protocol.md` asks for one send per pause in typing; Tk sent on every keystroke. |
| Leaving the name box sends the name without the page's reply lock | With the lock, the click that moved the focus was dropped. |
| The page does not enforce the name length; a fit line shows what the core stores | As in Tk the core cleans the name; the edge-case rule is that the core decides. |
| The key colour swatch works while Custom key color is off | Tk's `pick_key_color` acts on any named key and turns the custom colour on. |
| A name refused because an operation just started is held again and shows no error | A name typed just before closing is not lost. |

## Slice 4.6, script and header editor

| Decision | Why |
|---|---|
| CodeMirror 6, versions pinned exactly | D18 names CodeMirror for the script editor. |
| Line numbers, no wrapping | Owner decision 6.13. |
| 0.5 s pause for the script and the header | One pause for every text box. |
| Tab moves the focus out of the box | Keyboard use (D10). |
| Every way of closing the header window stores the text | The text is stored every 0.5 s anyway. |
| The script box remounts after every command | It always shows the core's current text, also after a drag swap (4.4). |

## Slice 4.7, import, export and links

| Decision | Why |
|---|---|
| The core opens links and folders (`open_link`, `open_app_folder`), not the Tauri shell | One place for the Linux "root cannot open a browser" notice; no Rust change. |
| The new commands are edits that need nothing loaded | Links and Backups are always available in Tk. |
| `PROTOCOL` stays at 3 | Only new commands were added; an older core answers them with `bad_message`. |
| Export asks for the folder in the page | Tk keeps the picker open when the folder dialog is cancelled (I6). |
| Import selects the imported profile | Owner decision PR-19, 6.4. |
| The update notice is a dot on More plus a menu item | Edge case DV-11. |

## F13, headless `push`

| Decision | Why |
|---|---|
| The device becomes equal to the folder, as Save does | The safety rules stay in one place and unchanged. |
| Paths the device load skipped stay protected (B4) | Data-loss rule. |
| A folder without a user header keeps the device's header | A missing file must not silently delete the header. |
| Without `--yes`, the data-guarding questions answer No, and a refused stale-key question stops the push | Headless runs must not lose data by default. |
| No model guess, no folder fallback, several matching pads refused | A push must reach exactly the pad meant. |
| The firmware gate cannot be overridden | Compatibility rule. |
| No network calls | Fast and works offline. |
| `--to-folder` for local targets | It is the existing local-folder mode, and tests run the real file adapters end to end. |
| Not in the frozen builds yet | It runs from source for now. |
| F13 recorded as shipped | Its app work is complete; the device run is owed in `tech-debt.md` §2. |

## Review fixes (PR #156)

| Decision | Why |
|---|---|
| A push stops before any device step (exit 2) when the folder load left out a key file, a profile folder or a line; `--allow-skipped` goes on and keeps the left-out key's four files and folders on the pad | Before the fix, Save deleted such a key from the pad with no question and reported Done. Refusing by default shows the user that the pad would differ from the folder. |
| Files the app never reads (`keymaps/`, `state_dpp.sps`, notes) do not stop a push | B4 already keeps the pad's copies; refusing them would block every normal folder. |
| An empty `user_header.txt` clears the header; only a missing or unreadable one keeps the pad's | The docs promised this; emptying the file is how a user clears the header. |
| A package's `__main__` is named with its package in the import allowlists | A bare `__main__` also allowed the MCP server and core process entries to reach app data. |
| A remounted script box starts from the held text | Text typed while a reply was due was sent to the core but not shown. |
| The fake core keeps scripts by profile name and carries them over rename, duplicate and remove | Every edit replaces the profile object, so object identity cannot be the key. |
| Undo of Remove key becomes open checklist row K10 in slice 4.10 | It is in F2 scope (edge-cases decision 8, KY-7, KY-17) and had no row. |
| "Fetch Latest" stays in the More menu only; the header panel gets "StdLib Docs" | The More menu shows the fetch result question. |
