// F24: the published themes, ported from the D3 prototype (docs/ui-redesign/f24/proto/themes.data.mjs; owner request
// 2026-12-15: popular themes and their official light versions, none made up). `p` is the base tier: the theme's own
// colour names and values, exactly as the source gives them. `r` maps the app's semantic roles onto those names; a role
// may be ['mix', a, b, percent of a] for a tint of two of the theme's colours (selection fills, error banners). Roles
// left out take the defaults in `build.ts`. A theme with no official light version has `light: null`.

/** A palette colour's name, or a tint of two of them. */
export type ColourRef = string | readonly ['mix', ColourRef, ColourRef, number];

/** The semantic roles a theme maps (`build.ts` names the CSS role of each). */
export interface RoleMap {
  readonly window: ColourRef;
  readonly nav: ColourRef;
  readonly chrome: ColourRef;
  readonly editor: ColourRef;
  readonly raised: ColourRef;
  readonly control: ColourRef;
  readonly controlHover: ColourRef;
  readonly border: ColourRef;
  readonly borderStrong: ColourRef;
  readonly text: ColourRef;
  readonly muted: ColourRef;
  readonly faint: ColourRef;
  readonly accent: ColourRef;
  readonly onAccent: ColourRef;
  readonly danger: ColourRef;
  readonly warning: ColourRef;
  readonly success: ColourRef;
  readonly pane?: ColourRef;
  readonly hover?: ColourRef;
  readonly borderInput?: ColourRef;
  readonly accentText?: ColourRef;
  readonly accentHover?: ColourRef;
  readonly accentLine?: ColourRef;
  readonly selected?: ColourRef;
  readonly selectedHover?: ColourRef;
  readonly dangerBg?: ColourRef;
  readonly warningBg?: ColourRef;
  readonly focus?: ColourRef;
}

export interface ThemeVariant {
  readonly p: Readonly<Record<string, string>>;
  readonly r: RoleMap;
}

export interface ThemeData {
  readonly label: string;
  readonly note: string;
  readonly source: string;
  readonly dark: ThemeVariant;
  readonly light: ThemeVariant | null;
}

