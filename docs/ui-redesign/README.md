# UI redesign: audit, user flows and direction

**Goal:** make the new app (F2, `app/`) look and feel like a finished product instead of the first working layout (layout B, [f2-new-ui/00-mockups.md](../f2-new-ui/00-mockups.md)). This folder holds the audit of today's page, the flows the app should be built around, the competing design directions, and the epic that delivers the change ([epic.md](epic.md)).

Scope: the React page and its Tauri window only. The Tk UI stays frozen (D16). The core process, its protocol and the Save safety rules do not change for looks; where a flow needs a core change, the epic names it.

## 1. Feedback loop: renders and video

`pnpm shots` (from `app/`, or `node shots/run.mjs` where pnpm is only reachable through corepack) drives the page against the fake backend (`app/src/transport/fake.ts`) in Chromium and writes PNGs to `app/shots-out/` (ignored by git).

| Command | Output |
|---|---|
| `pnpm shots` | Every app scene and every mockup, light and dark, at 1280x800 and 2x scale |
| `pnpm shots --app` / `--mockups` | Only the app scenes, or only the mockups |
| `pnpm shots --only=05` | Scenes or mockups whose name contains `05` |
| `pnpm shots --dark` / `--light` | One theme |
| `pnpm shots --video` | Also a `.webm` per app scene |
| `pnpm shots --only=tour` | `99-tour-sheet.png`: one contact sheet of the main flow, one frame per step |
| `pnpm shots --gifs` | `gifs/<theme>/<demo>.gif`: a short usage GIF of today's app and of each mockup, plus `<demo>-sheet.png` with 6 frames of it |
| `pnpm shots --board` | `mockups/board.png` and `board-narrow.png`: every mockup, light beside dark, in one image (run `--mockups` first) |

- App scenes live in [app/shots/scenes.spec.ts](../../app/shots/scenes.spec.ts): empty, Pro loaded, 2020 loaded, key selected, script error, headers, More menu, a question, the Connect picker, Settings, a 900x640 window, and the tour. A new screen gets a scene in the same change.
- Mockups: every `*.html` in [mockups/](mockups/) is rendered at 1280x800 and 900x640 by [app/shots/mockups.spec.ts](../../app/shots/mockups.spec.ts). A mockup follows `prefers-color-scheme`, so both themes come out.
- GIF demos live in [app/shots/demos/](../../app/shots/demos/), one file per demo, listed in `demos/index.ts`. The GIF encoder ([app/shots/gif.ts](../../app/shots/gif.ts)) captures a frame every 120 ms with pure-JS packages (`gifenc`, `pngjs`), so no ffmpeg is needed.
- The contact sheets exist so an agent can review a flow from one image; a video or GIF needs a human to watch.
- Limits: it renders the page in Chromium, not inside the Tauri WebView2/WebKit window, and the data is the fake core's. Window chrome, native menus and real device timing are not in the shots.

## 2. Audit of the current page (2026-12-08)

Evidence is the scene name under `app/shots-out/<theme>/`.

| ID | Finding | Evidence | Weight |
|---|---|---|---|
| UA-1 | At 900x640 the top bar overflows: the profile tabs shrink to 120 px and Theme and Settings sit off screen, reached only by scrolling the bar sideways, which shows no scrollbar. The window allows that size, and widths down to 600. | `11-narrow` | Broken |
| UA-2 | Opening a key's script pushes the pad off screen. The user edits a key they can no longer see, and must scroll back up to pick the next one. | `05-script-error`, tour frame 5 | Broken flow |
| UA-3 | The pad jumps sideways and down when a key is selected or the More menu opens; content is centred on what is visible, so it reflows. | tour frames 2 to 4, `07-more-menu` | High |
| UA-4 | Every action is the same outlined button: New profile, Profile actions, More, Edit headers, Settings, Open folder, Connect. Nothing tells the eye what matters; Save is the only accent. | `02-pro-loaded` | High |
| UA-5 | Profile and key settings are one long row of checkboxes and colour buttons across the full width, far from the key they edit, and they wrap unpredictably. "Activation color" looks disabled with no reason given. | `04-key-selected` | High |
| UA-6 | Empty keys are the majority of the grid and each shows a badge and a `+`. The pad reads as 20 empty boxes, not as the device. The key label "Key 1" badge competes with the user's label. | `02-pro-loaded` | Medium |
| UA-7 | Profiles live as tabs in the top bar. With the 2 sample profiles it fits; with 10 or more (the normal case) they crowd the actions, and the top bar mixes navigation, commands and preferences (Theme). | `02-pro-loaded`, `11-narrow` | Medium |
| UA-8 | Open folder asks "Was this folder made from a duckyPad Pro?" in a generic "Question" box with Yes/No. The user must know a fact the folder layout already shows, and the buttons do not say what they do. | `08-question` | Medium |
| UA-9 | The empty state is a small card in a large blank page. It names the two ways in but gives no buttons; the buttons are in the bottom-right corner. | `01-empty` | Medium |
| UA-10 | Settings shows an environment variable name (`DUCKYPAD_UI_SCALE`) to users, keeps Theme outside Settings, and doubles as the keyboard shortcut reference. | `10-settings` | Low |
| UA-11 | The status line is three lines of small grey text in the bottom-left. "Done!" after Save is easy to miss; the unsaved state is a small badge on Save. | tour frame 8 | Low |
| UA-12 | No visual identity: system font, neutral greys, default radii. Nothing says "duckyPad" except the title. Dark theme is a straight invert of light. | all | High |
| UA-13 | Ctrl+K is Connect. Most desktop apps use Ctrl+K (or Ctrl+Shift+P) for a command palette, which this app would benefit from. | `10-settings` | Low |

