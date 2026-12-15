# F24 style and themes (D3, for owner gate 2)

Step D3 of [plan-f24-ux-overhaul.md](../../plan-f24-ux-overhaul.md), second half. The Pad navigator (gate 1) now has two styles and four themes, each theme in light and dark. Open [proto/index.html](proto/index.html): the bar at the top picks the style, the theme and light or dark (Auto follows the system), and Settings has the same three rows. Every theme works with every style: a **style** is the shape (radius, density, type faces, how panes sit), a **theme** is the colours.

At gate 2 the owner picks one style and the themes that ship, and which theme is the default. B1 then moves the app's tokens into the three tiers below, and B3 applies the picked style and themes.

## The two styles

| | Soft | Studio |
|---|---|---|
| Mood | Apple's desktop apps: round, airy, calm | D2's quiet code tool (Zed, Linear, Insomnia): dense, flat, thin chrome |
| Panes | Rounded cards (`--r-card` 14 px) with an 8 px gap on the window tone | Flush, told apart by tone only |
| Controls | Borderless filled pills for buttons; 8 px (`--r`) for fields, tabs, rows and segments | Flat filled rectangles, 4 px (`--r`) everywhere |
| Floating things | Frosted (`--float-bg` with a blur), 16 px | Solid `--bg-raised`, 8 px |
| Editor | An inset rounded sheet a step apart from the chrome around it | Full bleed on the editor tone |
| Tabs | Rounded chips; the focused group's active tab on `--bg-selected` | Flat; the active tab takes the editor's tone, a 2 px accent line in the focused group |
| Density | Rows 28 px, tab bar 42 px, status bar 44 px, rail 56 px | Rows 24 px, tab bar 32 px, status bar 28 px, rail 44 px |
| Faces | The system UI face (SF Pro, Segoe UI Variable), SF Mono or Cascadia Code | Inter or Segoe UI; the key name and code in JetBrains Mono or Cascadia Code ("monospace leads") |

Files: [proto/soft.css](proto/soft.css) and [proto/studio.css](proto/studio.css) hold shape only; neither names a colour.

## Scales shared by both styles

From [proto/tokens.css](proto/tokens.css).

- **Type** (Practical Typography, Refactoring UI): four sizes and two weights, as the polish bar allows. Hierarchy comes from weight and colour (`--text`, `--text-muted`, `--text-faint`) before size.

  | Token | Size | Used for |
  |---|---|---|
  | `--fs-s` | 12 px | Captions, badges, hints, the status bar, section heads |
  | `--fs-m` | 13 px | Body text, controls and code (13 px suits a dense desktop tool read at arm's length; the editor's line height is 20 to 21 px) |
  | `--fs-l` | 15 px | The command bar's field, dialog titles, Studio's key name |
  | `--fs-xl` | 20 px | The one title per screen: the key name in Soft, room titles |

  Weights: `--fw-regular` 400 and `--fw-strong` 600. The drawn pad's cap labels scale with the pad and are not on this scale.
- **Spacing**: a 4 px base, `--sp-1` to `--sp-6` = 4, 8, 12, 16, 24, 32 px (Refactoring UI: a fixed scale, not ad hoc values).
- **Radius**: one for controls (`--r`) and one for floating things (`--r-float`), as the polish bar asks. Soft adds `--r-card` for panes and the sheets inside them, and gives buttons a full pill; nested shapes use `calc(var(--r) - 2px)` so corners stay concentric.
- **Motion** (Emil Kowalski): one duration `--dur` 160 ms and one easing `--ease` `cubic-bezier(.2, .8, .2, 1)` (a quick ease-out) for hovers, switches and splitter grips. `prefers-reduced-motion: reduce` sets `--dur` to 0. The pad's Rotate keeps its own 350 ms turn, since it shows where the keys go.
- **Shadows**: only on floating things (`--shadow-float`) and on raised controls (`--shadow-control`: a switch knob, the chosen segment). Panes have none.

## Colour: three tiers

