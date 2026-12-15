# F24 style and themes (D3, for owner gate 2)

Step D3 of [plan-f24-ux-overhaul.md](../../plan-f24-ux-overhaul.md), second half. The Pad navigator (gate 1) now has two styles and twelve themes. The themes are popular published editor themes, each with its own light version where one exists, and none is made up (owner request 2026-12-15). Open [proto/index.html](proto/index.html): the bar at the top picks the style, the theme and light or dark (Auto follows the system), and Settings has the same three rows. Every theme works with every style: a **style** is the shape (radius, density, type faces, how panes sit), a **theme** is the colours.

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

Shaped after Material Design 3 (base, semantic and component tiers). [proto/themes.data.mjs](proto/themes.data.mjs) holds each theme's palette and how its colours map onto the roles; [proto/themes.mjs](proto/themes.mjs) reads it, checks contrast and writes [proto/themes.css](proto/themes.css) and the tables below. Run `node themes.mjs` in `proto/` after a change.

1. **Base**: each theme's own palette, under the theme's own names and values, copied from its source (`--p-base`, `--p-mauve`, `--p-bg-dim` ...). Nothing in this tier is invented.
2. **Semantic**: the roles a screen speaks in, per theme and scheme. Each role names one palette colour, or a tint of two of them (`color-mix`) where the theme has no colour for it: the selection fill (the accent over the editor, 16 % dark and 12 % light, unless the theme has a selection colour), its hover, and the error and warning banners. A role a theme leaves out takes the default in `themes.mjs`.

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
   | `--accent-line` | Selection lines: the cap ring, an on switch, the focused tab's mark. It is the accent where that reaches 3:1 on the editor, else the accent's text colour (duckyPad light) |
   | `--focus-ring` | Keyboard focus, the same colour as `--accent-line` |
   | `--danger`, `--danger-solid`, `--danger-bg` | Error text, an error dot, an error banner |
   | `--warning`, `--warning-solid`, `--warning-bg` | Unsaved marks and the USE_UH fix bar |
   | `--success`, `--success-solid` | Connected, the header's OK dot |
3. **Component**: roles of one control, from the semantic tier, in `tokens.css`: `--tab-active-bg`, `--tab-active-text`, `--row-selected-bg`, `--row-hover-bg`, `--cap-ring`, `--switch-on`, `--switch-off`, `--switch-knob`, `--seg-active-bg`, `--header-chrome`, `--float-bg`, `--scrim`, `--shadow-control`, `--shadow-float`, `--scrollbar`. The drawn pad's hardware colours (`--device-*`, `--metal`, `--oled`, `--cap-empty`) are fixed in every theme, as the app has them.

### The themes

The four themes drafted earlier (Graphite, Amber, Sage, Iris) were made up; the owner asked for published ones instead, so they are gone. These are the published themes, with the versions used:

| Theme | Dark | Light | Accent used | Source |
|---|---|---|---|---|
| duckyPad | today's app | today's app | duckyPad yellow | `app/src/styles.css` (the B1 baseline, kept to compare) |
| One | One Dark Pro | One Light | blue | Binaryify/OneDark-Pro, akamud/vscode-theme-onelight, Atom One |
| Catppuccin | Mocha | Latte | mauve | catppuccin/palette |
| Tokyo Night | Night | Day | blue | folke/tokyonight.nvim |
| Gruvbox | dark, medium | light, medium | orange | morhetz/gruvbox |
| Dracula | Dracula | Alucard | purple | draculatheme.com/spec |
| Solarized | dark | light | blue | ethanschoonover.com/solarized |
| Rosé Pine | Rosé Pine | Dawn | iris | rose-pine/palette |
| GitHub | Dark Default | Light Default | blue | primer/github-vscode-theme, Primer primitives |
| Everforest | dark, medium | light, medium | green | sainnhe/everforest |
| Cobalt2 | Cobalt2 | none | yellow | wesbos/cobalt2-vscode |
| Nord | Nord | none | frost blue | nordtheme.com |

Cobalt2 and Nord publish no light version, so they show their dark version in light and Auto too, and the picker marks them "dark only". Each table under Token values names the palette colour every role takes.

### Contrast

`themes.mjs` checks 26 pairs in each theme and scheme (572 in all, over the 22 versions): body and muted text on every background they sit on (AA, 4.5:1), accent text on the editor and the selection, the label on the accent fill, error text on the editor, the chrome and its banner, and at 3:1 incidental text (placeholders, line numbers), `--accent-line` on the editor (WCAG 1.4.11) and the warning and success dots.

The colours are the themes' own, so a miss is reported, not fixed: changing a colour would make the theme no longer the published one. 165 pairs fall short. Most are muted text (Dracula's Comment, Everforest's grey) and the light versions of Solarized, Tokyo Night, Rosé Pine and Everforest, which are low-contrast by design. GitHub, Catppuccin Mocha, Rosé Pine (dark) and duckyPad miss two or fewer. Each theme's misses are listed under its table.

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
| Every text pair passes AA in every theme | No: published themes keep their own colours; `themes.mjs` lists each miss | The same |
| Hover, focus and disabled states; focus always visible | Yes; the code area shows focus by its caret | Yes |
| One duration and easing, none for reduced motion | Yes, except the pad's Rotate | Yes |
| Empty, loading and error states for every region | Empty states for the editor and the user header; the rest is B3 | The same |

## Questions for gate 2

1. Which style ships: Soft or Studio?
2. Which themes ship, and which is the default? The polish bar asks for AA in every theme; the published themes miss it in places (listed below). Ship them as they are, ship only those that pass, or keep the AA rule for the default theme only?
3. In Soft, are the pill buttons and the card panes right, given that the polish bar asked for one control radius and flat panes?
4. The drawn pad keeps its hardware colours in every theme. Should any theme tint it?

## Token values

Written by `themes.mjs`; each role shows its hex value and the palette colour it names, in the theme's own words.

<!-- tokens:start -->

### duckyPad

Today's app palette (app/src/styles.css), the B1 baseline. Source: `app/src/styles.css`.

