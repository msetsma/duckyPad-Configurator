# F24 D2: references and directions

Step D2 of [plan-f24-ux-overhaul.md](../../plan-f24-ux-overhaul.md). Eleven screenshots of apps that solve a problem close to ours, one idea worth taking from each, and the ideas grouped into four directions. [polish.md](polish.md) has notes on the look of the polished apps, closed-source ones included. The job numbers (J1 to J14) come from [jobs.md](jobs.md). **The owner picks one or two directions for D3 and a mood for its style.**

## Today

![Today's app with key 1 selected](refs/00-today-key-selected.png)

The profile list, the pad and the inspector have equal weight. The script editor sits at the foot of the inspector, under the name, the colour, the flags, Copy and Paste, and eight action tiles. At 1280 by 800 it shows 9 lines of a 30-line script; at 900 by 640 it shows none (J4).

## References

| # | App | Idea worth taking | Jobs |
|---|---|---|---|
| 01 | [Vial](refs/01-vial.png) | Device picker and feature tabs above one shared key grid: the grid stays put while the tool below it changes. | J3, J13 |
| 02 | [VIA](refs/02-via.png) | One large drawn keyboard as the whole stage, with a few icon tabs. The pad is the screen. | J10 |
| 03 | [ZMK keymap-editor](refs/03-zmk-keymap-editor.png) | Every key shows its behaviour and value on the cap; encoders show turn and press bindings as a dial. You read the profile without a click. | J10, J6 |
| 04 | [Bitfocus Companion, grid](refs/04-bitfocus-companion.png) | Grid on the left, a panel on the right that turns into the button editor when a button is picked. | J1, J3 |
| 11 | [Bitfocus Companion, button editor](refs/11-bitfocus-companion-button-editor.png) | The editor is a full-height column: a compact header (preview, name, Test, delete), then Press and Release sections, then "Add action (type to search)" at the point of insertion. | J1, J7 |
| 05 | [StreamController](refs/05-streamcontroller.png) | A large preview of the chosen key above collapsible sections (layout, labels, actions); the device grid sits to the side. | J5, J7 |
| 06 | [OpenDeck](refs/06-opendeck.png) | A searchable action library on the right, dragged onto a key. The key's own settings sit under the grid. | J7, J9 |
| 07 | [Input Remapper](refs/07-input-remapper.png) | Devices, Presets and Editor are separate top-level views, so the editor is not crowded by device controls. Input list beside a text editor with autocomplete. | J1, J13, J14 |
| 08 | [Karabiner-Elements](refs/08-karabiner-elements.png) | A native settings sidebar (modifications, devices, profiles, misc): each concern has one place. The red marks are from its docs. | J12, J14 |
| 09 | [VS Code](refs/09-vscode.png) | The editor owns the screen; navigation is a narrow tree plus an outline; one coloured status bar carries state. | J1, J4, J8 |
| 10 | [Zed](refs/10-zed.png) | A quiet, dense dark theme where colour comes from content, with thin chrome and a theme system behind it. | J4, mood |

Sources and licences: Vial docs (vial-gui GPL-2.0), VIA website (GPL-3.0), ZMK docs blog (MIT), Companion user guide (MIT), StreamController (GPL-3.0), OpenDeck (GPL-3.0), Input Remapper (GPL-3.0), Karabiner-Elements docs site (Unlicense), VS Code README (MIT), Zed README (GPL-3.0 and Apache-2.0 repo; the image's own licence is not stated). Closed-source apps (Elgato Stream Deck, Keymapp, Raycast) were left out because their images have no clear licence. ZMK Studio has no published screenshot; 03 is the community keymap-editor shown on the ZMK blog.

## Directions

Each direction is a statement of what the main screen is for and a mood for the look. D3 builds two layouts from the picked directions in neutral grey, then styles the winner in the picked mood.

### A. The script is the screen

The editor takes the full height and most of the width. The pad shrinks to a navigator column on the left that shows the keys and knobs of the open profile; profiles switch from a list or a search above it. Key name, colour and flags sit in one strip above the editor. The action builder and snippets insert at the cursor from a command bar, not from tiles.

- From: VS Code (09), Zed (10), Input Remapper (07), Companion's editor (11).
- Serves best: J1, J4, J3, J8. Risk: J10, because a small pad shows less of each key.
- Mood: a quiet, dense code tool. Monospace leads, thin chrome, one accent band for state (as VS Code's status bar).
- This is the layout the plan asks for that differs from today's three panes in its main idea.

### B. The pad tells the story

The pad stays the centre of the screen and every key and knob shows what it does on its cap: a label, an action hint, the turn and press bindings on each knob. Picking a key opens a tall editor panel beside the pad, with the script first and the key's options folded above it.

- From: ZMK keymap-editor (03), VIA (02), Companion's grid (04).
- Serves best: J10, J6, and J1 when the panel is tall. Risk: J4 at 900 by 640, where pad and panel compete for width.
- Mood: calm and airy. Large soft keycaps on a muted dark or light ground, one accent, rounded sans type.

### C. Deck console

A two-column split, like a stream-deck app: the key grid and knobs on the left at a fixed size, a full-height key editor on the right. The editor has a compact header (key preview, name, colour, Remove), then On Press and On Release, each with "add action" at the end that searches the builder, the snippets and the stdlib in one list.

- From: Companion (04, 11), StreamController (05), OpenDeck (06).
- Serves best: J1, J7, J9. Risk: it is the closest to today's layout; the gain comes from the editor column, not from a new idea of the screen.
- Mood: a near-black stage console. High contrast, saturated key colours, bold labels, large hit targets.

### D. Separate rooms

The app has a few top-level views in a slim sidebar: Profiles (the editing screen), Device (connect, firmware, flash, backups) and Settings. The editing view has no device controls, so Save, and Deploy once F8 lands, are the only device-facing buttons there. The editing view itself can take A, B or C.

- From: Karabiner-Elements (08), Input Remapper (07), Vial's tabs (01).
- Serves best: J13, J14, and the plan's rule that each action has one place. Neutral on J1 to J10.
- Mood: a native settings app. Light by default, generous spacing, system type, system-blue selection.
- D can stand alone, or pair with one of A to C, since it decides navigation and not the editing screen.

## Questions for the owner (D2 gate)

1. Which one or two directions should D3 prototype? A suggestion: A and B, because they put the two weakest numbers (J4 lines in view and J10 clicks) at the centre of the screen, with D's separate device view in both.
2. Which mood should D3's style start from: the quiet code tool (A), calm and airy (B), the dark stage console (C) or the native settings app (D)?
3. Is there an app you use and like that is missing here? An app you dislike is useful too.
4. Should the pad keep today's realistic render (dark body, lit keys), or may a direction draw it flatter to fit more on screen?
