# F24 style and themes (D3)

Step D3 of [plan-f24-ux-overhaul.md](../../archive/plan-f24-ux-overhaul.md), second half. The Pad navigator (gate 1) in the Soft style with twelve popular published editor themes, each with its own light version where one exists; none is made up (owner request 2026-12-15). The D3 prototype is in history: `git show d9571e3a:docs/ui-redesign/f24/proto/README.md`. A **style** is the shape (radius, density, type faces, how panes sit); a **theme** is the colours.

B1 moves the app's tokens into the three tiers below; B3 applies the Soft style and adds the themes.

## Owner gate 2 (2026-12-15)

1. **Soft ships.** Studio, the dense flat style drafted beside it, is dropped.
2. **Every theme ships**, in a menu in Settings. The default is **Catppuccin Mocha** (Catppuccin, dark).
3. **No contrast rule for themes.** The themes ship with their own colours; the polish bar's WCAG AA rule for every theme is removed.
4. **Soft keeps its pill buttons and card panes**, the two exceptions to the polish bar's one control radius and flat panes.
5. **The drawn pad takes the theme's colours.** In light the case is silver with a touch of the theme's hue; in dark it is a dark case a step lighter than the navigator behind it, so it stands out (owner requests, same day). The empty keycaps, knobs and print come from the theme's dark version in both. Cobalt2 and Nord keep the dark pad. The OLED stays the hardware's black and white.

## The Soft style

| | Soft |
|---|---|
| Mood | Apple's desktop apps: round, airy, calm |
| Panes | Rounded cards (`--r-card` 14 px) with an 8 px gap on the window tone |
| Controls | Borderless filled pills for buttons; 8 px (`--r`) for fields, tabs, rows and segments |
| Floating things | Frosted (`--float-bg` with a blur), 16 px |
| Editor | An inset rounded sheet a step apart from the chrome around it |
| Tabs | Rounded chips; the focused group's active tab on `--bg-selected` |
| Density | Rows 28 px, tab bar 42 px, status bar 44 px, rail 56 px |
| Faces | The system UI face (SF Pro, Segoe UI Variable), SF Mono or Cascadia Code |

The shape is in [tokens.css](../../../app/src/styles/tokens.css) and the other files of `app/src/styles/`.

## Scales

From [tokens.css](../../../app/src/styles/tokens.css).

- **Type** (Practical Typography, Refactoring UI): four sizes and two weights, as the polish bar allows. Hierarchy comes from weight and colour (`--text`, `--text-muted`, `--text-faint`) before size.

  | Token | Size | Used for |
  |---|---|---|
  | `--fs-s` | 12 px | Captions, badges, hints, the status bar, section heads |
  | `--fs-m` | 13 px | Body text, controls and code (13 px suits a dense desktop tool read at arm's length; the editor's line height is 20 to 21 px) |
  | `--fs-l` | 15 px | The command bar's field, dialog titles |
  | `--fs-xl` | 20 px | The one title per screen: the key name, room titles |

  Weights: `--fw-regular` 400 and `--fw-strong` 600. The drawn pad's cap labels scale with the pad and are not on this scale.
- **Spacing**: a 4 px base, `--sp-1` to `--sp-6` = 4, 8, 12, 16, 24, 32 px (Refactoring UI: a fixed scale, not ad hoc values).
- **Radius**: `--r` for controls, `--r-float` for floating things, `--r-card` for panes and the sheets inside them, and a full pill for buttons; nested shapes use `calc(var(--r) - 2px)` so corners stay concentric.
- **Motion** (Emil Kowalski): one duration `--dur` 160 ms and one easing `--ease` `cubic-bezier(.2, .8, .2, 1)` (a quick ease-out) for hovers, switches and splitter grips. `prefers-reduced-motion: reduce` sets `--dur` to 0. The pad's Rotate keeps its own 350 ms turn, since it shows where the keys go.
- **Shadows**: only on floating things (`--shadow-float`) and on raised controls (`--shadow-control`: a switch knob, the chosen segment). Panes have none.

## Colour: three tiers

Shaped after Material Design 3 (base, semantic and component tiers). [data.ts](../../../app/src/themes/data.ts) holds each theme's palette and how its colours map onto the roles; [build.ts](../../../app/src/themes/build.ts) writes the CSS from it.