Shaped after Radix Colors (the 12-step ramp) and Material Design 3 (base, semantic and component tiers). [proto/themes.mjs](proto/themes.mjs) is the one source: it makes the ramps, maps the roles, checks contrast and writes [proto/themes.css](proto/themes.css) and the tables below. Run `node themes.mjs` in `proto/` after a change.

1. **Base**: five 12-step ramps per theme and scheme: `gray`, `accent`, and the status hues `red`, `amber`, `green` (the same hues in every theme, so red always means an error). They are made in OKLCH and clipped to sRGB. The steps keep Radix's meanings: 1 and 2 backgrounds, 3 to 5 component fills (normal, hover, selected), 6 to 8 borders, 9 and 10 solid fills, 11 low-contrast text, 12 high-contrast text.
2. **Semantic**: the roles a screen speaks in, each a base step, per scheme. Light panes sit on a darker window; dark panes are lifted from it.

   | Role | What it is for |
   |---|---|
   | `--bg-window` | Behind the panes: the rail, the status bar, Soft's gaps |
   | `--bg-pane`, `--bg-nav` | The editor pane and the navigator |
   | `--bg-chrome` | Tab bars, the path and key strip, the Problems panel |
   | `--bg-editor` | Where code is typed |
   | `--bg-raised` | Floating things: menus, the command bar, dialogs |
   | `--bg-control`, `--bg-control-hover` | Filled buttons, fields and segments, and their hover |
   | `--bg-hover` | A row or tab under the pointer |
   | `--bg-selected`, `--bg-selected-hover` | The current row, tab or menu item |
   | `--border-subtle`, `--border-input`, `--border-strong` | Hairlines on floating things and the code sheet; fields; switch tracks and grips |
   | `--text`, `--text-muted`, `--text-faint` | Body; secondary; placeholders, line numbers, empty key numbers |
   | `--text-accent` | Text in the accent's hue on a pale fill (the selected tab) |
   | `--accent`, `--accent-hover`, `--text-on-accent` | The primary action's fill (Save, Deploy) and its label |
   | `--accent-line` | Selection lines: the cap ring, an on switch, the focused tab's mark. It is the accent where that reaches 3:1 on the pane, else the accent's text step (Amber light) |
   | `--focus-ring` | Keyboard focus, the same colour as `--accent-line` |
   | `--danger`, `--danger-solid`, `--danger-bg` | Error text, an error dot, an error banner |
   | `--warning`, `--warning-solid`, `--warning-bg` | Unsaved marks and the USE_UH fix bar |
   | `--success`, `--success-solid` | Connected, the header's OK dot |
3. **Component**: roles of one control, from the semantic tier, in `tokens.css`: `--tab-active-bg`, `--tab-active-text`, `--row-selected-bg`, `--row-hover-bg`, `--cap-ring`, `--switch-on`, `--switch-off`, `--switch-knob`, `--seg-active-bg`, `--header-chrome`, `--float-bg`, `--scrim`, `--shadow-control`, `--shadow-float`, `--scrollbar`. The drawn pad's hardware colours (`--device-*`, `--metal`, `--oled`, `--cap-empty`) are fixed in every theme, as the app has them.

### The themes

| Theme | Grey | Accent | Note |
|---|---|---|---|
| Graphite | neutral, a hint of blue | system blue | The Apple default; the one shown earlier as Soft |
| Amber | cool | today's duckyPad yellow | The closest to today's app; text on the accent is near black |
| Sage | green-grey | teal | Calm, low chroma |
| Iris | violet-grey | iris | The most colour in the grey |

### Contrast

`themes.mjs` checks 36 pairs in each theme and scheme (288 in all) and fails on any miss: body and muted text on every background they sit on (AA, 4.5:1), accent text on its fills, the label on the accent fill and on its hover, error, warning and success text, incidental text (placeholders, line numbers) at 3:1, and `--accent-line` at 3:1 on the pane and the editor (WCAG 1.4.11, non-text contrast). All 288 pass. The lowest text pair of each theme is listed under its table.