| Role | Light | Dark |
|---|---|---|
| `--bg-window` | `#e1e4e9` canvas | `#0f1012` canvas |
| `--bg-nav` | `#f4f5f7` chrome | `#1a1c20` chrome |
| `--bg-chrome` | `#f4f5f7` chrome | `#1a1c20` chrome |
| `--bg-editor` | `#ffffff` surface | `#22252a` surface |
| `--bg-pane` | `#ffffff` surface | `#22252a` surface |
| `--bg-raised` | `#ffffff` surface | `#2b2f35` surface-2 |
| `--bg-control` | `#eceef2` surface-2 | `#2b2f35` surface-2 |
| `--bg-control-hover` | `#d8dbe1` line | `#3d424a` line-2 |
| `--bg-hover` | `#eceef2` surface-2 | `#2b2f35` surface-2 |
| `--bg-selected` | `#fff8e4` accent 12% + surface | `#453e27` accent 16% + surface |
| `--bg-selected-hover` | `#fff4d6` accent 18% + surface | `#574b26` accent 24% + surface |
| `--border-subtle` | `#d8dbe1` line | `#2e3238` line |
| `--border-input` | `#d8dbe1` line | `#2e3238` line |
| `--border-strong` | `#bfc5ce` line-2 | `#3d424a` line-2 |
| `--text` | `#15171b` ink | `#ecedef` ink |
| `--text-muted` | `#474e59` ink-2 | `#aeb4bd` ink-2 |
| `--text-faint` | `#5c636f` ink-3 | `#959ca7` ink-3 |
| `--text-accent` | `#855a00` accent-ink | `#ffc940` accent-ink |
| `--accent` | `#ffc21a` accent | `#ffc21a` accent |
| `--accent-hover` | `#f2b200` accent-hover | `#ffd045` accent-hover |
| `--text-on-accent` | `#1f1700` on-accent | `#1f1700` on-accent |
| `--accent-line` | `#a67a00` accent-line | `#ffc21a` accent-line |
| `--focus-ring` | `#a67a00` accent-line | `#ffc21a` accent-line |
| `--danger` | `#b3261e` danger | `#ff8e86` danger |
| `--danger-bg` | `#f7e9e9` danger 10% + surface | `#383033` danger 10% + surface |
| `--warning-solid` | `#8f5600` warn | `#f0b44c` warn |
| `--warning-bg` | `#f2ebe0` warn 12% + surface | `#3b362e` warn 12% + surface |
| `--success-solid` | `#157347` ok | `#4fcb8c` ok |

Light: every checked pair passes.

Dark: every checked pair passes.

### One

One Dark Pro (Binaryify/OneDark-Pro) and One Light (akamud/vscode-theme-onelight), the VS Code ports of Atom One. Source: <https://raw.githubusercontent.com/Binaryify/OneDark-Pro/master/themes/OneDark-Pro.json>, <https://raw.githubusercontent.com/akamud/vscode-theme-onelight/master/themes/OneLight.json>, <https://raw.githubusercontent.com/atom/one-dark-syntax/master/styles/colors.less>, <https://raw.githubusercontent.com/atom/one-light-syntax/master/styles/colors.less>.

| Role | Light | Dark |
|---|---|---|
| `--bg-window` | `#eaeaeb` sideBar.background | `#21252b` sideBar.background |
| `--bg-nav` | `#eaeaeb` sideBar.background | `#21252b` sideBar.background |
| `--bg-chrome` | `#eaeaeb` sideBar.background | `#21252b` sideBar.background |
| `--bg-editor` | `#fafafa` editor.background | `#282c34` editor.background |
| `--bg-pane` | `#fafafa` editor.background | `#282c34` editor.background |
| `--bg-raised` | `#ffffff` input.background | `#21252b` sideBar.background |
| `--bg-control` | `#dbdbdc` list.activeSelectionBackground | `#2c313a` list.hoverBackground |
| `--bg-control-hover` | `#9d9d9f` editorLineNumber.foreground | `#404754` button.background |
| `--bg-hover` | `#dbdbdc` list.activeSelectionBackground | `#2c313a` list.hoverBackground |
| `--bg-selected` | `#e7eaf9` button.background 12% + editor.background | `#314152` hue-2 16% + editor.background |
| `--bg-selected-hover` | `#dde1f8` button.background 18% + editor.background | `#364b61` hue-2 24% + editor.background |
| `--border-subtle` | `#dbdbdc` list.activeSelectionBackground | `#3e4452` focusBorder |
| `--border-input` | `#dbdbdc` list.activeSelectionBackground | `#3e4452` focusBorder |
| `--border-strong` | `#9d9d9f` editorLineNumber.foreground | `#495162` editorLineNumber.foreground |
| `--text` | `#383a42` editor.foreground | `#abb2bf` mono-1 |
| `--text-muted` | `#696c77` mono-2 | `#828997` mono-2 |
| `--text-faint` | `#696c77` mono-2 | `#636d83` syntax-gutter |
| `--text-accent` | `#4078f2` hue-2 | `#61afef` hue-2 |
| `--accent` | `#5871ef` button.background | `#61afef` hue-2 |
| `--accent-hover` | `#5369d5` button.background 85% + editor.foreground | `#6cafe8` hue-2 85% + mono-1 |
| `--text-on-accent` | `#ffffff` input.background | `#282c34` editor.background |
| `--accent-line` | `#5871ef` button.background | `#61afef` hue-2 |
| `--focus-ring` | `#5871ef` button.background | `#61afef` hue-2 |
| `--danger` | `#ca1243` hue-5-2 | `#e06c75` hue-5 |
| `--danger-bg` | `#f5e3e8` hue-5-2 10% + editor.background | `#3a323b` hue-5 10% + editor.background |
| `--warning-solid` | `#c18401` hue-6-2 | `#d19a66` hue-6 |
| `--warning-bg` | `#f3ecdc` hue-6-2 12% + editor.background | `#3c393a` hue-6 12% + editor.background |
| `--success-solid` | `#50a14f` hue-4 | `#98c379` hue-4 |

