// F24: the theme generator, ported from the D3 prototype (docs/ui-redesign/f24/proto/themes.mjs). It writes the CSS of
// two of the three token tiers for one theme and scheme; `styles/tokens.css` holds the third.
//   base       each theme's own palette, under its own names (--p-*), copied from the theme's source.
//   semantic   the roles a screen speaks in (--bg-pane, --text-muted, --accent ...), each a base colour or a tint
//              of two of them, per theme and scheme.
//   component  roles of one control (--tab-active-bg, --cap-ring ...), in tokens.css, from the semantic roles.
// The themes ship with their own colours, whatever their contrast (owner gate 2, 2026-12-15: no contrast rule).
// The drawn pad is silver in light and a lifted dark case in dark, with the theme's dark caps (owner gate 2).
import { THEMES, type ColourRef, type RoleMap, type ThemeVariant } from './data';

export type ThemeId = keyof typeof THEMES;
export type Scheme = 'light' | 'dark';

/** The themes in the order Settings lists them. */
export const THEME_IDS = Object.keys(THEMES) as ThemeId[];

export const themeLabel = (id: ThemeId): string => THEMES[id].label;

/** Cobalt2 and Nord publish no light version: they show their dark one in light and Auto too. */
export const darkOnly = (id: ThemeId): boolean => THEMES[id].light === null;

// ---------- colour maths ----------