## The polish bar

From [polish.md](polish.md); how both styles stand.

| Rule | Soft | Studio |
|---|---|---|
| Every colour is a token | Yes. The only raw colours are the drawn pad's, which are the hardware's | Yes, the same |
| One accent, only for the primary action and the selection | Yes: Save and Deploy, the selected row, tab, cap, switch and menu item. The header card, chips and outline are neutral | Yes |
| Panes told apart by tone; borders only on inputs and floating things | Yes; the code sheet keeps a hairline, as a field does | Yes |
| At most four text sizes and two weights | Yes (`--fs-*`, `--fw-*`) | Yes |
| One icon set, one stroke weight | Not yet: the prototype draws its own line icons at 1.6 to 2 px. B3 picks one set | The same |
| One radius for controls and one for floating things; shadows only on floating things | Two exceptions to decide at gate 2: buttons are full pills, and panes are cards with `--r-card` | Yes |
| One settings row pattern | Yes, Settings and the Device room | Yes |
| Every text pair passes AA in every theme | Yes, checked by `themes.mjs` | Yes |
| Hover, focus and disabled states; focus always visible | Yes; the code area shows focus by its caret | Yes |
| One duration and easing, none for reduced motion | Yes, except the pad's Rotate | Yes |
| Empty, loading and error states for every region | Empty states for the editor and the user header; the rest is B3 | The same |

## Questions for gate 2

1. Which style ships: Soft or Studio?
2. Which themes ship, and which is the default? All four pass contrast in light and dark.
3. In Soft, are the pill buttons and the card panes right, given that the polish bar asked for one control radius and flat panes?
4. The drawn pad keeps its hardware colours in every theme. Should any theme tint it?

## Token values

Written by `themes.mjs`; each role shows its hex value and the base step it names.

<!-- tokens:start -->

### Graphite: neutral grey, system blue; the Apple default

| Role | Light | Dark |
|---|---|---|
| `--bg-window` | `#eff1f4` (gray-3) | `#0f0f10` (gray-1) |
| `--bg-pane` | `#fdfdff` (gray-1) | `#141516` (gray-2) |
| `--bg-nav` | `#f8f9fb` (gray-2) | `#141516` (gray-2) |
| `--bg-chrome` | `#f8f9fb` (gray-2) | `#1c1d1f` (gray-3) |
| `--bg-editor` | `#fdfdff` (gray-1) | `#0f0f10` (gray-1) |
| `--bg-raised` | `#fdfdff` (gray-1) | `#1c1d1f` (gray-3) |
| `--bg-control` | `#eff1f4` (gray-3) | `#232427` (gray-4) |
| `--bg-control-hover` | `#e8eaee` (gray-4) | `#2a2b2e` (gray-5) |
| `--bg-hover` | `#eff1f4` (gray-3) | `#232427` (gray-4) |
| `--bg-selected` | `#d4e6ff` (accent-4) | `#062d59` (accent-4) |
| `--bg-selected-hover` | `#c0dcff` (accent-5) | `#02376f` (accent-5) |
| `--border-subtle` | `#d9dce0` (gray-6) | `#313336` (gray-6) |
| `--border-input` | `#cfd2d6` (gray-7) | `#3e4044` (gray-7) |
| `--border-strong` | `#bbbec3` (gray-8) | `#53555a` (gray-8) |
| `--text` | `#191b1d` (gray-12) | `#ebedf1` (gray-12) |
| `--text-muted` | `#616368` (gray-11) | `#b8bac0` (gray-11) |
| `--text-faint` | `#83868c` (gray-9) | `#777a80` (gray-9) |
| `--text-accent` | `#0961bb` (accent-11) | `#9cc7ff` (accent-11) |
| `--accent` | `#006fd8` (accent-9) | `#0075e2` (accent-9) |
| `--accent-hover` | `#0064c3` (accent-10) | `#0069cd` (accent-10) |
| `--danger` | `#ac312c` (red-11) | `#ffaba1` (red-11) |
| `--danger-solid` | `#d73431` (red-9) | `#e6443d` (red-9) |
| `--danger-bg` | `#ffe9e6` (red-3) | `#3c1714` (red-3) |
| `--warning` | `#865900` (amber-11) | `#f7b654` (amber-11) |
| `--warning-solid` | `#fcab00` (amber-9) | `#fcab00` (amber-9) |
| `--warning-bg` | `#ffebd1` (amber-3) | `#322003` (amber-3) |
| `--success` | `#21763c` (green-11) | `#89da9b` (green-11) |
| `--success-solid` | `#25984d` (green-9) | `#3eab5e` (green-9) |
| `--text-on-accent` | `#ffffff` (white) | `#ffffff` (white) |
| `--accent-line` | `#006fd8` (accent-9) | `#0075e2` (accent-9) |
| `--focus-ring` | `#006fd8` (accent-9) | `#0075e2` (accent-9) |