Light: 10 pairs under the bar, kept as published: text-muted on bg-window 4.35:1 (needs 4.5); text-muted on bg-nav 4.35:1 (needs 4.5); text-muted on bg-chrome 4.35:1 (needs 4.5); text-muted on bg-control 3.78:1 (needs 4.5); text-muted on bg-selected 4.37:1 (needs 4.5); text-accent on bg-editor 3.88:1 (needs 4.5); text-accent on bg-selected 3.38:1 (needs 4.5); text-on-accent on accent 4.18:1 (needs 4.5); warning-solid on bg-nav 2.66:1 (needs 3); success-solid on bg-nav 2.67:1 (needs 3).

Dark: 13 pairs under the bar, kept as published: text-muted on bg-window 4.38:1 (needs 4.5); text-muted on bg-nav 4.38:1 (needs 4.5); text-muted on bg-chrome 4.38:1 (needs 4.5); text-muted on bg-editor 3.98:1 (needs 4.5); text-muted on bg-raised 4.38:1 (needs 4.5); text-muted on bg-control 3.72:1 (needs 4.5); text-muted on bg-selected 2.97:1 (needs 4.5); text-accent on bg-selected 4.42:1 (needs 4.5); danger on bg-editor 4.38:1 (needs 4.5); danger on danger-bg 3.87:1 (needs 4.5); text-faint on bg-editor 2.70:1 (needs 3); text-faint on bg-chrome 2.97:1 (needs 3); text-faint on bg-nav 2.97:1 (needs 3).

### Catppuccin

Mocha (dark) and Latte (light), mauve accent. Source: <https://raw.githubusercontent.com/catppuccin/palette/main/palette.json>.

| Role | Light | Dark |
|---|---|---|
| `--bg-window` | `#dce0e8` crust | `#11111b` crust |
| `--bg-nav` | `#e6e9ef` mantle | `#181825` mantle |
| `--bg-chrome` | `#e6e9ef` mantle | `#181825` mantle |
| `--bg-editor` | `#eff1f5` base | `#1e1e2e` base |
| `--bg-pane` | `#eff1f5` base | `#1e1e2e` base |
| `--bg-raised` | `#eff1f5` base | `#181825` mantle |
| `--bg-control` | `#ccd0da` surface0 | `#313244` surface0 |
| `--bg-control-hover` | `#bcc0cc` surface1 | `#45475a` surface1 |
| `--bg-hover` | `#ccd0da` surface0 | `#313244` surface0 |
| `--bg-selected` | `#e3dbf4` mauve 12% + base | `#3a344e` mauve 16% + base |
| `--bg-selected-hover` | `#dcd0f4` mauve 18% + base | `#483f5e` mauve 24% + base |
| `--border-subtle` | `#ccd0da` surface0 | `#313244` surface0 |
| `--border-input` | `#ccd0da` surface0 | `#313244` surface0 |
| `--border-strong` | `#acb0be` surface2 | `#585b70` surface2 |
| `--text` | `#4c4f69` text | `#cdd6f4` text |
| `--text-muted` | `#5c5f77` subtext1 | `#a6adc8` subtext0 |
| `--text-faint` | `#7c7f93` overlay2 | `#7f849c` overlay1 |
| `--text-accent` | `#8839ef` mauve | `#cba6f7` mauve |
| `--accent` | `#8839ef` mauve | `#cba6f7` mauve |
| `--accent-hover` | `#7f3cdb` mauve 85% + text | `#cbadf7` mauve 85% + text |
| `--text-on-accent` | `#eff1f5` base | `#11111b` crust |
| `--accent-line` | `#8839ef` mauve | `#cba6f7` mauve |
| `--focus-ring` | `#8839ef` mauve | `#cba6f7` mauve |
| `--danger` | `#d20f39` red | `#f38ba8` red |
| `--danger-bg` | `#ecdae2` red 10% + base | `#33293a` red 10% + base |
| `--warning-solid` | `#df8e1d` yellow | `#f9e2af` yellow |
| `--warning-bg` | `#ede5db` yellow 12% + base | `#38363d` yellow 12% + base |
| `--success-solid` | `#40a02b` green | `#a6e3a1` green |

Light: 6 pairs under the bar, kept as published: text-muted on bg-control 4.05:1 (needs 4.5); text-accent on bg-selected 4.05:1 (needs 4.5); danger on bg-chrome 4.46:1 (needs 4.5); danger on danger-bg 4.06:1 (needs 4.5); warning-solid on bg-nav 2.15:1 (needs 3); success-solid on bg-nav 2.75:1 (needs 3).

Dark: every checked pair passes.

### Tokyo Night

Night (dark) and Day (light), folke/tokyonight.nvim. Source: <https://raw.githubusercontent.com/folke/tokyonight.nvim/main/extras/lua/tokyonight_night.lua>, <https://raw.githubusercontent.com/folke/tokyonight.nvim/main/extras/lua/tokyonight_day.lua>.

| Role | Light | Dark |
|---|---|---|
| `--bg-window` | `#d0d5e3` bg_dark | `#16161e` bg_dark |
| `--bg-nav` | `#d0d5e3` bg_dark | `#16161e` bg_dark |
| `--bg-chrome` | `#d0d5e3` bg_dark | `#16161e` bg_dark |
| `--bg-editor` | `#e1e2e7` bg | `#1a1b26` bg |
| `--bg-pane` | `#e1e2e7` bg | `#1a1b26` bg |
| `--bg-raised` | `#e1e2e7` bg | `#16161e` bg_dark |
| `--bg-control` | `#c4c8da` bg_highlight | `#292e42` bg_highlight |
| `--bg-control-hover` | `#a8aecb` fg_gutter | `#3b4261` fg_gutter |
| `--bg-hover` | `#c4c8da` bg_highlight | `#292e42` bg_highlight |
| `--bg-selected` | `#b7c1e3` bg_visual | `#283457` bg_visual |
| `--bg-selected-hover` | `#c1d0e7` blue 18% + bg | `#313b58` blue 24% + bg |
| `--border-subtle` | `#b4b5b9` border | `#292e42` bg_highlight |
| `--border-input` | `#b4b5b9` border | `#292e42` bg_highlight |
| `--border-strong` | `#a8aecb` fg_gutter | `#3b4261` fg_gutter |
| `--text` | `#3760bf` fg | `#c0caf5` fg |
| `--text-muted` | `#68709a` dark5 | `#a9b1d6` fg_dark |
| `--text-faint` | `#68709a` dark5 | `#737aa2` dark5 |
| `--text-accent` | `#3760bf` fg | `#7aa2f7` blue |
| `--accent` | `#2e7de9` blue | `#7aa2f7` blue |
| `--accent-hover` | `#2f79e3` blue 85% + fg | `#85a8f7` blue 85% + fg |
| `--text-on-accent` | `#e1e2e7` bg | `#1a1b26` bg |
| `--accent-line` | `#2e7de9` blue | `#7aa2f7` blue |
| `--focus-ring` | `#2e7de9` blue | `#7aa2f7` blue |
| `--danger` | `#c64343` red1 | `#f7768e` red |
| `--danger-bg` | `#ded2d7` red1 10% + bg | `#302430` red 10% + bg |
| `--warning-solid` | `#8c6c3e` yellow | `#e0af68` yellow |
| `--warning-bg` | `#d7d4d3` yellow 12% + bg | `#322d2e` yellow 12% + bg |
| `--success-solid` | `#587539` green | `#9ece6a` green |