What works and must survive the redesign: keyboard operation of the grid (arrows, Enter, M to carry), visible focus rings, the 4.5:1 text contrast rule, the alert dialog that Escape cannot dismiss (D17), the input lock during an operation, the CodeMirror editor with its error line, and every row of [f2-new-ui/feature-checklist.md](../f2-new-ui/feature-checklist.md).

## 3. How the app should be used

### 3.1 Who uses it

- **First-time owner.** Just plugged in a Pro or a 2020. Wants a few keys doing useful things (copy, paste, mute, open an app) without learning duckyScript first.
- **Tinkerer.** Writes duckyScript, uses the user header and the stdlib, iterates on one key: edit, save, press it on the pad, repeat.
- **Profile collector.** 10 to 30 profiles (one per app), reorders them, copies keys between them, imports shared profiles, exports backups.
- **2020 owner.** 15 keys, HID-only Save, no knobs or expansion modules. Must never see empty Pro parts.

### 3.2 The core loop

The app exists for one loop: **pick a key, change what it does, put it on the pad, try it.** Every screen should shorten that loop or stay out of its way.

| Step | Today | Target |
|---|---|---|
| Get a device in | Connect (bottom right), answer the model question for folders | Connect from the empty state; the model comes from the device or the folder's layout, asked only when the folder is ambiguous |
| Pick a profile | Top-bar tab, Ctrl+1..9, Page Up/Down | A profile list that holds 30 profiles, with search, colour and key count; same shortcuts |
| Pick a key | Click the key on the pad | Same; the pad stays in view the whole time |
| Change it | Settings row below the pad, script editor further below | One inspector beside the pad: name, colour, behaviour, script, all for the selected key |
| Check it | Error line and a message under the editor | Same, plus a problem count per profile in the list |
| Put it on the pad | Save; status text in the corner | Save with a clear unsaved count and progress; a result that says what changed on the pad |
| Try it | Press the key on the pad | Same (later: F7 OLED preview shows the screen before Save) |

### 3.3 The other flows, by frequency

1. **Arrange keys:** drag to swap, M to carry, undo. Stays; needs the pad in view (UA-2).
2. **Manage profiles:** new, duplicate, rename, move, delete, import, export. Lives with the profile list, not in a top-bar menu.
3. **Profile look:** background colour, key-down colour, dim unused, rotate, encoder sensitivity. Belongs to the profile, shown when no key is selected or under a Profile tab of the inspector.
4. **User header and stdlib:** a project-level editor, reached from the profile list or a header entry, not a top-bar button.
5. **Backups and restore:** the safety net. Visible enough that a user who broke a profile finds it.
6. **Settings, help and links:** rare. One app menu.

### 3.4 Design principles for the redesign