Lowest text pair: light text-muted on bg-selected 4.74:1; dark text-on-accent on accent 4.52:1.

Base ramps, steps 1 to 12:

| Ramp | Light | Dark |
|---|---|---|
| gray | `#fdfdff` `#f8f9fb` `#eff1f4` `#e8eaee` `#e1e3e7` `#d9dce0` `#cfd2d6` `#bbbec3` `#83868c` `#777a80` `#616368` `#191b1d` | `#0f0f10` `#141516` `#1c1d1f` `#232427` `#2a2b2e` `#313336` `#3e4044` `#53555a` `#777a80` `#83868c` `#b8bac0` `#ebedf1` |
| accent | `#fbfdff` `#f3f8ff` `#e4f0ff` `#d4e6ff` `#c0dcff` `#aacfff` `#8bbeff` `#60a7ff` `#006fd8` `#0064c3` `#0961bb` `#062d59` | `#0e1217` `#0f1926` `#0e2440` `#062d59` `#02376f` `#004387` `#0654a2` `#096acb` `#0075e2` `#0069cd` `#9cc7ff` `#e4f0ff` |
| red | `#fffcfb` `#fff5f4` `#ffe9e6` `#ffdbd6` `#ffcbc4` `#ffb7ae` `#ff9b90` `#fd7468` `#d73431` `#c92324` `#ac312c` `#521613` | `#17100f` `#251311` `#3c1714` `#521613` `#651815` `#7c1d1a` `#952925` `#ba3630` `#e6443d` `#d73431` `#ffaba1` `#ffe9e6` |
| amber | `#fffcf9` `#fff6eb` `#ffebd1` `#ffdfb4` `#fed193` `#f7c277` `#e8af5a` `#d9951e` `#fcab00` `#eba000` `#865900` `#402800` | `#14110d` `#1f170b` `#322003` `#402800` `#4d3100` `#5e3d00` `#744c00` `#916100` `#fcab00` `#eba000` `#f7b654` `#ffebd1` |
| green | `#f9fffa` `#eefcf0` `#daf8df` `#c6f2cd` `#b3e9bd` `#9edfab` `#87ce96` `#64bb79` `#25984d` `#0e8c41` `#21763c` `#0f371b` | `#0f130f` `#111b13` `#122a18` `#0f371b` `#0e431f` `#105327` `#1b6533` `#248042` `#3eab5e` `#2e9e52` `#89da9b` `#cffcd7` |

### Amber: cool grey with today's duckyPad yellow