export const THEMES = {
  duckypad: {
    label: 'duckyPad', note: "the app's own palette before F24 (F18 R2), the B1 baseline",
    source: 'app/src/styles.css before F24 (git history)',
    light: {
      p: { canvas: '#e1e4e9', chrome: '#f4f5f7', surface: '#ffffff', 'surface-2': '#eceef2', line: '#d8dbe1', 'line-2': '#bfc5ce', edge: '#7a808c',
        ink: '#15171b', 'ink-2': '#474e59', 'ink-3': '#5c636f', accent: '#ffc21a', 'accent-hover': '#f2b200', 'on-accent': '#1f1700',
        'accent-ink': '#855a00', 'accent-line': '#a67a00', ok: '#157347', warn: '#8f5600', danger: '#b3261e' },
      r: { window: 'canvas', nav: 'chrome', chrome: 'chrome', editor: 'surface', raised: 'surface', control: 'surface-2', controlHover: 'line',
        border: 'line', borderStrong: 'line-2', text: 'ink', muted: 'ink-2', faint: 'ink-3', accent: 'accent', accentHover: 'accent-hover',
        onAccent: 'on-accent', accentText: 'accent-ink', accentLine: 'accent-line', danger: 'danger', warning: 'warn', success: 'ok' },
    },
    dark: {
      p: { canvas: '#0f1012', chrome: '#1a1c20', surface: '#22252a', 'surface-2': '#2b2f35', line: '#2e3238', 'line-2': '#3d424a', edge: '#7d848f',
        ink: '#ecedef', 'ink-2': '#aeb4bd', 'ink-3': '#959ca7', accent: '#ffc21a', 'accent-hover': '#ffd045', 'on-accent': '#1f1700',
        'accent-ink': '#ffc940', 'accent-line': '#ffc21a', ok: '#4fcb8c', warn: '#f0b44c', danger: '#ff8e86' },
      r: { window: 'canvas', nav: 'chrome', chrome: 'chrome', editor: 'surface', raised: 'surface-2', control: 'surface-2', controlHover: 'line-2',
        border: 'line', borderStrong: 'line-2', text: 'ink', muted: 'ink-2', faint: 'ink-3', accent: 'accent', accentHover: 'accent-hover',
        onAccent: 'on-accent', accentText: 'accent-ink', accentLine: 'accent-line', danger: 'danger', warning: 'warn', success: 'ok' },
    },
  },

  one: {
    label: 'One', note: 'One Dark Pro (Binaryify/OneDark-Pro) and One Light (akamud/vscode-theme-onelight), the VS Code ports of Atom One',
    source: 'https://raw.githubusercontent.com/Binaryify/OneDark-Pro/master/themes/OneDark-Pro.json; https://raw.githubusercontent.com/akamud/vscode-theme-onelight/master/themes/OneLight.json; https://raw.githubusercontent.com/atom/one-dark-syntax/master/styles/colors.less; https://raw.githubusercontent.com/atom/one-light-syntax/master/styles/colors.less',
    dark: {
      p: { 'editor.background': '#282c34', 'sideBar.background': '#21252b', 'list.hoverBackground': '#2c313a', focusBorder: '#3e4452',
        'button.background': '#404754', 'editorLineNumber.foreground': '#495162', 'mono-1': '#abb2bf', 'mono-2': '#828997', 'syntax-gutter': '#636d83',
        'syntax-accent': '#528bff', 'hue-2': '#61afef', 'hue-5': '#e06c75', 'hue-6': '#d19a66', 'hue-4': '#98c379' },
      r: { window: 'sideBar.background', nav: 'sideBar.background', chrome: 'sideBar.background', editor: 'editor.background', raised: 'sideBar.background',
        control: 'list.hoverBackground', controlHover: 'button.background', border: 'focusBorder', borderStrong: 'editorLineNumber.foreground',
        text: 'mono-1', muted: 'mono-2', faint: 'syntax-gutter', accent: 'hue-2', onAccent: 'editor.background',
        danger: 'hue-5', warning: 'hue-6', success: 'hue-4' },
    },
    light: {
      p: { 'editor.background': '#fafafa', 'sideBar.background': '#eaeaeb', 'list.activeSelectionBackground': '#dbdbdc', 'input.background': '#ffffff',
        'editorLineNumber.foreground': '#9d9d9f', 'editor.foreground': '#383a42', 'mono-2': '#696c77', focusBorder: '#526fff', 'button.background': '#5871ef',
        'hue-5-2': '#ca1243', 'hue-6': '#986801', 'hue-6-2': '#c18401', 'hue-4': '#50a14f', 'hue-2': '#4078f2' },
      r: { window: 'sideBar.background', nav: 'sideBar.background', chrome: 'sideBar.background', editor: 'editor.background', raised: 'input.background',
        control: 'list.activeSelectionBackground', controlHover: 'editorLineNumber.foreground', border: 'list.activeSelectionBackground',
        borderStrong: 'editorLineNumber.foreground', text: 'editor.foreground', muted: 'mono-2', faint: 'mono-2', accent: 'button.background',
        onAccent: 'input.background', accentText: 'hue-2', danger: 'hue-5-2', warning: 'hue-6-2', success: 'hue-4' },
    },
  },

  catppuccin: {
    label: 'Catppuccin', note: 'Mocha (dark) and Latte (light), mauve accent',
    source: 'https://raw.githubusercontent.com/catppuccin/palette/main/palette.json',
    dark: {
      p: { crust: '#11111b', mantle: '#181825', base: '#1e1e2e', surface0: '#313244', surface1: '#45475a', surface2: '#585b70', overlay0: '#6c7086',
        overlay1: '#7f849c', subtext0: '#a6adc8', text: '#cdd6f4', mauve: '#cba6f7', red: '#f38ba8', yellow: '#f9e2af', green: '#a6e3a1' },
      r: { window: 'crust', nav: 'mantle', chrome: 'mantle', editor: 'base', raised: 'mantle', control: 'surface0', controlHover: 'surface1',
        border: 'surface0', borderStrong: 'surface2', text: 'text', muted: 'subtext0', faint: 'overlay1', accent: 'mauve', onAccent: 'crust',
        danger: 'red', warning: 'yellow', success: 'green' },
    },
    light: {
      p: { crust: '#dce0e8', mantle: '#e6e9ef', base: '#eff1f5', surface0: '#ccd0da', surface1: '#bcc0cc', surface2: '#acb0be', overlay1: '#8c8fa1',
        overlay2: '#7c7f93', subtext0: '#6c6f85', subtext1: '#5c5f77', text: '#4c4f69', mauve: '#8839ef', red: '#d20f39', yellow: '#df8e1d', green: '#40a02b' },
      r: { window: 'crust', nav: 'mantle', chrome: 'mantle', editor: 'base', raised: 'base', control: 'surface0', controlHover: 'surface1',
        border: 'surface0', borderStrong: 'surface2', text: 'text', muted: 'subtext1', faint: 'overlay2', accent: 'mauve', onAccent: 'base',
        danger: 'red', warning: 'yellow', success: 'green' },
    },
  },

  tokyonight: {
    label: 'Tokyo Night', note: 'Night (dark) and Day (light), folke/tokyonight.nvim',
    source: 'https://raw.githubusercontent.com/folke/tokyonight.nvim/main/extras/lua/tokyonight_night.lua; https://raw.githubusercontent.com/folke/tokyonight.nvim/main/extras/lua/tokyonight_day.lua',
    dark: {
      p: { bg_dark: '#16161e', bg: '#1a1b26', bg_highlight: '#292e42', bg_visual: '#283457', fg_gutter: '#3b4261', dark5: '#737aa2', fg_dark: '#a9b1d6',
        fg: '#c0caf5', blue: '#7aa2f7', red: '#f7768e', yellow: '#e0af68', green: '#9ece6a' },
      r: { window: 'bg_dark', nav: 'bg_dark', chrome: 'bg_dark', editor: 'bg', raised: 'bg_dark', control: 'bg_highlight', controlHover: 'fg_gutter',
        selected: 'bg_visual', border: 'bg_highlight', borderStrong: 'fg_gutter', text: 'fg', muted: 'fg_dark', faint: 'dark5', accent: 'blue',
        onAccent: 'bg', danger: 'red', warning: 'yellow', success: 'green' },
    },
    light: {
      p: { bg_dark: '#d0d5e3', bg: '#e1e2e7', bg_highlight: '#c4c8da', bg_visual: '#b7c1e3', fg_gutter: '#a8aecb', border: '#b4b5b9', dark5: '#68709a',
        fg_dark: '#6172b0', fg: '#3760bf', blue: '#2e7de9', red1: '#c64343', yellow: '#8c6c3e', green: '#587539' },
      r: { window: 'bg_dark', nav: 'bg_dark', chrome: 'bg_dark', editor: 'bg', raised: 'bg', control: 'bg_highlight', controlHover: 'fg_gutter',
        selected: 'bg_visual', border: 'border', borderStrong: 'fg_gutter', text: 'fg', muted: 'dark5', faint: 'dark5', accent: 'blue',
        onAccent: 'bg', accentText: 'fg', danger: 'red1', warning: 'yellow', success: 'green' },
    },
  },

  gruvbox: {
    label: 'Gruvbox', note: 'dark and light, morhetz/gruvbox (medium contrast); bright accents in dark, faded in light',
    source: 'https://raw.githubusercontent.com/morhetz/gruvbox/master/colors/gruvbox.vim',
    dark: {
      p: { dark0_hard: '#1d2021', dark0: '#282828', dark0_soft: '#32302f', dark1: '#3c3836', dark2: '#504945', dark3: '#665c54', gray_245: '#928374',
        light4: '#a89984', light1: '#ebdbb2', bright_orange: '#fe8019', bright_red: '#fb4934', bright_yellow: '#fabd2f', bright_green: '#b8bb26' },
      r: { window: 'dark0_hard', nav: 'dark0_hard', chrome: 'dark0_soft', editor: 'dark0', raised: 'dark1', control: 'dark1', controlHover: 'dark2',
        border: 'dark1', borderStrong: 'dark3', text: 'light1', muted: 'light4', faint: 'gray_245', accent: 'bright_orange', onAccent: 'dark0',
        danger: 'bright_red', warning: 'bright_yellow', success: 'bright_green' },
    },
    light: {
      p: { light0_hard: '#f9f5d7', light0: '#fbf1c7', light0_soft: '#f2e5bc', light1: '#ebdbb2', light2: '#d5c4a1', light3: '#bdae93', gray_244: '#928374',
        dark4: '#7c6f64', dark1: '#3c3836', faded_orange: '#af3a03', faded_red: '#9d0006', faded_yellow: '#b57614', faded_green: '#79740e' },
      r: { window: 'light1', nav: 'light0_soft', chrome: 'light0_soft', editor: 'light0', raised: 'light0_hard', control: 'light1', controlHover: 'light2',
        border: 'light2', borderStrong: 'light3', text: 'dark1', muted: 'dark4', faint: 'gray_244', accent: 'faded_orange', onAccent: 'light0',
        danger: 'faded_red', warning: 'faded_yellow', success: 'faded_green' },
    },
  },

  dracula: {
    label: 'Dracula', note: 'Dracula (dark) and Alucard (light), the official spec',
    source: 'https://draculatheme.com/spec',
    dark: {
      p: { 'Background Darker': '#191a21', 'Background Dark': '#21222c', Background: '#282a36', 'Background Light': '#343746', 'Background Lighter': '#424450',
        Selection: '#44475a', Comment: '#6272a4', Foreground: '#f8f8f2', Purple: '#bd93f9', Red: '#ff5555', Orange: '#ffb86c', Green: '#50fa7b' },
      r: { window: 'Background Darker', nav: 'Background Dark', chrome: 'Background Dark', editor: 'Background', raised: 'Background Light',
        control: 'Background Light', controlHover: 'Background Lighter', selected: 'Selection', border: 'Background Light', borderStrong: 'Comment',
        text: 'Foreground', muted: 'Comment', faint: 'Comment', accent: 'Purple', onAccent: 'Background', danger: 'Red', warning: 'Orange', success: 'Green' },
    },
    light: {
      p: { 'Background Darker': '#bcbab3', 'Background Dark': '#ceccc0', 'Background Light': '#dedccf', 'Background Lighter': '#ece9df', 'Floating interactive': '#efeddc',
        Background: '#fffbeb', Selection: '#cfcfde', Comment: '#6c664b', Foreground: '#1f1f1f', Purple: '#644ac9', Red: '#cb3a2a', Orange: '#a34d14', Green: '#14710a' },
      r: { window: 'Background Light', nav: 'Background Lighter', chrome: 'Background Lighter', editor: 'Background', raised: 'Floating interactive',
        control: 'Background Light', controlHover: 'Background Dark', selected: 'Selection', border: 'Background Light', borderStrong: 'Background Darker',
        text: 'Foreground', muted: 'Comment', faint: 'Comment', accent: 'Purple', onAccent: 'Background', danger: 'Red', warning: 'Orange', success: 'Green' },
    },
  },

  solarized: {
    label: 'Solarized', note: 'dark and light, Ethan Schoonover',
    source: 'https://ethanschoonover.com/solarized/',
    dark: {
      p: { base03: '#002b36', base02: '#073642', base01: '#586e75', base00: '#657b83', base0: '#839496', base1: '#93a1a1', blue: '#268bd2', red: '#dc322f', yellow: '#b58900', green: '#859900' },
      r: { window: 'base03', nav: 'base02', chrome: 'base02', editor: 'base03', raised: 'base02', control: 'base02', controlHover: ['mix', 'base01', 'base02', 50],
        border: 'base02', borderStrong: 'base01', text: 'base1', muted: 'base0', faint: 'base01', accent: 'blue', onAccent: 'base03',
        danger: 'red', warning: 'yellow', success: 'green' },
    },
    light: {
      p: { base3: '#fdf6e3', base2: '#eee8d5', base1: '#93a1a1', base0: '#839496', base00: '#657b83', base01: '#586e75', blue: '#268bd2', red: '#dc322f', yellow: '#b58900', green: '#859900' },
      r: { window: 'base2', nav: 'base2', chrome: 'base2', editor: 'base3', raised: 'base3', control: ['mix', 'base1', 'base2', 25], controlHover: ['mix', 'base1', 'base2', 45],
        border: ['mix', 'base1', 'base2', 40], borderStrong: 'base1', text: 'base01', muted: 'base00', faint: 'base1', accent: 'blue', onAccent: 'base3',
        accentText: 'base01', danger: 'red', warning: 'yellow', success: 'green' },
    },
  },

  rosepine: {
    label: 'Rosé Pine', note: 'Rosé Pine (dark) and Dawn (light), iris accent',
    source: 'https://raw.githubusercontent.com/rose-pine/palette/main/palette.json',
    dark: {
      p: { base: '#191724', surface: '#1f1d2e', overlay: '#26233a', muted: '#6e6a86', subtle: '#908caa', text: '#e0def4', iris: '#c4a7e7', love: '#eb6f92', gold: '#f6c177', foam: '#9ccfd8' },
      r: { window: 'base', nav: 'surface', chrome: 'surface', editor: 'base', raised: 'overlay', control: 'overlay', controlHover: ['mix', 'muted', 'overlay', 40],
        border: 'overlay', borderStrong: 'muted', text: 'text', muted: 'subtle', faint: 'muted', accent: 'iris', onAccent: 'base',
        danger: 'love', warning: 'gold', success: 'foam' },
    },
    light: {
      p: { base: '#faf4ed', surface: '#fffaf3', overlay: '#f2e9e1', muted: '#9893a5', subtle: '#797593', text: '#464261', iris: '#907aa9', pine: '#286983', love: '#b4637a', gold: '#ea9d34', foam: '#56949f' },
      r: { window: 'overlay', nav: 'base', chrome: 'base', editor: 'surface', raised: 'surface', control: 'overlay', controlHover: ['mix', 'muted', 'overlay', 35],
        border: 'overlay', borderStrong: 'muted', text: 'text', muted: 'subtle', faint: 'muted', accent: 'iris', onAccent: 'surface', accentText: 'subtle',
        danger: 'love', warning: 'gold', success: 'pine' },
    },
  },

  github: {
    label: 'GitHub', note: 'GitHub Dark Default and Light Default (primer/github-vscode-theme, Primer primitives)',
    source: 'https://raw.githubusercontent.com/primer/github-vscode-theme/main/src/theme.js; https://unpkg.com/@primer/primitives/dist/css/functional/themes/dark.css; https://unpkg.com/@primer/primitives/dist/css/functional/themes/light.css',
    dark: {
      p: { 'bgColor-inset': '#010409', 'bgColor-default': '#0d1117', 'bgColor-muted': '#151b23', 'control-bgColor-rest': '#212830', 'control-bgColor-hover': '#262c36',
        'borderColor-default': '#3d444d', 'fgColor-default': '#f0f6fc', 'fgColor-muted': '#9198a1', 'bgColor-accent-emphasis': '#1f6feb', 'fgColor-accent': '#4493f8',
        'fgColor-onEmphasis': '#ffffff', 'fgColor-danger': '#f85149', 'fgColor-attention': '#d29922', 'fgColor-success': '#3fb950' },
      r: { window: 'bgColor-inset', nav: 'bgColor-inset', chrome: 'bgColor-inset', editor: 'bgColor-default', raised: 'bgColor-muted', control: 'control-bgColor-rest',
        controlHover: 'control-bgColor-hover', border: 'borderColor-default', borderStrong: 'borderColor-default', text: 'fgColor-default', muted: 'fgColor-muted',
        faint: 'fgColor-muted', accent: 'bgColor-accent-emphasis', onAccent: 'fgColor-onEmphasis', accentText: 'fgColor-accent',
        danger: 'fgColor-danger', warning: 'fgColor-attention', success: 'fgColor-success' },
    },
    light: {
      p: { 'bgColor-muted': '#f6f8fa', 'bgColor-default': '#ffffff', 'control-bgColor-hover': '#eff2f5', 'borderColor-default': '#d1d9e0', 'fgColor-default': '#1f2328',
        'fgColor-muted': '#59636e', 'bgColor-accent-emphasis': '#0969da', 'fgColor-accent': '#0969da', 'fgColor-onEmphasis': '#ffffff', 'fgColor-danger': '#d1242f',
        'fgColor-attention': '#9a6700', 'fgColor-success': '#1a7f37' },
      r: { window: 'bgColor-muted', nav: 'bgColor-muted', chrome: 'bgColor-muted', editor: 'bgColor-default', raised: 'bgColor-default', control: 'control-bgColor-hover',
        controlHover: 'borderColor-default', border: 'borderColor-default', borderStrong: 'borderColor-default', text: 'fgColor-default', muted: 'fgColor-muted',
        faint: 'fgColor-muted', accent: 'bgColor-accent-emphasis', onAccent: 'fgColor-onEmphasis', accentText: 'fgColor-accent',
        danger: 'fgColor-danger', warning: 'fgColor-attention', success: 'fgColor-success' },
    },
  },

  everforest: {
    label: 'Everforest', note: 'dark medium and light medium, sainnhe/everforest',
    source: 'https://raw.githubusercontent.com/sainnhe/everforest/master/palette.md',
    dark: {
      p: { bg_dim: '#232a2e', bg0: '#2d353b', bg1: '#343f44', bg2: '#3d484d', bg3: '#475258', bg5: '#56635f', bg_green: '#425047', fg: '#d3c6aa',
        grey0: '#7a8478', grey2: '#9da9a0', green: '#a7c080', red: '#e67e80', yellow: '#dbbc7f', aqua: '#83c092' },
      r: { window: 'bg_dim', nav: 'bg_dim', chrome: 'bg1', editor: 'bg0', raised: 'bg1', control: 'bg2', controlHover: 'bg3', selected: 'bg_green',
        border: 'bg3', borderStrong: 'bg5', text: 'fg', muted: 'grey2', faint: 'grey0', accent: 'green', onAccent: 'bg0', danger: 'red', warning: 'yellow', success: 'aqua' },
    },
    light: {
      p: { bg0: '#fdf6e3', bg1: '#f4f0d9', bg2: '#efebd4', bg3: '#e6e2cc', bg4: '#e0dcc7', bg5: '#bdc3af', bg_green: '#f0f1d2', fg: '#5c6a72',
        grey1: '#939f91', grey2: '#829181', green: '#8da101', red: '#f85552', yellow: '#dfa000', aqua: '#35a77c' },
      r: { window: 'bg2', nav: 'bg1', chrome: 'bg1', editor: 'bg0', raised: 'bg0', control: 'bg3', controlHover: 'bg4', selected: 'bg_green',
        border: 'bg3', borderStrong: 'bg5', text: 'fg', muted: 'grey2', faint: 'grey1', accent: 'green', onAccent: 'bg0', accentText: 'fg',
        danger: 'red', warning: 'yellow', success: 'aqua' },
    },
  },

  cobalt2: {
    label: 'Cobalt2', note: 'Wes Bos; dark only (the theme has no light version)',
    source: 'https://raw.githubusercontent.com/wesbos/cobalt2-vscode/master/theme/cobalt2.json; https://github.com/wesbos/cobalt2-vscode',
    dark: {
      p: { 'activityBar.background': '#122738', 'sideBar.background': '#15232d', 'editor.background': '#193549', 'editor.lineHighlightBackground': '#1f4662',
        'Blue Highlight2': '#234e6d', 'editor.selectionBackground': '#0050a4', 'input.border': '#0d3a58', 'editor.foreground': '#ffffff',
        descriptionForeground: '#aaaaaa', 'badge.background': '#ffc600', 'badge.foreground': '#000000', 'Blush Pink': '#ff628c', string: '#a5ff90', keyword: '#ff9d00' },
      r: { window: 'activityBar.background', nav: 'sideBar.background', chrome: 'activityBar.background', editor: 'editor.background', raised: 'sideBar.background',
        control: 'editor.lineHighlightBackground', controlHover: 'Blue Highlight2', selected: 'editor.selectionBackground', border: 'input.border',
        borderStrong: 'Blue Highlight2', text: 'editor.foreground', muted: 'descriptionForeground', faint: 'descriptionForeground', accent: 'badge.background',
        onAccent: 'badge.foreground', danger: 'Blush Pink', warning: 'keyword', success: 'string' },
    },
    light: null,
  },

  nord: {
    label: 'Nord', note: 'Arctic Ice Studio; dark only (Nord has no light theme)',
    source: 'https://www.nordtheme.com/docs/colors-and-palettes',
    dark: {
      p: { nord0: '#2e3440', nord1: '#3b4252', nord2: '#434c5e', nord3: '#4c566a', nord4: '#d8dee9', nord6: '#eceff4', nord8: '#88c0d0',
        nord11: '#bf616a', nord13: '#ebcb8b', nord14: '#a3be8c' },
      r: { window: 'nord0', nav: 'nord1', chrome: 'nord1', editor: 'nord0', raised: 'nord1', control: 'nord2', controlHover: 'nord3', selected: 'nord2',
        border: 'nord2', borderStrong: 'nord3', text: 'nord6', muted: 'nord4', faint: 'nord4', accent: 'nord8', onAccent: 'nord0',
        danger: 'nord11', warning: 'nord13', success: 'nord14' },
    },
    light: null,
  },
} as const satisfies Readonly<Record<string, ThemeData>>;