1. **Base**: each theme's own palette, under the theme's own names and values, copied from its source (`--p-base`, `--p-mauve`, `--p-bg-dim` ...). Nothing in this tier is invented.
2. **Semantic**: the roles a screen speaks in, per theme and scheme. Each role names one palette colour, or a tint of two of them (`color-mix`) where the theme has no colour for it: the selection fill (the accent over the editor, 16 % dark and 12 % light, unless the theme has a selection colour), its hover, and the error and warning banners. A role a theme leaves out takes the default in [build.ts](../../../app/src/themes/build.ts).

   | Role | What it is for |
   |---|---|
   | `--bg-window` | Behind the panes: the rail, the status bar, the gaps between cards |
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
   | `--accent-line` | Selection lines: the cap ring, an on switch, the focused tab's mark. It is the accent where that stands out on the editor (3:1), else the accent's text colour (duckyPad light) |
   | `--focus-ring` | Keyboard focus, the same colour as `--accent-line` |
   | `--danger`, `--danger-solid`, `--danger-bg` | Error text, an error dot, an error banner |
   | `--warning`, `--warning-solid`, `--warning-bg` | Unsaved marks and the USE_UH fix bar |
   | `--success`, `--success-solid` | Connected, the header's OK dot |
   | `--device-top`, `--device-mid`, `--device-bot`, `--device-edge`, `--cap-empty`, `--metal`, `--metal-2`, `--silk` | The drawn pad: in light a silver case tinted 18 % with the theme's text colour, in dark a case on the theme's control colours, a step lighter than the navigator; empty caps, knobs and print from the theme's dark version |
3. **Component**: roles of one control, from the semantic tier, in `tokens.css`: `--tab-active-bg`, `--tab-active-text`, `--row-selected-bg`, `--row-hover-bg`, `--cap-ring`, `--switch-on`, `--switch-off`, `--switch-knob`, `--seg-active-bg`, `--header-chrome`, `--float-bg`, `--scrim`, `--shadow-control`, `--shadow-float`, `--scrollbar`. The OLED (`--oled`, `--oled-ink`) stays the hardware's black and white in every theme.

### The themes

The four themes drafted first (Graphite, Amber, Sage, Iris) were made up; the owner asked for published ones instead, so they are gone. These are the published themes, with the versions used:

| Theme | Dark | Light | Accent used | Source |
|---|---|---|---|---|
| duckyPad | today's app | today's app | duckyPad yellow | `app/src/themes/data.ts` |
| One | One Dark Pro | One Light | blue | Binaryify/OneDark-Pro, akamud/vscode-theme-onelight, Atom One |
| Catppuccin (default) | Mocha (default) | Latte | mauve | catppuccin/palette |
| Tokyo Night | Night | Day | blue | folke/tokyonight.nvim |
| Gruvbox | dark, medium | light, medium | orange | morhetz/gruvbox |
| Dracula | Dracula | Alucard | purple | draculatheme.com/spec |
| Solarized | dark | light | blue | ethanschoonover.com/solarized |
| Rosé Pine | Rosé Pine | Dawn | iris | rose-pine/palette |
| GitHub | Dark Default | Light Default | blue | primer/github-vscode-theme, Primer primitives |
| Everforest | dark, medium | light, medium | green | sainnhe/everforest |
| Cobalt2 | Cobalt2 | none | yellow | wesbos/cobalt2-vscode |
| Nord | Nord | none | frost blue | nordtheme.com |

Cobalt2 and Nord publish no light version, so they show their dark version in light and Auto too, and the menu marks them "dark only". `data.ts` names the palette colour every role takes.

## The polish bar

From [polish.md](polish.md); how Soft stands, with the gate 2 decisions.

| Rule | Soft |
|---|---|
| Every colour is a token | Yes. The only raw colours are the OLED's, which are the hardware's |
| One accent, only for the primary action and the selection | Yes: Save and Deploy, the selected row, tab, cap, switch and menu item. The header card, chips and outline are neutral |
| Panes told apart by tone; borders only on inputs and floating things | Yes; the code sheet keeps a hairline, as a field does |
| At most four text sizes and two weights | Yes (`--fs-*`, `--fw-*`) |
| One icon set, one stroke weight | Not yet: the prototype draws its own line icons at 1.6 to 2 px. B3 picks one set |
| One radius for controls and one for floating things; shadows only on floating things | Yes, with the two exceptions the owner kept at gate 2: pill buttons and card panes |
| One settings row pattern | Yes, Settings and the Device room |
| Hover, focus and disabled states; focus always visible | Yes; the code area shows focus by its caret |
| One duration and easing, none for reduced motion | Yes, except the pad's Rotate |
| Empty, loading and error states for every region | Empty states for the editor and the user header; the rest is B3 |

## Token values

Each theme's values and the palette colour each role takes are in [data.ts](../../../app/src/themes/data.ts); the default roles are in [build.ts](../../../app/src/themes/build.ts).