| Role | Light | Dark |
|---|---|---|
| `--bg-window` | `#eef1f5` (gray-3) | `#0f0f10` (gray-1) |
| `--bg-pane` | `#fcfeff` (gray-1) | `#141517` (gray-2) |
| `--bg-nav` | `#f7f9fc` (gray-2) | `#141517` (gray-2) |
| `--bg-chrome` | `#f7f9fc` (gray-2) | `#1b1d20` (gray-3) |
| `--bg-editor` | `#fcfeff` (gray-1) | `#0f0f10` (gray-1) |
| `--bg-raised` | `#fcfeff` (gray-1) | `#1b1d20` (gray-3) |
| `--bg-control` | `#eef1f5` (gray-3) | `#212428` (gray-4) |
| `--bg-control-hover` | `#e6ebef` (gray-4) | `#282c2f` (gray-5) |
| `--bg-hover` | `#eef1f5` (gray-3) | `#212428` (gray-4) |
| `--bg-selected` | `#fce1aa` (accent-4) | `#3c2b00` (accent-4) |
| `--bg-selected-hover` | `#f6d591` (accent-5) | `#483400` (accent-5) |
| `--border-subtle` | `#d7dce1` (gray-6) | `#303337` (gray-6) |
| `--border-input` | `#cdd2d8` (gray-7) | `#3c4045` (gray-7) |
| `--border-strong` | `#b8bec5` (gray-8) | `#51565b` (gray-8) |
| `--text` | `#181b1e` (gray-12) | `#e9edf2` (gray-12) |
| `--text-muted` | `#5f646a` (gray-11) | `#b5bbc2` (gray-11) |
| `--text-faint` | `#81878e` (gray-9) | `#757b82` (gray-9) |
| `--text-accent` | `#7e5e00` (accent-11) | `#ecbd50` (accent-11) |
| `--accent` | `#fdc010` (accent-9) | `#fdc010` (accent-9) |
| `--accent-hover` | `#eeb400` (accent-10) | `#eeb400` (accent-10) |
| `--danger` | `#ac312c` (red-11) | `#ffaba1` (red-11) |
| `--danger-solid` | `#d73431` (red-9) | `#e6443d` (red-9) |
| `--danger-bg` | `#ffe9e6` (red-3) | `#3c1714` (red-3) |
| `--warning` | `#865900` (amber-11) | `#f7b654` (amber-11) |
| `--warning-solid` | `#fcab00` (amber-9) | `#fcab00` (amber-9) |
| `--warning-bg` | `#ffebd1` (amber-3) | `#322003` (amber-3) |
| `--success` | `#21763c` (green-11) | `#89da9b` (green-11) |
| `--success-solid` | `#25984d` (green-9) | `#3eab5e` (green-9) |
| `--text-on-accent` | `#1a1600` (near black) | `#1a1600` (near black) |
| `--accent-line` | `#7e5e00` (accent-11) | `#fdc010` (accent-9) |
| `--focus-ring` | `#7e5e00` (accent-11) | `#fdc010` (accent-9) |

Lowest text pair: light text-muted on bg-selected 4.69:1; dark text-muted on bg-selected 7.06:1.

Base ramps, steps 1 to 12:

| Ramp | Light | Dark |
|---|---|---|
| gray | `#fcfeff` `#f7f9fc` `#eef1f5` `#e6ebef` `#dfe3e8` `#d7dce1` `#cdd2d8` `#b8bec5` `#81878e` `#757b82` `#5f646a` `#181b1e` | `#0f0f10` `#141517` `#1b1d20` `#212428` `#282c2f` `#303337` `#3c4045` `#51565b` `#757b82` `#81878e` `#b5bbc2` `#e9edf2` |
| accent | `#fffcf7` `#fff7e7` `#feedc8` `#fce1aa` `#f6d591` `#edc774` `#deb456` `#ce9c11` `#fdc010` `#eeb400` `#7e5e00` `#3c2b00` | `#14110c` `#1e170a` `#2f2202` `#3c2b00` `#483400` `#594100` `#6d5000` `#886600` `#fdc010` `#eeb400` `#ecbd50` `#ffedc7` |
| red | `#fffcfb` `#fff5f4` `#ffe9e6` `#ffdbd6` `#ffcbc4` `#ffb7ae` `#ff9b90` `#fd7468` `#d73431` `#c92324` `#ac312c` `#521613` | `#17100f` `#251311` `#3c1714` `#521613` `#651815` `#7c1d1a` `#952925` `#ba3630` `#e6443d` `#d73431` `#ffaba1` `#ffe9e6` |
| amber | `#fffcf9` `#fff6eb` `#ffebd1` `#ffdfb4` `#fed193` `#f7c277` `#e8af5a` `#d9951e` `#fcab00` `#eba000` `#865900` `#402800` | `#14110d` `#1f170b` `#322003` `#402800` `#4d3100` `#5e3d00` `#744c00` `#916100` `#fcab00` `#eba000` `#f7b654` `#ffebd1` |
| green | `#f9fffa` `#eefcf0` `#daf8df` `#c6f2cd` `#b3e9bd` `#9edfab` `#87ce96` `#64bb79` `#25984d` `#0e8c41` `#21763c` `#0f371b` | `#0f130f` `#111b13` `#122a18` `#0f371b` `#0e431f` `#105327` `#1b6533` `#248042` `#3eab5e` `#2e9e52` `#89da9b` `#cffcd7` |

