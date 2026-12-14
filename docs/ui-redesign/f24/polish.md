# F24 D2: what the polished apps do

Notes on the look, not the layout, for the style half of D3. I compared 44 screenshots: the open-source ones in [refs/](refs/) and closed-source ones kept on the owner's machine only (`refs-closed/`, git-ignored; its README lists each source page). This page holds text only, so it can be committed.

## Which look polished and which do not

| Polished: follow the look | Middling: good ideas, plain look | Dated or noisy: take ideas, not the look |
|---|---|---|
| Elgato Stream Deck, Wootility, Linear settings, Raycast, Figma, Zed, Insomnia, Home Assistant's automation editor, Apple Shortcuts, Logi Options+, ZSA Keymapp and Oryx, ZMK keymap-editor (03), Companion's button editor (11) | VS Code, Alfred, n8n, OpenDeck (06), Keychron Launcher, Logitech G HUB, Keyboard Maestro, StreamController (05) | Vial (01), Touch Portal, Corsair iCUE, Razer Synapse, Input Remapper (07), Node-RED, BetterTouchTool, Tasker, Companion's grid (04), VIA's pink gradient (02) |

No app is thrown out. Every one stays a source of layout and interaction ideas: Keyboard Maestro's macro list, Node-RED's press and release tabs, BetterTouchTool's Basic and Advanced split, iCUE's left-to-right panels. The columns only say whose look to follow. The right-hand column fails on one or more of the points below: many saturated colours, tiny text beside big blocks, a box around everything, mixed icon styles, or a gamer neon theme. An idea taken from it gets the polished look when it lands in our app.

## What the polished ones have in common

1. **One accent, used for one thing.** Wootility's yellow marks only Save to Keyboard and the toggles that are on. Stream Deck's blue marks only the selected key. Linear's blue marks only toggles that are on. The noisy apps colour everything: Razer's neon green, Companion's red and green buttons, Touch Portal's coloured blocks. Our yellow accent is fine (Wootility uses nearly the same yellow on a dark navy); the rule is to spend it only on Save and on the selection.
2. **Surfaces separated by tone, not by lines.** Stream Deck, Zed, Linear and Wootility use two or three steps of one grey, with no border between panes. Vial, iCUE and Touch Portal draw a box around every group. Today our app puts an outline on most buttons and on the action tiles, which reads as busy.
3. **A clear type scale with few sizes.** One large title (the profile or the item), section headings, then body and a muted caption. Wootility, Figma and Linear stay inside four sizes. iCUE and Keychron use text so small that it reads as noise next to their large keyboard renders.
4. **One settings row pattern.** Label and a one-line description on the left, the control on the right (Linear, VS Code settings, Wootility's cards). Every option in the app looks the same, so the eye learns it once. Our key flags and profile settings could use it.
5. **A flat, simple device drawing.** Stream Deck, Keymapp, Oryx and ZMK draw the device as flat rounded tiles in its real layout, and put the content on the keys. The photoreal renders (G HUB, Razer, iCUE) look heavy and leave no room for content. Our dark, glossy pad sits between the two; D3 should decide.
6. **Keys show content.** ZMK puts the behaviour on each cap. Keymapp tints modifier keys a pale colour. Stream Deck shows each key's icon. A key with nothing to show looks empty on purpose, not unfinished.
7. **One icon set.** Linear, Figma and Stream Deck use one line-icon set at one weight. BetterTouchTool and Touch Portal mix colour icons, emoji and glyphs.
8. **The code editor is a first-class surface.** Home Assistant gives its YAML editor line numbers, muted syntax colours and its own small toolbar (undo, redo, copy, expand). Zed and Insomnia keep syntax colours soft so the code does not shout. Our editor today is a plain box at the foot of a column.
9. **The primary action has a fixed home and a state.** Wootility's Save to Keyboard sits top right beside undo and redo. Node-RED's Deploy stays grey until something changes. Raycast puts its one action at the bottom right of the form with its shortcut beside it.
10. **Floating things float.** Popovers and sheets get a soft shadow and a larger radius (Oryx's key popover, Figma, Home Assistant's sheet). Panes in the window get no shadow. The radius is the same everywhere else.
11. **Empty space is spent on purpose.** Stream Deck and Raycast leave room around the main object; they do not fill it with hints and secondary buttons.

## The polish bar

The owner's goal (2026-12-14): the app must look and feel polished. Whatever direction wins, D3 and B3 meet this bar, and B2 and B3 check the regions it changes against it. The guides behind it are in [guides.md](guides.md). Each line can be checked, most by a test or a script that B1 adds.

- Every colour is a token. No raw colour value outside the theme files.
- One accent per theme, used only for the primary action (Save, Deploy) and the current selection.
- Panes are told apart by surface tone. Borders only on inputs and on floating things.
- At most four text sizes and two weights in the main screen.
- One icon set, one stroke weight.
- One corner radius for controls and one for floating things; shadows only on floating things.
- Every setting row follows one pattern (label and description left, control right).
- Every text and background pair passes WCAG AA in every theme (the contrast check in the plan).
- Every control has hover, focus and disabled states, and focus is always visible.
- Motion: one duration and easing for panels and popovers, and none when the system asks for reduced motion.
- Empty, loading and error states for every region (B3).

## What this means for the moods

- The quiet code-tool mood (direction A) has strong models: Zed, Insomnia and Linear.
- The calm and airy mood (direction B) has Keymapp, Oryx, Logi Options+ and Stream Deck.
- The dark stage-console mood (direction C) is where most of the noisy apps sit (Companion's grid, Razer, iCUE). Stream Deck and Companion's button editor show it can be done well, but it needs the most restraint.
- The native settings-app mood (direction D) has Linear and Raycast, not Karabiner, which is clean but plain.

## Questions for the owner

1. Do you agree with the three columns? An app you find polished that sits in the avoid column, or the other way round, changes what D3's style aims for.
2. Should the pad become a flat drawing with content on the keys (point 5), or keep today's glossy look?