Light: 17 pairs under the bar, kept as published: text on bg-window 3.99:1 (needs 4.5); text on bg-nav 3.99:1 (needs 4.5); text on bg-chrome 3.99:1 (needs 4.5); text on bg-control 3.52:1 (needs 4.5); text on bg-selected 3.28:1 (needs 4.5); text-muted on bg-window 3.27:1 (needs 4.5); text-muted on bg-nav 3.27:1 (needs 4.5); text-muted on bg-chrome 3.27:1 (needs 4.5); text-muted on bg-editor 3.71:1 (needs 4.5); text-muted on bg-raised 3.71:1 (needs 4.5); text-muted on bg-control 2.89:1 (needs 4.5); text-muted on bg-selected 2.69:1 (needs 4.5); text-accent on bg-selected 3.28:1 (needs 4.5); text-on-accent on accent 3.11:1 (needs 4.5); danger on bg-editor 3.79:1 (needs 4.5); danger on bg-chrome 3.34:1 (needs 4.5); danger on danger-bg 3.34:1 (needs 4.5).

Dark: every checked pair passes.

### Gruvbox

Dark and light, morhetz/gruvbox (medium contrast); bright accents in dark, faded in light. Source: <https://raw.githubusercontent.com/morhetz/gruvbox/master/colors/gruvbox.vim>.

| Role | Light | Dark |
|---|---|---|
| `--bg-window` | `#ebdbb2` light1 | `#1d2021` dark0_hard |
| `--bg-nav` | `#f2e5bc` light0_soft | `#1d2021` dark0_hard |
| `--bg-chrome` | `#f2e5bc` light0_soft | `#32302f` dark0_soft |
| `--bg-editor` | `#fbf1c7` light0 | `#282828` dark0 |
| `--bg-pane` | `#fbf1c7` light0 | `#282828` dark0 |
| `--bg-raised` | `#f9f5d7` light0_hard | `#3c3836` dark1 |
| `--bg-control` | `#ebdbb2` light1 | `#3c3836` dark1 |
| `--bg-control-hover` | `#d5c4a1` light2 | `#504945` dark2 |
| `--bg-hover` | `#ebdbb2` light1 | `#3c3836` dark1 |
| `--bg-selected` | `#f2dbaf` faded_orange 12% + light0 | `#4a3626` bright_orange 16% + dark0 |
| `--bg-selected-hover` | `#edd0a4` faded_orange 18% + light0 | `#5b3d24` bright_orange 24% + dark0 |
| `--border-subtle` | `#d5c4a1` light2 | `#3c3836` dark1 |
| `--border-input` | `#d5c4a1` light2 | `#3c3836` dark1 |
| `--border-strong` | `#bdae93` light3 | `#665c54` dark3 |
| `--text` | `#3c3836` dark1 | `#ebdbb2` light1 |
| `--text-muted` | `#7c6f64` dark4 | `#a89984` light4 |
| `--text-faint` | `#928374` gray_244 | `#928374` gray_245 |
| `--text-accent` | `#af3a03` faded_orange | `#fe8019` bright_orange |
| `--accent` | `#af3a03` faded_orange | `#fe8019` bright_orange |
| `--accent-hover` | `#9e3a0b` faded_orange 85% + dark1 | `#fb8e30` bright_orange 85% + light1 |
| `--text-on-accent` | `#fbf1c7` light0 | `#282828` dark0 |
| `--accent-line` | `#af3a03` faded_orange | `#fe8019` bright_orange |
| `--focus-ring` | `#af3a03` faded_orange | `#fe8019` bright_orange |
| `--danger` | `#9d0006` faded_red | `#fb4934` bright_red |
| `--danger-bg` | `#f2d9b4` faded_red 10% + light0 | `#3d2b29` bright_red 10% + dark0 |
| `--warning-solid` | `#b57614` faded_yellow | `#fabd2f` bright_yellow |
| `--warning-bg` | `#f3e2b2` faded_yellow 12% + light0 | `#413a29` bright_yellow 12% + dark0 |
| `--success-solid` | `#79740e` faded_green | `#b8bb26` bright_green |

Light: 9 pairs under the bar, kept as published: text-muted on bg-window 3.55:1 (needs 4.5); text-muted on bg-nav 3.87:1 (needs 4.5); text-muted on bg-chrome 3.87:1 (needs 4.5); text-muted on bg-editor 4.29:1 (needs 4.5); text-muted on bg-raised 4.42:1 (needs 4.5); text-muted on bg-control 3.55:1 (needs 4.5); text-muted on bg-selected 3.60:1 (needs 4.5); text-faint on bg-chrome 2.92:1 (needs 3); text-faint on bg-nav 2.92:1 (needs 3).

Dark: 6 pairs under the bar, kept as published: text-muted on bg-raised 4.17:1 (needs 4.5); text-muted on bg-control 4.17:1 (needs 4.5); text-muted on bg-selected 4.09:1 (needs 4.5); danger on bg-editor 4.29:1 (needs 4.5); danger on bg-chrome 3.82:1 (needs 4.5); danger on danger-bg 3.87:1 (needs 4.5).

### Dracula

Dracula (dark) and Alucard (light), the official spec. Source: <https://draculatheme.com/spec>.

