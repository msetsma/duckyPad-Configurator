# F24 D3: layout prototypes

The first half of step D3 of [plan-f24-ux-overhaul.md](../../../plan-f24-ux-overhaul.md): two layouts in neutral grey, both takes on direction A (the script is the screen) with direction D's separate Device and Settings rooms, as the owner picked at the D2 gate. The owner uses both and picks one (owner gate 1). The style and themes come after that pick.

This folder is throwaway. `app/src` never imports it, and nothing here is production code.

## Open it

Open `index.html` in a browser. It needs no server and no build. The bar at the top switches between the two layouts and resets the data. The page follows the system's light or dark setting.

The data is the fake backend's 30-profile tree (`fakeTree(30)`, the one the task script loads for J10 and J11), written by `node app/shots/export-fixture.mjs` into `fixture.js`. The export adds what the fake tree lacks: knob actions on Spotify, Premiere, Discord and Shortcuts, J4's 30-line script on Shortcuts key 1, and four snippets. Run the export again when `fake-tree.ts` changes.

## What both layouts share

- **Rooms (direction D).** A slim rail on the left: Edit, Device and Settings. The Edit room has no device controls. The Device room holds what F8's design gives it: the pad copies, Connect, New pad copy, Rename, Open folder, firmware, flashing, backups and the library folder.
- **The editor owns the screen.** Picking a key or a knob puts the cursor at the end of its script (J1: one click). The editor takes the full height; a 30-line script fits at 1920 by 1080 and at 960 by 1080, with room for about 40 lines (J4).
- **One strip above the editor**: the key's name, colour, Allow abort, Don't repeat, On press and On release, Add action and a key menu (Copy to profile, Remove). No tiles, no tabs.
- **One command bar (Ctrl+K)** for the action builder, the snippets and Go to profile. It inserts at the cursor. Typing `ctrl+shift+v` offers that shortcut; any other text offers Type "text". Ctrl+P opens a profile.
- **Problems list.** Every script error of every profile, one row each. One click opens the key with the failing line selected (J8).
- **F8's status bar**: the copy's name, the connection (Connect while offline), "N unsaved", the Deploy line ("Pad not connected", "Not deployed (N profiles)", "On the pad"), Save and Deploy. Save is the accent button while there are unsaved edits; Deploy is the accent while the saved copy is not on the pad. Ctrl+S saves. Deploy saves first, then shows the Deploy preview.
- **Marks**: a dot on each profile and key that differs from the saved copy, a red count or "!" on each one with an error. The look of both is D3's style step.
- **Profile settings** open from the profile's name above the editor: background colour, Dim unused keys, Landscape.
- **The user header** is an entry at the top of the profile list and opens in the same editor (J16).
- The prototype starts offline, as F8's launch does: editing works, Deploy waits for Connect.

## Layout 1: Explorer

A text tree beside the editor, after VS Code and Zed. Each profile expands to its 20 keys and 6 knob actions, one row each, with the key's name and a reading of its script ("Ctrl+C", "Vol +", "“Paste”"). Picked keys open as editor tabs, so moving between a few keys in different profiles is one click.

- Strong at: J3 and J9 across profiles (every key of every expanded profile is one click away), J10 (one click expands a profile and shows every action as text), switching back and forth with tabs.
- Weak at: a sense of where a key sits on the pad, and drag to move (J15): a list has no pad to drag on. The pad drawing would come back as a toggle if the owner picks this layout.
- Guides followed: Designing Interfaces (master-detail, the tree as outline), About Face (tabs for experts who return daily), Laws of UX (Hick's law: one list, one command bar instead of tiles), Don't Make Me Think (one name per thing: a row reads as "number, name, what it does").

## Layout 2: Pad navigator

A profile list over a drawn pad, beside the editor, after Input Remapper and the ZMK keymap-editor. Each keycap shows the key's name and a reading of its script; each knob lists its turn right, turn left and push actions. The pad is realistic by default with a Flat toggle, as the owner asked at D2. Drag a cap onto another slot to move or swap it (J15).

- Strong at: J10 and J6 (the pad reads as the profile, knobs included), J15, a sense of the device.
- Weak at: long names and long scripts on a 58-pixel cap (the reading is cut), and the profile list gets a third of the column, so with 30 profiles it scrolls.
- Guides followed: Apple HIG (sidebar, then content), Norman's signifiers (the pad looks like the pad you press), Rauno Freiberg (the cap is the hit target, the whole cap, and a pick answers at once), NN/g heuristics (status: the marks and errors sit on the caps).

## The jobs in the prototypes

Counted by hand on the prototype at both window sizes. The task script measures the real app in B2; these counts show what each layout aims for.

| Job | Target | Layout 1 | Layout 2 |
|---|---|---|---|
| J1 change what one key does | 1 click | 1 | 1 |
| J4 read a 30-line script | 30 of 30 | 30 of 30 | 30 of 30 |
| J2 save | 1 click (F8) | 1 (or Ctrl+S) | 1 (or Ctrl+S) |
| Deploy (new, F8) | 2 clicks | 2 | 2 |
| J3 edit a key in another profile | 2 clicks | 2 | 2 |
| J7 add a media key with the builder | 3 clicks | 3 | 3 |
| J6 set a knob's name and script | 2 clicks | 2 | 2 |
| J8 fix an error in another profile | 2 clicks | 1 | 1 |
| J10 read a profile | 1 click | 1 (as text) | 1 (on the pad) |
| J5 rename a key | 2 clicks | 2 | 2 |
| J9 copy a key to another profile | 4 clicks | 3 | 3 |
| J11 pick a profile among 30 | 2 clicks, 4 presses | 2 and 4 (filter), or Ctrl+P | 2 and 4 (filter), or Ctrl+P |
| J12 add a profile | 1 click plus the name | 1, no name asked yet | 1, no name asked yet |
| J13 connect the pad | 1 click, one Connect on screen | 1 | 1 |
| J14 open the backups | 3 clicks, device view | 2 | 2 |
| J15 move a key by drag | 1 drag | none (no pad) | 1 |
| J16 edit the user header | 1 click | 1 | 1 |
| J17 profile colour and Dim unused | 4 clicks | 3 or 4 | 3 or 4 |
| J18 start a firmware update | 2 clicks, device view | 2 | 2 |

## What the prototypes leave out

- The expansion module's channels, landscape drawing details, the 2020's 15-key layout, profile reorder, Import and Export, the key clipboard's paste, and undo beyond the browser's own text undo.
- Real compile errors: the check is the fake core's toy check (an unknown first word on a line).
- Every dialog that F8 keeps (Connect's "pad changed" question, Delete profiles at Deploy). The Deploy preview here lists the changed profiles only.
- The style. Grey on purpose: the owner judges the layout first.