1. **The pad is always on screen.** Editing never scrolls the device away (fixes UA-2, UA-3).
2. **One selection, one inspector.** What is selected (a profile, a key, a knob action, a channel) decides what the inspector shows (fixes UA-5).
3. **Hierarchy by importance.** One primary action (Save), quiet secondary actions, rare actions in menus (fixes UA-4).
4. **Looks like the hardware.** Keys look like caps in the profile's colours, the OLED shows the profile name, empty keys recede (fixes UA-6, UA-12). Accuracy rules: [f2-new-ui/device-drawing.md](../f2-new-ui/device-drawing.md).
5. **Fits 900x640 without losing anything.** Panes collapse, nothing clips (fixes UA-1).
6. **Designed twice.** Light and dark each get their own palette, not an inversion (UA-12).
7. **Keep every safety prompt, make it readable.** Questions name their action on the buttons; the Save rules (B4 delete confirm, stale key files, backups, firmware gate) do not change.

## 4. Design directions

Four static mockups, each rendered by `pnpm shots --mockups`: three competing directions (A, B, C) and D, the recommendation built as one page. §4.1 shows all four side by side with today's app. The owner picks one or a mix, as in phase 0 (epic package R1). All four draw the pads as the upstream key maps show them ([f2-new-ui/device-drawing.md](../f2-new-ui/device-drawing.md) §1.0): on a Pro the keys sit on the left and the right column holds the upper knob, the lower knob, the square OLED and the minus and plus buttons; a 2020 has 3 columns, a wide OLED and no knobs. `pnpm shots --gifs` records a short usage GIF of each, and `--board` puts the light and dark stills side by side. Each page has a dashed "mockup control" that switches to the 2020 view; open the file in a browser to see it, the More menu and the narrow states, which the fixed renders do not reach.

| Mockup | Idea | Strong at | Weak at |
|---|---|---|---|
| [a-studio.html](mockups/a-studio.html) | Workspace: profile list left, a hardware-true black pad in the centre with knob callouts and the expansion strip, an inspector right (Key, Script, Profile) | The pad is the hero and never moves; knob actions sit beside their knob; name and script visible together; quiet chrome, one yellow accent | Script editor is narrow at 1280; empty space under short scripts |
| [b-action-deck.html](mockups/b-action-deck.html) | Consumer deck: profile carousel of mini pads on top, chunky keycaps with icons, an Actions drawer (shortcut, text, media, mouse, delay, switch profile, OLED, raw) that writes duckyScript, key editor as a bottom sheet | Friendliest for a first-time owner; shows F19 (action builder) in place | Busiest screen; the carousel holds few profiles at 900 px; cards around the pad leave uneven space |
| [c-editor-first.html](mockups/c-editor-first.html) | IDE: activity rail, a profile tree down to each key with script and error marks, editor tabs across profiles, a pad mini-map as navigation, properties panel, status bar | Fastest for the tinkerer and the profile collector; errors and unsaved state always visible | The pad is a small map, not the device; least welcoming for a new owner |
| [d-mixed.html](mockups/d-mixed.html) | The recommendation built: A's workspace and pad, B's action builder as the first view of the Key tab and icons on the keycaps, C's script and error marks in the profile list and C's status bar holding the only Save | Keeps the pad in view, friendly for new owners, errors and unsaved state always visible | With a profile expanded, the list pushes later profiles below the fold at 1280x800; the builder leaves about 2 script lines at 900x640 |

### 4.1 Gallery: every option, light and dark

Each option has a short usage GIF and a still at 1280x800, in both themes. The media are a one-time render for the R1 choice and are kept out of master's history: they live on the orphan branch [`assets/ui-redesign-gallery`](https://github.com/msetsma/duckyPad-Configurator/tree/assets/ui-redesign-gallery). Once the owner picks a direction, delete that branch and this section. To see a changed mockup, re-run `pnpm shots --gifs` and `pnpm shots --mockups` locally (output in `app/shots-out/`); do not commit the renders.

#### Today's app (layout B, for comparison)

Source: the app against the fake core, scene `02-pro-loaded` and the `app-today` demo.