| Role | Light | Dark |
|---|---|---|
| `--bg-window` | `#dedccf` Background Light | `#191a21` Background Darker |
| `--bg-nav` | `#ece9df` Background Lighter | `#21222c` Background Dark |
| `--bg-chrome` | `#ece9df` Background Lighter | `#21222c` Background Dark |
| `--bg-editor` | `#fffbeb` Background | `#282a36` Background |
| `--bg-pane` | `#fffbeb` Background | `#282a36` Background |
| `--bg-raised` | `#efeddc` Floating interactive | `#343746` Background Light |
| `--bg-control` | `#dedccf` Background Light | `#343746` Background Light |
| `--bg-control-hover` | `#ceccc0` Background Dark | `#424450` Background Lighter |
| `--bg-hover` | `#dedccf` Background Light | `#343746` Background Light |
| `--bg-selected` | `#cfcfde` Selection | `#44475a` Selection |
| `--bg-selected-hover` | `#e3dbe5` Purple 18% + Background | `#4c4365` Purple 24% + Background |
| `--border-subtle` | `#dedccf` Background Light | `#343746` Background Light |
| `--border-input` | `#dedccf` Background Light | `#343746` Background Light |
| `--border-strong` | `#bcbab3` Background Darker | `#6272a4` Comment |
| `--text` | `#1f1f1f` Foreground | `#f8f8f2` Foreground |
| `--text-muted` | `#6c664b` Comment | `#6272a4` Comment |
| `--text-faint` | `#6c664b` Comment | `#6272a4` Comment |
| `--text-accent` | `#644ac9` Purple | `#bd93f9` Purple |
| `--accent` | `#644ac9` Purple | `#bd93f9` Purple |
| `--accent-hover` | `#5a44b0` Purple 85% + Foreground | `#c6a2f8` Purple 85% + Foreground |
| `--text-on-accent` | `#fffbeb` Background | `#282a36` Background |
| `--accent-line` | `#644ac9` Purple | `#bd93f9` Purple |
| `--focus-ring` | `#644ac9` Purple | `#bd93f9` Purple |
| `--danger` | `#cb3a2a` Red | `#ff5555` Red |
| `--danger-bg` | `#fae8d8` Red 10% + Background | `#3e2e39` Red 10% + Background |
| `--warning-solid` | `#a34d14` Orange | `#ffb86c` Orange |
| `--warning-bg` | `#f4e6d1` Orange 12% + Background | `#423b3c` Orange 12% + Background |
| `--success-solid` | `#14710a` Green | `#50fa7b` Green |

Light: 6 pairs under the bar, kept as published: text-muted on bg-window 4.19:1 (needs 4.5); text-muted on bg-control 4.19:1 (needs 4.5); text-muted on bg-selected 3.75:1 (needs 4.5); text-accent on bg-selected 4.05:1 (needs 4.5); danger on bg-chrome 4.14:1 (needs 4.5); danger on danger-bg 4.21:1 (needs 4.5).

Dark: 9 pairs under the bar, kept as published: text-muted on bg-window 3.68:1 (needs 4.5); text-muted on bg-nav 3.36:1 (needs 4.5); text-muted on bg-chrome 3.36:1 (needs 4.5); text-muted on bg-editor 3.03:1 (needs 4.5); text-muted on bg-raised 2.51:1 (needs 4.5); text-muted on bg-control 2.51:1 (needs 4.5); text-muted on bg-selected 1.94:1 (needs 4.5); text-accent on bg-selected 3.79:1 (needs 4.5); danger on danger-bg 4.04:1 (needs 4.5).

### Solarized

Dark and light, Ethan Schoonover. Source: <https://ethanschoonover.com/solarized/>.

| Role | Light | Dark |
|---|---|---|
| `--bg-window` | `#eee8d5` base2 | `#002b36` base03 |
| `--bg-nav` | `#eee8d5` base2 | `#073642` base02 |
| `--bg-chrome` | `#eee8d5` base2 | `#073642` base02 |
| `--bg-editor` | `#fdf6e3` base3 | `#002b36` base03 |
| `--bg-pane` | `#fdf6e3` base3 | `#002b36` base03 |
| `--bg-raised` | `#fdf6e3` base3 | `#073642` base02 |
| `--bg-control` | `#d7d6c8` base1 25% + base2 | `#073642` base02 |
| `--bg-control-hover` | `#c5c8be` base1 45% + base2 | `#30525c` base01 50% + base02 |
| `--bg-hover` | `#d7d6c8` base1 25% + base2 | `#073642` base02 |
| `--bg-selected` | `#e3e9e1` blue 12% + base3 | `#063a4f` blue 16% + base03 |
| `--bg-selected-hover` | `#d6e3e0` blue 18% + base3 | `#09425b` blue 24% + base03 |
| `--border-subtle` | `#caccc0` base1 40% + base2 | `#073642` base02 |
| `--border-input` | `#caccc0` base1 40% + base2 | `#073642` base02 |
| `--border-strong` | `#93a1a1` base1 | `#586e75` base01 |
| `--text` | `#586e75` base01 | `#93a1a1` base1 |
| `--text-muted` | `#657b83` base00 | `#839496` base0 |
| `--text-faint` | `#93a1a1` base1 | `#586e75` base01 |
| `--text-accent` | `#586e75` base01 | `#268bd2` blue |
| `--accent` | `#268bd2` blue | `#268bd2` blue |
| `--accent-hover` | `#2e87c4` blue 85% + base01 | `#368ecb` blue 85% + base1 |
| `--text-on-accent` | `#fdf6e3` base3 | `#002b36` base03 |
| `--accent-line` | `#268bd2` blue | `#268bd2` blue |
| `--focus-ring` | `#268bd2` blue | `#268bd2` blue |
| `--danger` | `#dc322f` red | `#dc322f` red |
| `--danger-bg` | `#fae2d1` red 10% + base3 | `#162c35` red 10% + base03 |
| `--warning-solid` | `#b58900` yellow | `#b58900` yellow |
| `--warning-bg` | `#f4e9c8` yellow 12% + base3 | `#163630` yellow 12% + base03 |
| `--success-solid` | `#859900` green | `#859900` green |