### Sage: green-grey with a teal accent; calm

| Role | Light | Dark |
|---|---|---|
| `--bg-window` | `#ecf3f0` (gray-3) | `#0e100f` (gray-1) |
| `--bg-pane` | `#fcfefd` (gray-1) | `#131614` (gray-2) |
| `--bg-nav` | `#f6faf8` (gray-2) | `#131614` (gray-2) |
| `--bg-chrome` | `#f6faf8` (gray-2) | `#1a1e1c` (gray-3) |
| `--bg-editor` | `#fcfefd` (gray-1) | `#0e100f` (gray-1) |
| `--bg-raised` | `#fcfefd` (gray-1) | `#1a1e1c` (gray-3) |
| `--bg-control` | `#ecf3f0` (gray-3) | `#202623` (gray-4) |
| `--bg-control-hover` | `#e4ece8` (gray-4) | `#272d2a` (gray-5) |
| `--bg-hover` | `#ecf3f0` (gray-3) | `#202623` (gray-4) |
| `--bg-selected` | `#bef1e6` (accent-4) | `#01362f` (accent-4) |
| `--bg-selected-hover` | `#a9e8db` (accent-5) | `#004239` (accent-5) |
| `--border-subtle` | `#d5deda` (gray-6) | `#2e3531` (gray-6) |
| `--border-input` | `#cbd4d0` (gray-7) | `#3a423e` (gray-7) |
| `--border-strong` | `#b6c1bb` (gray-8) | `#4e5853` (gray-8) |
| `--text` | `#161c19` (gray-12) | `#e7efeb` (gray-12) |
| `--text-muted` | `#5c6661` (gray-11) | `#b3beb8` (gray-11) |
| `--text-faint` | `#7e8984` (gray-9) | `#727d78` (gray-9) |
| `--text-accent` | `#007465` (accent-11) | `#78d9c6` (accent-11) |
| `--accent` | `#008474` (accent-9) | `#008474` (accent-9) |
| `--accent-hover` | `#007768` (accent-10) | `#007768` (accent-10) |
| `--danger` | `#ac312c` (red-11) | `#ffaba1` (red-11) |
| `--danger-solid` | `#d73431` (red-9) | `#e6443d` (red-9) |
| `--danger-bg` | `#ffe9e6` (red-3) | `#3c1714` (red-3) |
| `--warning` | `#865900` (amber-11) | `#f7b654` (amber-11) |
| `--warning-solid` | `#fcab00` (amber-9) | `#fcab00` (amber-9) |
| `--warning-bg` | `#ffebd1` (amber-3) | `#322003` (amber-3) |
| `--success` | `#21763c` (green-11) | `#89da9b` (green-11) |
| `--success-solid` | `#25984d` (green-9) | `#3eab5e` (green-9) |
| `--text-on-accent` | `#ffffff` (white) | `#ffffff` (white) |
| `--accent-line` | `#008474` (accent-9) | `#008474` (accent-9) |
| `--focus-ring` | `#008474` (accent-9) | `#008474` (accent-9) |

