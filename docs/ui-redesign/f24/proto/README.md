# F24 D3: the layout prototype

Step D3 of [plan-f24-ux-overhaul.md](../../../archive/plan-f24-ux-overhaul.md). It started as two layouts in neutral grey, both takes on direction A (the script is the screen) with direction D's separate Device and Settings rooms. At owner gate 1 (2026-12-15) the owner picked the **Pad navigator** over the Explorer, and asked for five changes, now in: the pad drawn as the hardware, a collapsible Problems panel, resizable panes, and the Explorer's editor tabs with split editor groups, as a code editor has. The style step then gave it the Soft style and twelve published themes (One, Catppuccin, Tokyo Night, Gruvbox and more) with their light versions, picked in the top bar or in Settings. At gate 2 (2026-12-15) the owner picked Soft, every theme, Catppuccin Mocha as the default and a pad tinted by the theme; [style.md](../style.md) has the decisions.

This folder is throwaway. `app/src` never imports it, and nothing here is production code.

## Open it

Open `index.html` in a browser. It needs no server and no build. **Reset data** at the top drops every edit and resets the pane sizes. The top bar also picks the theme (duckyPad, One, Catppuccin, Tokyo Night, Gruvbox, Dracula, Solarized, Rosé Pine, GitHub, Everforest, Cobalt2, Nord) and light, dark or Auto, which follows the system. It opens in Catppuccin Mocha.

Files: `themes.data.mjs` holds the published palettes and their role maps, `themes.mjs` writes `themes.css` (base and semantic tiers; run `node themes.mjs` here after a change), `tokens.css` holds the component tier and the shared scales, `proto.css` the layout, `soft.css` the style's shape, `appearance.js` the pickers, `header.js` the user header, `proto.js` the rest.

The data is the fake backend's 30-profile tree (`fakeTree(30)`, the one the task script loads for J10 and J11), written by `node app/shots/export-fixture.mjs` into `fixture.js`. The export adds what the fake tree lacks: knob actions on Spotify, Premiere, Discord and Shortcuts, J4's 30-line script on Shortcuts key 1, and four snippets, and a user header with three functions and four keys that call it. Run the export again when `fake-tree.ts` changes.

## The layout

- **Rooms (direction D).** A slim rail on the left: Edit, Device and Settings. The Edit room has no device controls. The Device room holds what F8's design gives it: the pad copies, Connect, New pad copy, Rename, Open folder, firmware, flashing, backups and the library folder.
- **The pad column**: the profile list over the drawn pad. The pad is drawn as the app draws it (`app/src/styles.css`, `PadSide.tsx`): 4 by 5 keys in portrait, the case's right column with USB-C, knob 1 and knob 2, the square 128 by 128 OLED and the minus and plus buttons. Portrait is the default. **Rotate** turns the case a quarter to the left for a landscape profile and keeps each cap's text and the OLED upright, as the app does. **Flat** shows the keys as plain tiles. Each cap shows the key's name and a reading of its script; the OLED shows the profile and the picked key. Below the pad, each knob lists its turn right, turn left and push actions. A drawn knob picks its turn-right action. Drag a cap onto another slot to move or swap it (J15).
- **The editor owns the screen.** Picking a key or a knob puts the cursor at the end of its script (J1: one click).
- **Tabs, as a code editor.** A key opens in a tab named by the key, with its profile beside it. A single click opens a preview tab (italic) that the next pick replaces; an edit or a double-click keeps it. A dot marks a tab with unsaved changes, red text one with an error. Ctrl+W closes the tab.
- **Split editor groups.** The split button on the tab bar (or Ctrl+\\) opens the key again in a new group to the right, up to three groups. Each group has its own tabs and editor; two groups on the same script show the same text. Picks from the pad open in the focused group (the one with the accent line on its tab); Ctrl+1 to Ctrl+3 focus a group. Drag a tab onto another group to move it, or drag a cap onto a group to open that key there. Dropping a tab or a cap on the right third of a group's editor opens it in a new group beside that one, so two tabs sit side by side. The splitter between groups resizes them; double-click it to share the width evenly. Focusing an editor turns the pad to its profile.
- **The path row** names the script: profile › key › On press | On release, the last step a segmented choice of which script the editor shows.
- **One strip above the editor**: the key's name, colour, Allow abort and Don't repeat (each its own on/off switch, since they are independent settings, not a choice), Add action and a key menu (Copy to profile, Remove). The strip never wraps: in a narrow group the labels shorten, Add action keeps only its icon, and the key options and colour move to the key menu, which always has them. A split that would leave a group under 240 px shares the width evenly, or is refused.
- **One command bar (Ctrl+K)** for the action builder, the snippets and Go to profile. It inserts at the cursor. Typing `ctrl+shift+v` offers that shortcut; any other text offers Type "text". Ctrl+P opens a profile.
- **Problems panel under the editor.** It collapses to a bar (click its title, or Ctrl+Shift+M) that keeps the error count and the open script's check. Open, it lists every script error of every profile; one click opens the key with the failing line selected (J8).
- **The user header** (`header.js`), shared code a key pulls in with a `USE_UH` line:
  1. a card of its own at the top of the navigator: what it holds (defines, functions), how many keys use it, a dot for OK or an error;
  2. its tab has a tinted top row: Used by N keys (a list by profile; a click opens the key), New function, New define, and an outline of every DEFINE and FUN with the functions no key calls marked unused (beside the editor, or a menu in a narrow group);
  3. a key with `USE_UH` shows "Uses the user header ↗", which opens the header beside it; a key that calls a header function without `USE_UH` gets an **Add USE_UH** fix; Ctrl+click on a header name opens its definition;
  4. Ctrl+K lists the header's functions and defines under Header, and adds `USE_UH` when it inserts one;
  5. a header error shows once in Problems, as "User header · line N"; each key that uses the header gets a quieter `{!}` mark and a bar that points to the header line, so one mistake does not look like many;
  6. an empty header says what it is for, offers an example, and says that an empty header is not written to the pad.