Light: 22 pairs under the bar, kept as published: text on bg-window 4.39:1 (needs 4.5); text on bg-nav 4.39:1 (needs 4.5); text on bg-chrome 4.39:1 (needs 4.5); text on bg-control 3.68:1 (needs 4.5); text on bg-selected 4.36:1 (needs 4.5); text-muted on bg-window 3.64:1 (needs 4.5); text-muted on bg-nav 3.64:1 (needs 4.5); text-muted on bg-chrome 3.64:1 (needs 4.5); text-muted on bg-editor 4.13:1 (needs 4.5); text-muted on bg-raised 4.13:1 (needs 4.5); text-muted on bg-control 3.04:1 (needs 4.5); text-muted on bg-selected 3.61:1 (needs 4.5); text-accent on bg-selected 4.36:1 (needs 4.5); text-on-accent on accent 3.41:1 (needs 4.5); danger on bg-editor 4.29:1 (needs 4.5); danger on bg-chrome 3.77:1 (needs 4.5); danger on danger-bg 3.71:1 (needs 4.5); text-faint on bg-editor 2.48:1 (needs 3); text-faint on bg-chrome 2.18:1 (needs 3); text-faint on bg-nav 2.18:1 (needs 3); warning-solid on bg-nav 2.62:1 (needs 3); success-solid on bg-nav 2.62:1 (needs 3).

Dark: 14 pairs under the bar, kept as published: text-muted on bg-nav 4.11:1 (needs 4.5); text-muted on bg-chrome 4.11:1 (needs 4.5); text-muted on bg-raised 4.11:1 (needs 4.5); text-muted on bg-control 4.11:1 (needs 4.5); text-muted on bg-selected 3.85:1 (needs 4.5); text-accent on bg-editor 4.08:1 (needs 4.5); text-accent on bg-selected 3.31:1 (needs 4.5); text-on-accent on accent 4.08:1 (needs 4.5); danger on bg-editor 3.25:1 (needs 4.5); danger on bg-chrome 2.81:1 (needs 4.5); danger on danger-bg 3.14:1 (needs 4.5); text-faint on bg-editor 2.79:1 (needs 3); text-faint on bg-chrome 2.42:1 (needs 3); text-faint on bg-nav 2.42:1 (needs 3).

### Rosé Pine

Rosé Pine (dark) and Dawn (light), iris accent. Source: <https://raw.githubusercontent.com/rose-pine/palette/main/palette.json>.

| Role | Light | Dark |
|---|---|---|
| `--bg-window` | `#f2e9e1` overlay | `#191724` base |
| `--bg-nav` | `#faf4ed` base | `#1f1d2e` surface |
| `--bg-chrome` | `#faf4ed` base | `#1f1d2e` surface |
| `--bg-editor` | `#fffaf3` surface | `#191724` base |
| `--bg-pane` | `#fffaf3` surface | `#191724` base |
| `--bg-raised` | `#fffaf3` surface | `#26233a` overlay |
| `--bg-control` | `#f2e9e1` overlay | `#26233a` overlay |
| `--bg-control-hover` | `#d3cbcc` muted 35% + overlay | `#433f58` muted 40% + overlay |
| `--bg-hover` | `#f2e9e1` overlay | `#26233a` overlay |
| `--bg-selected` | `#f2ebea` iris 12% + surface | `#342e43` iris 16% + base |
| `--bg-selected-hover` | `#ebe3e6` iris 18% + surface | `#423a53` iris 24% + base |
| `--border-subtle` | `#f2e9e1` overlay | `#26233a` overlay |
| `--border-input` | `#f2e9e1` overlay | `#26233a` overlay |
| `--border-strong` | `#9893a5` muted | `#6e6a86` muted |
| `--text` | `#464261` text | `#e0def4` text |
| `--text-muted` | `#797593` subtle | `#908caa` subtle |
| `--text-faint` | `#9893a5` muted | `#6e6a86` muted |
| `--text-accent` | `#797593` subtle | `#c4a7e7` iris |
| `--accent` | `#907aa9` iris | `#c4a7e7` iris |
| `--accent-hover` | `#85729e` iris 85% + text | `#c8afe9` iris 85% + text |
| `--text-on-accent` | `#fffaf3` surface | `#191724` base |
| `--accent-line` | `#907aa9` iris | `#c4a7e7` iris |
| `--focus-ring` | `#907aa9` iris | `#c4a7e7` iris |
| `--danger` | `#b4637a` love | `#eb6f92` love |
| `--danger-bg` | `#f8ebe7` love 10% + surface | `#2e202f` love 10% + base |
| `--warning-solid` | `#ea9d34` gold | `#f6c177` gold |
| `--warning-bg` | `#fcefdc` gold 12% + surface | `#342b2e` gold 12% + base |
| `--success-solid` | `#286983` pine | `#9ccfd8` foam |

Light: 17 pairs under the bar, kept as published: text-muted on bg-window 3.67:1 (needs 4.5); text-muted on bg-nav 4.02:1 (needs 4.5); text-muted on bg-chrome 4.02:1 (needs 4.5); text-muted on bg-editor 4.23:1 (needs 4.5); text-muted on bg-raised 4.23:1 (needs 4.5); text-muted on bg-control 3.67:1 (needs 4.5); text-muted on bg-selected 3.73:1 (needs 4.5); text-accent on bg-editor 4.23:1 (needs 4.5); text-accent on bg-selected 3.73:1 (needs 4.5); text-on-accent on accent 3.65:1 (needs 4.5); danger on bg-editor 4.04:1 (needs 4.5); danger on bg-chrome 3.84:1 (needs 4.5); danger on danger-bg 3.60:1 (needs 4.5); text-faint on bg-editor 2.87:1 (needs 3); text-faint on bg-chrome 2.73:1 (needs 3); text-faint on bg-nav 2.73:1 (needs 3); warning-solid on bg-nav 2.05:1 (needs 3).

Dark: 1 pair under the bar, kept as published: text-muted on bg-selected 4.03:1 (needs 4.5).

### GitHub

GitHub Dark Default and Light Default (primer/github-vscode-theme, Primer primitives). Source: <https://raw.githubusercontent.com/primer/github-vscode-theme/main/src/theme.js>, <https://unpkg.com/@primer/primitives/dist/css/functional/themes/dark.css>, <https://unpkg.com/@primer/primitives/dist/css/functional/themes/light.css>.