const rgb = (hex: string) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
const toHex = (c: readonly number[]) => `#${c.map((v) => Math.round(v).toString(16).padStart(2, '0')).join('')}`;
const lin = (v: number) => { const s = v / 255; return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4; };
const luminance = (hex: string) => { const [r, g, b] = rgb(hex).map(lin); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
const contrast = (x: string, y: string) => {
  const [a, b] = [luminance(x), luminance(y)].sort((p, q) => q - p);
  return (a + 0.05) / (b + 0.05);
};
/** color-mix(in srgb, a pct%, b), as the browser computes it. */
const mixHex = (a: string, b: string, pct: number) => toHex(rgb(a).map((v, i) => (v * pct + rgb(b)[i] * (100 - pct)) / 100));
const slug = (name: string) => name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');

// ---------- semantic tier ----------

type Role = keyof Required<RoleMap>;

/** CSS role name: the data's short name for it. */
export const ROLE_OF = {
  'bg-window': 'window', 'bg-nav': 'nav', 'bg-chrome': 'chrome', 'bg-editor': 'editor', 'bg-pane': 'pane', 'bg-raised': 'raised',
  'bg-control': 'control', 'bg-control-hover': 'controlHover', 'bg-hover': 'hover', 'bg-selected': 'selected',
  'bg-selected-hover': 'selectedHover', 'border-subtle': 'border', 'border-input': 'borderInput', 'border-strong': 'borderStrong',
  text: 'text', 'text-muted': 'muted', 'text-faint': 'faint', 'text-accent': 'accentText',
  accent: 'accent', 'accent-hover': 'accentHover', 'text-on-accent': 'onAccent', 'accent-line': 'accentLine', 'focus-ring': 'focus',
  danger: 'danger', 'danger-solid': 'danger', 'danger-bg': 'dangerBg',
  warning: 'warning', 'warning-solid': 'warning', 'warning-bg': 'warningBg', success: 'success', 'success-solid': 'success',
} as const satisfies Readonly<Record<string, Role>>;

export type SemanticRole = keyof typeof ROLE_OF;

/** The drawn pad's roles, written beside the semantic ones. */
export const DEVICE_ROLES = ['device-top', 'device-mid', 'device-bot', 'device-edge', 'device-shine', 'silk', 'cap-empty', 'metal', 'metal-2'] as const;

/** Roles a theme may leave out, and what they take. */
function withDefaults(r: RoleMap, p: Readonly<Record<string, string>>, scheme: Scheme): Required<RoleMap> {
  const accentText = r.accentText ?? r.accent;
  const accentLine = r.accentLine
    // The selection line must stand out on the editor (3:1); else it takes the accent's text colour.
    ?? (typeof r.accent === 'string' && typeof r.editor === 'string' && contrast(p[r.accent], p[r.editor]) >= 3 ? r.accent : accentText);
  return {
    ...r,
    pane: r.pane ?? r.editor,
    hover: r.hover ?? r.control,
    borderInput: r.borderInput ?? r.border,
    accentText,
    accentHover: r.accentHover ?? ['mix', r.accent, r.text, 85],
    selected: r.selected ?? ['mix', r.accent, r.editor, scheme === 'dark' ? 16 : 12],
    selectedHover: r.selectedHover ?? ['mix', r.accent, r.editor, scheme === 'dark' ? 24 : 18],
    dangerBg: r.dangerBg ?? ['mix', r.danger, r.editor, 10],
    warningBg: r.warningBg ?? ['mix', r.warning, r.editor, 12],
    accentLine,
    focus: r.focus ?? accentLine,
  };
}

interface Resolved {
  readonly hex: string;
  readonly css: string;
}

function resolve(ref: ColourRef, p: Readonly<Record<string, string>>): Resolved {
  if (typeof ref !== 'string') {
    const [, a, b, pct] = ref;
    const [x, y] = [resolve(a, p), resolve(b, p)];
    return { hex: mixHex(x.hex, y.hex, pct), css: `color-mix(in srgb, ${x.css} ${pct}%, ${y.css})` };
  }
  if (!(ref in p)) throw new Error(`no palette colour "${ref}"`);
  return { hex: p[ref], css: `var(--p-${slug(ref)})` };
}

/** Every semantic role of a variant, resolved. */
export function semantic(variant: ThemeVariant, scheme: Scheme): Record<SemanticRole, Resolved> {
  const r = withDefaults(variant.r, variant.p, scheme);
  return Object.fromEntries(Object.entries(ROLE_OF).map(([role, key]) => [role, resolve(r[key], variant.p)])) as
    Record<SemanticRole, Resolved>;
}

/** The variant a theme shows in a scheme, and the scheme it really is (a dark-only theme is dark). */
export function variantOf(id: ThemeId, scheme: Scheme): { variant: ThemeVariant; scheme: Scheme } {
  const light = THEMES[id].light as ThemeVariant | null;
  return scheme === 'light' && light ? { variant: light, scheme: 'light' } : { variant: THEMES[id].dark, scheme: 'dark' };
}

/** The drawn pad (owner requests 2026-12-15). Light: a silver case with a touch of the theme's hue. Dark: a dark case
 *  a step lighter than the navigator behind it, so it stands out. Keycaps, knobs and print come from the theme's dark
 *  version in both. A theme with no light version keeps the dark pad. */
const SILVER = { top: '#f1f2f4', mid: '#cdd0d5', bot: '#aeb2b9', edge: '#6e737b' };
export function deviceRoles(id: ThemeId, scheme: Scheme): Record<(typeof DEVICE_ROLES)[number], string> {
  const d = semantic(THEMES[id].dark, 'dark');
  const hex = (role: SemanticRole) => d[role].hex;
  const shared = { 'cap-empty': mixHex(hex('bg-window'), hex('bg-control'), 55), metal: hex('text'), 'metal-2': hex('text-muted') };
  const tint = (silver: string) => mixHex(hex('text'), silver, 18);
  const roles = scheme === 'light'
    ? { 'device-top': tint(SILVER.top), 'device-mid': tint(SILVER.mid), 'device-bot': tint(SILVER.bot),
      'device-edge': mixHex(hex('bg-nav'), SILVER.edge, 35), 'device-shine': 'rgb(255 255 255 / .6)', silk: hex('bg-nav') }
    : { 'device-top': mixHex(hex('text'), hex('bg-control-hover'), 10), 'device-mid': hex('bg-control-hover'),
      'device-bot': hex('bg-control'), 'device-edge': mixHex(hex('bg-window'), '#000000', 55),
      'device-shine': 'rgb(255 255 255 / .1)', silk: hex('text-muted') };
  return { ...roles, ...shared };
}

/** The CSS declarations of the base and semantic tiers and the drawn pad, for one theme in one scheme. */
export function themeDeclarations(id: ThemeId, wanted: Scheme): string {
  const { variant, scheme } = variantOf(id, wanted);
  const base = Object.entries(variant.p).map(([name, hex]) => `--p-${slug(name)}: ${hex};`);
  const roles = Object.entries(semantic(variant, scheme)).map(([role, v]) => `--${role}: ${v.css};`);
  const device = Object.entries(deviceRoles(id, scheme)).map(([role, v]) => `--${role}: ${v};`);
  return [`color-scheme: ${scheme};`, ...base, ...roles, ...device].join('\n  ');
}

/** The theme picker's swatch: the theme's dark editor and its accent. */
export function swatch(id: ThemeId): { accent: string; bg: string } {
  const v = semantic(THEMES[id].dark, 'dark');
  return { accent: v.accent.hex, bg: v['bg-editor'].hex };
}