| | Light | Dark |
|---|---|---|
| Usage | ![Today's app (layout B, for comparison), light, usage](https://raw.githubusercontent.com/msetsma/duckyPad-Configurator/assets/ui-redesign-gallery/light/app-today.gif) | ![Today's app (layout B, for comparison), dark, usage](https://raw.githubusercontent.com/msetsma/duckyPad-Configurator/assets/ui-redesign-gallery/dark/app-today.gif) |
| Still | ![Today's app (layout B, for comparison), light](https://raw.githubusercontent.com/msetsma/duckyPad-Configurator/assets/ui-redesign-gallery/light/app-today.png) | ![Today's app (layout B, for comparison), dark](https://raw.githubusercontent.com/msetsma/duckyPad-Configurator/assets/ui-redesign-gallery/dark/app-today.png) |

#### A: Studio

Source: [a-studio.html](mockups/a-studio.html).

| | Light | Dark |
|---|---|---|
| Usage | ![A: Studio, light, usage](https://raw.githubusercontent.com/msetsma/duckyPad-Configurator/assets/ui-redesign-gallery/light/a-studio.gif) | ![A: Studio, dark, usage](https://raw.githubusercontent.com/msetsma/duckyPad-Configurator/assets/ui-redesign-gallery/dark/a-studio.gif) |
| Still | ![A: Studio, light](https://raw.githubusercontent.com/msetsma/duckyPad-Configurator/assets/ui-redesign-gallery/light/a-studio.png) | ![A: Studio, dark](https://raw.githubusercontent.com/msetsma/duckyPad-Configurator/assets/ui-redesign-gallery/dark/a-studio.png) |

#### B: Action deck

Source: [b-action-deck.html](mockups/b-action-deck.html).

| | Light | Dark |
|---|---|---|
| Usage | ![B: Action deck, light, usage](https://raw.githubusercontent.com/msetsma/duckyPad-Configurator/assets/ui-redesign-gallery/light/b-action-deck.gif) | ![B: Action deck, dark, usage](https://raw.githubusercontent.com/msetsma/duckyPad-Configurator/assets/ui-redesign-gallery/dark/b-action-deck.gif) |
| Still | ![B: Action deck, light](https://raw.githubusercontent.com/msetsma/duckyPad-Configurator/assets/ui-redesign-gallery/light/b-action-deck.png) | ![B: Action deck, dark](https://raw.githubusercontent.com/msetsma/duckyPad-Configurator/assets/ui-redesign-gallery/dark/b-action-deck.png) |

#### C: Editor first

Source: [c-editor-first.html](mockups/c-editor-first.html).

| | Light | Dark |
|---|---|---|
| Usage | ![C: Editor first, light, usage](https://raw.githubusercontent.com/msetsma/duckyPad-Configurator/assets/ui-redesign-gallery/light/c-editor-first.gif) | ![C: Editor first, dark, usage](https://raw.githubusercontent.com/msetsma/duckyPad-Configurator/assets/ui-redesign-gallery/dark/c-editor-first.gif) |
| Still | ![C: Editor first, light](https://raw.githubusercontent.com/msetsma/duckyPad-Configurator/assets/ui-redesign-gallery/light/c-editor-first.png) | ![C: Editor first, dark](https://raw.githubusercontent.com/msetsma/duckyPad-Configurator/assets/ui-redesign-gallery/dark/c-editor-first.png) |

#### D: Mixed (the recommendation)

Source: [d-mixed.html](mockups/d-mixed.html).

| | Light | Dark |
|---|---|---|
| Usage | ![D: Mixed (the recommendation), light, usage](https://raw.githubusercontent.com/msetsma/duckyPad-Configurator/assets/ui-redesign-gallery/light/d-mixed.gif) | ![D: Mixed (the recommendation), dark, usage](https://raw.githubusercontent.com/msetsma/duckyPad-Configurator/assets/ui-redesign-gallery/dark/d-mixed.gif) |
| Still | ![D: Mixed (the recommendation), light](https://raw.githubusercontent.com/msetsma/duckyPad-Configurator/assets/ui-redesign-gallery/light/d-mixed.png) | ![D: Mixed (the recommendation), dark](https://raw.githubusercontent.com/msetsma/duckyPad-Configurator/assets/ui-redesign-gallery/dark/d-mixed.png) |

### 4.2 Recommendation

**Recommendation:** A as the base, because it meets every principle of §3.4 and keeps the device at the centre. Take from B the action builder as the Key tab's first view (F19) and the icon on each keycap; take from C the tree's script and error marks in the profile list (R6) and the status bar with the error count that jumps to the line (R9). Every mockup states counts and limits ("8 of 63", "7 letters, 1 line" on a 2020) that were not checked against `domain.profile_limit` and `profile_codec`; R2 to R6 take the real rules from the code.

Open questions for the owner, decided at R1: one accent colour or the profile's own colour as accent; whether keycaps show icons (needs an icon field the profile format does not have, so icons would be app-side only, derived from the action); a bundled open-licence font so the look is the same on macOS and Linux (the mockups use Bahnschrift, a Windows font).