| Role | Light | Dark |
|---|---|---|
| `--bg-window` | `#f6f8fa` bgColor-muted | `#010409` bgColor-inset |
| `--bg-nav` | `#f6f8fa` bgColor-muted | `#010409` bgColor-inset |
| `--bg-chrome` | `#f6f8fa` bgColor-muted | `#010409` bgColor-inset |
| `--bg-editor` | `#ffffff` bgColor-default | `#0d1117` bgColor-default |
| `--bg-pane` | `#ffffff` bgColor-default | `#0d1117` bgColor-default |
| `--bg-raised` | `#ffffff` bgColor-default | `#151b23` bgColor-muted |
| `--bg-control` | `#eff2f5` control-bgColor-hover | `#212830` control-bgColor-rest |
| `--bg-control-hover` | `#d1d9e0` borderColor-default | `#262c36` control-bgColor-hover |
| `--bg-hover` | `#eff2f5` control-bgColor-hover | `#212830` control-bgColor-rest |
| `--bg-selected` | `#e1edfb` bgColor-accent-emphasis 12% + bgColor-default | `#102039` bgColor-accent-emphasis 16% + bgColor-default |
| `--bg-selected-hover` | `#d3e4f8` bgColor-accent-emphasis 18% + bgColor-default | `#11284a` bgColor-accent-emphasis 24% + bgColor-default |
| `--border-subtle` | `#d1d9e0` borderColor-default | `#3d444d` borderColor-default |
| `--border-input` | `#d1d9e0` borderColor-default | `#3d444d` borderColor-default |
| `--border-strong` | `#d1d9e0` borderColor-default | `#3d444d` borderColor-default |
| `--text` | `#1f2328` fgColor-default | `#f0f6fc` fgColor-default |
| `--text-muted` | `#59636e` fgColor-muted | `#9198a1` fgColor-muted |
| `--text-faint` | `#59636e` fgColor-muted | `#9198a1` fgColor-muted |
| `--text-accent` | `#0969da` fgColor-accent | `#4493f8` fgColor-accent |
| `--accent` | `#0969da` bgColor-accent-emphasis | `#1f6feb` bgColor-accent-emphasis |
| `--accent-hover` | `#0c5fbf` bgColor-accent-emphasis 85% + fgColor-default | `#3e83ee` bgColor-accent-emphasis 85% + fgColor-default |
| `--text-on-accent` | `#ffffff` fgColor-onEmphasis | `#ffffff` fgColor-onEmphasis |
| `--accent-line` | `#0969da` bgColor-accent-emphasis | `#1f6feb` bgColor-accent-emphasis |
| `--focus-ring` | `#0969da` bgColor-accent-emphasis | `#1f6feb` bgColor-accent-emphasis |
| `--danger` | `#d1242f` fgColor-danger | `#f85149` fgColor-danger |
| `--danger-bg` | `#fae9ea` fgColor-danger 10% + bgColor-default | `#25171c` fgColor-danger 10% + bgColor-default |
| `--warning-solid` | `#9a6700` fgColor-attention | `#d29922` fgColor-attention |
| `--warning-bg` | `#f3ede0` fgColor-attention 12% + bgColor-default | `#252118` fgColor-attention 12% + bgColor-default |
| `--success-solid` | `#1a7f37` fgColor-success | `#3fb950` fgColor-success |

Light: 2 pairs under the bar, kept as published: text-accent on bg-selected 4.38:1 (needs 4.5); danger on danger-bg 4.47:1 (needs 4.5).

Dark: every checked pair passes.

### Everforest

Dark medium and light medium, sainnhe/everforest. Source: <https://raw.githubusercontent.com/sainnhe/everforest/master/palette.md>.

| Role | Light | Dark |
|---|---|---|
| `--bg-window` | `#efebd4` bg2 | `#232a2e` bg_dim |
| `--bg-nav` | `#f4f0d9` bg1 | `#232a2e` bg_dim |
| `--bg-chrome` | `#f4f0d9` bg1 | `#343f44` bg1 |
| `--bg-editor` | `#fdf6e3` bg0 | `#2d353b` bg0 |
| `--bg-pane` | `#fdf6e3` bg0 | `#2d353b` bg0 |
| `--bg-raised` | `#fdf6e3` bg0 | `#343f44` bg1 |
| `--bg-control` | `#e6e2cc` bg3 | `#3d484d` bg2 |
| `--bg-control-hover` | `#e0dcc7` bg4 | `#475258` bg3 |
| `--bg-hover` | `#e6e2cc` bg3 | `#3d484d` bg2 |
| `--bg-selected` | `#f0f1d2` bg_green | `#425047` bg_green |
| `--bg-selected-hover` | `#e9e7ba` green 18% + bg0 | `#4a564c` green 24% + bg0 |
| `--border-subtle` | `#e6e2cc` bg3 | `#475258` bg3 |
| `--border-input` | `#e6e2cc` bg3 | `#475258` bg3 |
| `--border-strong` | `#bdc3af` bg5 | `#56635f` bg5 |
| `--text` | `#5c6a72` fg | `#d3c6aa` fg |
| `--text-muted` | `#829181` grey2 | `#9da9a0` grey2 |
| `--text-faint` | `#939f91` grey1 | `#7a8478` grey0 |
| `--text-accent` | `#5c6a72` fg | `#a7c080` green |
| `--accent` | `#8da101` green | `#a7c080` green |
| `--accent-hover` | `#869912` green 85% + fg | `#aec186` green 85% + fg |
| `--text-on-accent` | `#fdf6e3` bg0 | `#2d353b` bg0 |
| `--accent-line` | `#5c6a72` fg | `#a7c080` green |
| `--focus-ring` | `#5c6a72` fg | `#a7c080` green |
| `--danger` | `#f85552` red | `#e67e80` red |
| `--danger-bg` | `#fde6d5` red 10% + bg0 | `#403c42` red 10% + bg0 |
| `--warning-solid` | `#dfa000` yellow | `#dbbc7f` yellow |
| `--warning-bg` | `#f9ecc8` yellow 12% + bg0 | `#424543` yellow 12% + bg0 |
| `--success-solid` | `#35a77c` aqua | `#83c092` aqua |