Lowest text pair: light text-accent on bg-selected 4.59:1; dark text-on-accent on accent 4.61:1.

Base ramps, steps 1 to 12:

| Ramp | Light | Dark |
|---|---|---|
| gray | `#fcfefd` `#f6faf8` `#ecf3f0` `#e4ece8` `#dde5e1` `#d5deda` `#cbd4d0` `#b6c1bb` `#7e8984` `#727d78` `#5c6661` `#161c19` | `#0e100f` `#131614` `#1a1e1c` `#202623` `#272d2a` `#2e3531` `#3a423e` `#4e5853` `#727d78` `#7e8984` `#b3beb8` `#e7efeb` |
| accent | `#f8fefd` `#ecfcf8` `#d6f7ef` `#bef1e6` `#a9e8db` `#92ddce` `#78cdbd` `#4fb9a7` `#008474` `#007768` `#007465` `#01362f` | `#0e1312` `#0f1b19` `#0d2a25` `#01362f` `#004239` `#005146` `#006457` `#007e6e` `#008474` `#007768` `#78d9c6` `#c8fbf0` |
| red | `#fffcfb` `#fff5f4` `#ffe9e6` `#ffdbd6` `#ffcbc4` `#ffb7ae` `#ff9b90` `#fd7468` `#d73431` `#c92324` `#ac312c` `#521613` | `#17100f` `#251311` `#3c1714` `#521613` `#651815` `#7c1d1a` `#952925` `#ba3630` `#e6443d` `#d73431` `#ffaba1` `#ffe9e6` |
| amber | `#fffcf9` `#fff6eb` `#ffebd1` `#ffdfb4` `#fed193` `#f7c277` `#e8af5a` `#d9951e` `#fcab00` `#eba000` `#865900` `#402800` | `#14110d` `#1f170b` `#322003` `#402800` `#4d3100` `#5e3d00` `#744c00` `#916100` `#fcab00` `#eba000` `#f7b654` `#ffebd1` |
| green | `#f9fffa` `#eefcf0` `#daf8df` `#c6f2cd` `#b3e9bd` `#9edfab` `#87ce96` `#64bb79` `#25984d` `#0e8c41` `#21763c` `#0f371b` | `#0f130f` `#111b13` `#122a18` `#0f371b` `#0e431f` `#105327` `#1b6533` `#248042` `#3eab5e` `#2e9e52` `#89da9b` `#cffcd7` |

### Iris: violet-grey with an iris accent

| Role | Light | Dark |
|---|---|---|
| `--bg-window` | `#f1f0f7` (gray-3) | `#0f0f11` (gray-1) |
| `--bg-pane` | `#fdfdff` (gray-1) | `#151417` (gray-2) |
| `--bg-nav` | `#f9f8fd` (gray-2) | `#151417` (gray-2) |
| `--bg-chrome` | `#f9f8fd` (gray-2) | `#1d1c21` (gray-3) |
| `--bg-editor` | `#fdfdff` (gray-1) | `#0f0f11` (gray-1) |
| `--bg-raised` | `#fdfdff` (gray-1) | `#1d1c21` (gray-3) |
| `--bg-control` | `#f1f0f7` (gray-3) | `#24232a` (gray-4) |
| `--bg-control-hover` | `#eae9f2` (gray-4) | `#2b2a31` (gray-5) |
| `--bg-hover` | `#f1f0f7` (gray-3) | `#24232a` (gray-4) |
| `--bg-selected` | `#e1e1ff` (accent-4) | `#2b2556` (accent-4) |
| `--bg-selected-hover` | `#d4d4ff` (accent-5) | `#342d6b` (accent-5) |
| `--border-subtle` | `#dbdae4` (gray-6) | `#333239` (gray-6) |
| `--border-input` | `#d1d0db` (gray-7) | `#3f3f47` (gray-7) |
| `--border-strong` | `#bdbcc8` (gray-8) | `#55545e` (gray-8) |
| `--text` | `#1a1a20` (gray-12) | `#ececf5` (gray-12) |
| `--text-muted` | `#63626c` (gray-11) | `#bab9c5` (gray-11) |
| `--text-faint` | `#868491` (gray-9) | `#7a7985` (gray-9) |
| `--text-accent` | `#5d51b5` (accent-11) | `#bdbcff` (accent-11) |
| `--accent` | `#6652d3` (accent-9) | `#6e5bdd` (accent-9) |
| `--accent-hover` | `#5b45c5` (accent-10) | `#634ecf` (accent-10) |
| `--danger` | `#ac312c` (red-11) | `#ffaba1` (red-11) |
| `--danger-solid` | `#d73431` (red-9) | `#e6443d` (red-9) |
| `--danger-bg` | `#ffe9e6` (red-3) | `#3c1714` (red-3) |
| `--warning` | `#865900` (amber-11) | `#f7b654` (amber-11) |
| `--warning-solid` | `#fcab00` (amber-9) | `#fcab00` (amber-9) |
| `--warning-bg` | `#ffebd1` (amber-3) | `#322003` (amber-3) |
| `--success` | `#21763c` (green-11) | `#89da9b` (green-11) |
| `--success-solid` | `#25984d` (green-9) | `#3eab5e` (green-9) |
| `--text-on-accent` | `#ffffff` (white) | `#ffffff` (white) |
| `--accent-line` | `#6652d3` (accent-9) | `#6e5bdd` (accent-9) |
| `--focus-ring` | `#6652d3` (accent-9) | `#6e5bdd` (accent-9) |