- **Resizable panes.** Drag the splitter between the pad column and the editors, between the editor groups, between the profile list and the pad, and above the Problems panel. Double-click a splitter to reset it. The sizes are kept between visits; Settings has a Reset.
- **F8's status bar**: the copy's name, the connection (Connect while offline), "N unsaved", the Deploy line ("Pad not connected", "Not deployed (N profiles)", "On the pad"), Save and Deploy. Save is the accent button while there are unsaved edits; Deploy is the accent while the saved copy is not on the pad. Ctrl+S saves. Deploy saves first, then shows the Deploy preview.
- **Marks**: a dot on each profile and key that differs from the saved copy, a red count or "!" on each one with an error. Their colours are the theme's warning and danger roles.
- **Profile settings** open from the profile's name above the editor: background colour and Dim unused keys. Landscape is the pad's Rotate button.
- **The user header** is an entry at the top of the profile list and opens in the same editor (J16).
- The prototype starts offline, as F8's launch does: editing works, Deploy waits for Connect.

Guides followed: Apple HIG (sidebar, then content; splitters between panes), Norman's signifiers (the pad looks like the pad you press), Rauno Freiberg (the whole cap is the hit target, and a pick answers at once), NN/g heuristics (status: the marks, the error count and the check line stay in view with the panel collapsed), VS Code's preview tabs, editor groups and panel for the tabs, the split and the collapsible Problems list.

## The jobs in the prototype

Counted by hand at both window sizes. The task script measures the real app in B2; these counts show what the layout aims for.

| Job | Target | Pad navigator |
|---|---|---|
| J1 change what one key does | 1 click | 1 |
| J4 read a 30-line script | 30 of 30 | 30 of 30 (about 35 lines fit with the Problems panel open) |
| J2 save | 1 click (F8) | 1 (or Ctrl+S) |
| J19 deploy (F8) | 2 clicks | 2 |
| J3 edit a key in another profile | 2 clicks | 2 |
| J7 add a media key with the builder | 3 clicks | 3 |
| J6 set a knob's name and script | 2 clicks | 2 |
| J8 fix an error in another profile | 2 clicks | 1 |
| J10 read a profile | 1 click | 1 (on the pad) |
| J5 rename a key | 2 clicks | 2 |
| J9 copy a key to another profile | 4 clicks | 3 |
| J11 pick a profile among 30 | 2 clicks, 4 presses | 2 and 4 (filter), or Ctrl+P |
| J12 add a profile | 1 click plus the name | 1, no name asked yet |
| J13 connect the pad | 1 click, one Connect on screen | 1 |
| J14 open the backups | 3 clicks, device view | 2 |
| J15 move a key by drag | 1 drag | 1 |
| J16 edit the user header | 1 click | 1 |
| J17 profile colour and Dim unused | 4 clicks | 3 or 4 |
| J18 start a firmware update | 2 clicks, device view | 2 |

## What the prototype leaves out

- The expansion module's channels, the 2020's 15-key pad, profile reorder, Import and Export, the key clipboard's paste, and undo beyond the browser's own text undo.
- Real compile errors: the check is the fake core's toy check (an unknown first word on a line).
- Every dialog that F8 keeps (Connect's "pad changed" question, Delete profiles at Deploy). The Deploy preview here lists the changed profiles only.
- The final style and themes: gate 2 picks them. One icon set (the prototype draws its own line icons).