Light: 17 pairs under the bar, kept as published: text on bg-control 4.29:1 (needs 4.5); text-muted on bg-window 2.77:1 (needs 4.5); text-muted on bg-nav 2.90:1 (needs 4.5); text-muted on bg-chrome 2.90:1 (needs 4.5); text-muted on bg-editor 3.08:1 (needs 4.5); text-muted on bg-raised 3.08:1 (needs 4.5); text-muted on bg-control 2.55:1 (needs 4.5); text-muted on bg-selected 2.88:1 (needs 4.5); text-on-accent on accent 2.69:1 (needs 4.5); danger on bg-editor 3.04:1 (needs 4.5); danger on bg-chrome 2.86:1 (needs 4.5); danger on danger-bg 2.72:1 (needs 4.5); text-faint on bg-editor 2.56:1 (needs 3); text-faint on bg-chrome 2.41:1 (needs 3); text-faint on bg-nav 2.41:1 (needs 3); warning-solid on bg-nav 2.00:1 (needs 3); success-solid on bg-nav 2.63:1 (needs 3).

Dark: 8 pairs under the bar, kept as published: text-muted on bg-chrome 4.44:1 (needs 4.5); text-muted on bg-raised 4.44:1 (needs 4.5); text-muted on bg-control 3.86:1 (needs 4.5); text-muted on bg-selected 3.49:1 (needs 4.5); text-accent on bg-selected 4.25:1 (needs 4.5); danger on bg-chrome 3.95:1 (needs 4.5); danger on danger-bg 3.94:1 (needs 4.5); text-faint on bg-chrome 2.78:1 (needs 3).

### Cobalt2

Wes Bos; dark only (the theme has no light version). Source: <https://raw.githubusercontent.com/wesbos/cobalt2-vscode/master/theme/cobalt2.json>, <https://github.com/wesbos/cobalt2-vscode>.

| Role | Dark |
|---|---|
| `--bg-window` | `#122738` activityBar.background |
| `--bg-nav` | `#15232d` sideBar.background |
| `--bg-chrome` | `#122738` activityBar.background |
| `--bg-editor` | `#193549` editor.background |
| `--bg-pane` | `#193549` editor.background |
| `--bg-raised` | `#15232d` sideBar.background |
| `--bg-control` | `#1f4662` editor.lineHighlightBackground |
| `--bg-control-hover` | `#234e6d` Blue Highlight2 |
| `--bg-hover` | `#1f4662` editor.lineHighlightBackground |
| `--bg-selected` | `#0050a4` editor.selectionBackground |
| `--bg-selected-hover` | `#505837` badge.background 24% + editor.background |
| `--border-subtle` | `#0d3a58` input.border |
| `--border-input` | `#0d3a58` input.border |
| `--border-strong` | `#234e6d` Blue Highlight2 |
| `--text` | `#ffffff` editor.foreground |
| `--text-muted` | `#aaaaaa` descriptionForeground |
| `--text-faint` | `#aaaaaa` descriptionForeground |
| `--text-accent` | `#ffc600` badge.background |
| `--accent` | `#ffc600` badge.background |
| `--accent-hover` | `#ffcf26` badge.background 85% + editor.foreground |
| `--text-on-accent` | `#000000` badge.foreground |
| `--accent-line` | `#ffc600` badge.background |
| `--focus-ring` | `#ffc600` badge.background |
| `--danger` | `#ff628c` Blush Pink |
| `--danger-bg` | `#303a50` Blush Pink 10% + editor.background |
| `--warning-solid` | `#ff9d00` keyword |
| `--warning-bg` | `#354140` keyword 12% + editor.background |
| `--success-solid` | `#a5ff90` string |

Dark: 4 pairs under the bar, kept as published: text-muted on bg-control 4.28:1 (needs 4.5); text-muted on bg-selected 3.37:1 (needs 4.5); danger on bg-editor 4.48:1 (needs 4.5); danger on danger-bg 4.00:1 (needs 4.5).

### Nord

Arctic Ice Studio; dark only (Nord has no light theme). Source: <https://www.nordtheme.com/docs/colors-and-palettes>.

| Role | Dark |
|---|---|
| `--bg-window` | `#2e3440` nord0 |
| `--bg-nav` | `#3b4252` nord1 |
| `--bg-chrome` | `#3b4252` nord1 |
| `--bg-editor` | `#2e3440` nord0 |
| `--bg-pane` | `#2e3440` nord0 |
| `--bg-raised` | `#3b4252` nord1 |
| `--bg-control` | `#434c5e` nord2 |
| `--bg-control-hover` | `#4c566a` nord3 |
| `--bg-hover` | `#434c5e` nord2 |
| `--bg-selected` | `#434c5e` nord2 |
| `--bg-selected-hover` | `#445663` nord8 24% + nord0 |
| `--border-subtle` | `#434c5e` nord2 |
| `--border-input` | `#434c5e` nord2 |
| `--border-strong` | `#4c566a` nord3 |
| `--text` | `#eceff4` nord6 |
| `--text-muted` | `#d8dee9` nord4 |
| `--text-faint` | `#d8dee9` nord4 |
| `--text-accent` | `#88c0d0` nord8 |
| `--accent` | `#88c0d0` nord8 |
| `--accent-hover` | `#97c7d5` nord8 85% + nord6 |
| `--text-on-accent` | `#2e3440` nord0 |
| `--accent-line` | `#88c0d0` nord8 |
| `--focus-ring` | `#88c0d0` nord8 |
| `--danger` | `#bf616a` nord11 |
| `--danger-bg` | `#3d3944` nord11 10% + nord0 |
| `--warning-solid` | `#ebcb8b` nord13 |
| `--warning-bg` | `#454649` nord13 12% + nord0 |
| `--success-solid` | `#a3be8c` nord14 |

Dark: 4 pairs under the bar, kept as published: text-accent on bg-selected 4.31:1 (needs 4.5); danger on bg-editor 3.05:1 (needs 4.5); danger on bg-chrome 2.46:1 (needs 4.5); danger on danger-bg 2.75:1 (needs 4.5).

<!-- tokens:end -->