Lowest text pair: light text-muted on bg-selected 4.70:1; dark text-on-accent on accent 5.00:1.

Base ramps, steps 1 to 12:

| Ramp | Light | Dark |
|---|---|---|
| gray | `#fdfdff` `#f9f8fd` `#f1f0f7` `#eae9f2` `#e2e2eb` `#dbdae4` `#d1d0db` `#bdbcc8` `#868491` `#7a7985` `#63626c` `#1a1a20` | `#0f0f11` `#151417` `#1d1c21` `#24232a` `#2b2a31` `#333239` `#3f3f47` `#55545e` `#7a7985` `#868491` `#bab9c5` `#ececf5` |
| accent | `#fcfcff` `#f7f7ff` `#ecedff` `#e1e1ff` `#d4d4ff` `#c6c5ff` `#b3b0ff` `#9c95ff` `#6652d3` `#5b45c5` `#5d51b5` `#2b2556` | `#111117` `#171625` `#221f3e` `#2b2556` `#342d6b` `#413783` `#50459d` `#6558c4` `#6e5bdd` `#634ecf` `#bdbcff` `#ecedff` |
| red | `#fffcfb` `#fff5f4` `#ffe9e6` `#ffdbd6` `#ffcbc4` `#ffb7ae` `#ff9b90` `#fd7468` `#d73431` `#c92324` `#ac312c` `#521613` | `#17100f` `#251311` `#3c1714` `#521613` `#651815` `#7c1d1a` `#952925` `#ba3630` `#e6443d` `#d73431` `#ffaba1` `#ffe9e6` |
| amber | `#fffcf9` `#fff6eb` `#ffebd1` `#ffdfb4` `#fed193` `#f7c277` `#e8af5a` `#d9951e` `#fcab00` `#eba000` `#865900` `#402800` | `#14110d` `#1f170b` `#322003` `#402800` `#4d3100` `#5e3d00` `#744c00` `#916100` `#fcab00` `#eba000` `#f7b654` `#ffebd1` |
| green | `#f9fffa` `#eefcf0` `#daf8df` `#c6f2cd` `#b3e9bd` `#9edfab` `#87ce96` `#64bb79` `#25984d` `#0e8c41` `#21763c` `#0f371b` | `#0f130f` `#111b13` `#122a18` `#0f371b` `#0e431f` `#105327` `#1b6533` `#248042` `#3eab5e` `#2e9e52` `#89da9b` `#cffcd7` |

<!-- tokens:end -->
