// F24 D3: writes themes.css and the token tables in ../style.md from themes.data.mjs, and checks contrast.
// Run from this folder: node themes.mjs
//
// Three tiers, shaped after Material Design 3:
//   base       each theme's own palette, under its own names (--p-*), copied from the theme's source.
//   semantic   the roles a screen speaks in (--bg-pane, --text-muted, --accent ...), each a base colour or a tint
//              of two of them, per theme and scheme.
//   component  roles of one control (--tab-active-bg, --cap-ring ...), in tokens.css, from the semantic roles.
//
// The themes are published ones, so a pair that misses WCAG AA is not changed here: style.md lists it.
import { readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { THEMES } from './themes.data.mjs';

const here = dirname(fileURLToPath(import.meta.url));
const SCHEMES = ['light', 'dark'];

// ---------- colour maths ----------

const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
const toHex = (c) => `#${c.map((v) => Math.round(v).toString(16).padStart(2, '0')).join('')}`;
const lin = (v) => { const s = v / 255; return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4; };
const luminance = (hex) => { const [r, g, b] = rgb(hex).map(lin); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
const contrast = (x, y) => { const [a, b] = [luminance(x), luminance(y)].sort((p, q) => q - p); return (a + 0.05) / (b + 0.05); };
/** color-mix(in srgb, a pct%, b), as the browser computes it. */
const mixHex = (a, b, pct) => toHex(rgb(a).map((v, i) => (v * pct + rgb(b)[i] * (100 - pct)) / 100));
const slug = (name) => name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
const cap = (s) => s[0].toUpperCase() + s.slice(1);

// ---------- semantic tier ----------

/** CSS role name: the data's short name for it. */
const ROLE_OF = {
  'bg-window': 'window', 'bg-nav': 'nav', 'bg-chrome': 'chrome', 'bg-editor': 'editor', 'bg-pane': 'pane', 'bg-raised': 'raised',
  'bg-control': 'control', 'bg-control-hover': 'controlHover', 'bg-hover': 'hover', 'bg-selected': 'selected', 'bg-selected-hover': 'selectedHover',
  'border-subtle': 'border', 'border-input': 'borderInput', 'border-strong': 'borderStrong',
  text: 'text', 'text-muted': 'muted', 'text-faint': 'faint', 'text-accent': 'accentText',
  accent: 'accent', 'accent-hover': 'accentHover', 'text-on-accent': 'onAccent', 'accent-line': 'accentLine', 'focus-ring': 'focus',
  danger: 'danger', 'danger-solid': 'danger', 'danger-bg': 'dangerBg',
  warning: 'warning', 'warning-solid': 'warning', 'warning-bg': 'warningBg', success: 'success', 'success-solid': 'success',
};

/** Roles a theme may leave out, and what they take. */
function withDefaults(r, p, scheme) {
  const out = { ...r };
  out.pane ??= r.editor;
  out.hover ??= r.control;
  out.borderInput ??= r.border;
  out.accentText ??= r.accent;
  out.accentHover ??= ['mix', r.accent, r.text, 85];
  out.selected ??= ['mix', r.accent, r.editor, scheme === 'dark' ? 16 : 12];
  out.selectedHover ??= ['mix', r.accent, r.editor, scheme === 'dark' ? 24 : 18];
  out.dangerBg ??= ['mix', r.danger, r.editor, 10];
  out.warningBg ??= ['mix', r.warning, r.editor, 12];
  // The selection line must reach 3:1 on the editor (WCAG 1.4.11); else it takes the accent's text colour.
  out.accentLine ??= contrast(p[r.accent], p[r.editor]) >= 3 ? r.accent : out.accentText;
  out.focus ??= out.accentLine;
  return out;
}

function resolve(ref, p) {
  if (Array.isArray(ref)) {
    const [, a, b, pct] = ref;
    const [x, y] = [resolve(a, p), resolve(b, p)];
    return { hex: mixHex(x.hex, y.hex, pct), css: `color-mix(in srgb, ${x.css} ${pct}%, ${y.css})`, name: `${x.name} ${pct}% + ${y.name}` };
  }
  if (!(ref in p)) throw new Error(`no palette colour "${ref}"`);
  return { hex: p[ref], css: `var(--p-${slug(ref)})`, name: ref };
}

function semantic(variant, scheme) {
  const r = withDefaults(variant.r, variant.p, scheme);
  return Object.fromEntries(Object.entries(ROLE_OF).map(([role, key]) => {
    if (r[key] === undefined) throw new Error(`role ${key} missing`);
    return [role, resolve(r[key], variant.p)];
  }));
}

// ---------- contrast ----------

const TEXT_BGS = ['bg-window', 'bg-nav', 'bg-chrome', 'bg-editor', 'bg-raised', 'bg-control', 'bg-selected'];
const PAIRS = [
  ...TEXT_BGS.map((bg) => ['text', bg, 4.5]),
  ...TEXT_BGS.map((bg) => ['text-muted', bg, 4.5]),
  ['text-accent', 'bg-editor', 4.5], ['text-accent', 'bg-selected', 4.5],
  ['text-on-accent', 'accent', 4.5],
  ['danger', 'bg-editor', 4.5], ['danger', 'bg-chrome', 4.5], ['danger', 'danger-bg', 4.5],
  ['text-faint', 'bg-editor', 3], ['text-faint', 'bg-chrome', 3], ['text-faint', 'bg-nav', 3],
  ['accent-line', 'bg-editor', 3], ['warning-solid', 'bg-nav', 3], ['success-solid', 'bg-nav', 3],
];

// ---------- build ----------

const build = {};
for (const [theme, t] of Object.entries(THEMES)) {
  build[theme] = {};
  for (const scheme of SCHEMES) {
    const own = Boolean(t[scheme]);
    const variant = t[scheme] ?? t.dark;
    const sem = semantic(variant, own ? scheme : 'dark');
    const checks = PAIRS.map(([fg, bg, min]) => ({ fg, bg, min, ratio: contrast(sem[fg].hex, sem[bg].hex) }));
    build[theme][scheme] = { variant, own, sem, checks, misses: checks.filter((c) => c.ratio < c.min) };
  }
}

const rows = (list, n) => {
  const out = [];
  for (let i = 0; i < list.length; i += n) out.push(`  ${list.slice(i, i + n).join(' ')}`);
  return out.join('\n');
};

function block(theme, scheme) {
  const { variant, sem, own } = build[theme][scheme];
  const base = Object.entries(variant.p).map(([name, hex]) => `--p-${slug(name)}: ${hex};`);
  const roles = Object.entries(sem).map(([role, v]) => `--${role}: ${v.css};`);
  return `  color-scheme: ${own ? scheme : 'dark'};\n  /* base: ${THEMES[theme].label}'s own palette */\n${rows(base, 3)}\n  /* semantic */\n${rows(roles, 2)}`;
}

let css = '/* Written by themes.mjs from themes.data.mjs. Do not edit: change the data and run it. */\n';
// Swatches for the theme picker: each theme's dark editor and accent.
css += `:root {\n${Object.keys(THEMES).map((t) => {
  const v = build[t].dark.sem;
  return `  --swatch-${t}: ${v.accent.hex}; --swatch-${t}-bg: ${v['bg-editor'].hex};`;
}).join('\n')}\n}\n`;
for (const theme of Object.keys(THEMES)) {
  for (const scheme of SCHEMES) {
    const note = build[theme][scheme].own ? '' : ` (no official ${scheme} version: the dark one)`;
    css += `\n/* ${THEMES[theme].label}, ${scheme}${note} */\n:root[data-theme="${theme}"][data-scheme="${scheme}"] {\n${block(theme, scheme)}\n}\n`;
    css += `@media (prefers-color-scheme: ${scheme}) {\n:root[data-theme="${theme}"][data-scheme="auto"] {\n${block(theme, scheme)}\n}\n}\n`;
  }
}
writeFileSync(join(here, 'themes.css'), css);

// ---------- style.md tables ----------

const link = (u) => (u.startsWith('http') ? `<${u}>` : `\`${u}\``);
const SHOWN = Object.keys(ROLE_OF).filter((r) => !['danger-solid', 'warning', 'success'].includes(r));

function missLine(theme, s) {
  const m = build[theme][s].misses;
  if (!m.length) return `${cap(s)}: every checked pair passes.`;
  const list = m.map((c) => `${c.fg} on ${c.bg} ${c.ratio.toFixed(2)}:1 (needs ${c.min})`).join('; ');
  return `${cap(s)}: ${m.length} pair${m.length === 1 ? '' : 's'} under the bar, kept as published: ${list}.`;
}

function tables() {
  let md = '';
  for (const [theme, t] of Object.entries(THEMES)) {
    const schemes = SCHEMES.filter((s) => build[theme][s].own);
    md += `\n### ${t.label}\n\n${cap(t.note)}. Source: ${t.source.split('; ').map(link).join(', ')}.\n\n`;
    md += `| Role | ${schemes.map(cap).join(' | ')} |\n|---|${schemes.map(() => '---').join('|')}|\n`;
    for (const role of SHOWN) {
      md += `| \`--${role}\` | ${schemes.map((s) => { const v = build[theme][s].sem[role]; return `\`${v.hex}\` ${v.name}`; }).join(' | ')} |\n`;
    }
    md += `\n${schemes.map((s) => missLine(theme, s)).join('\n\n')}\n`;
  }
  return md;
}

const stylePath = join(here, '..', 'style.md');
const START = '<!-- tokens:start -->';
const END = '<!-- tokens:end -->';
const style = readFileSync(stylePath, 'utf8');
if (!style.includes(START) || !style.includes(END)) throw new Error(`${stylePath} lacks the token markers`);
writeFileSync(stylePath, `${style.slice(0, style.indexOf(START) + START.length)}\n${tables()}\n${style.slice(style.indexOf(END))}`);

let checked = 0;
let missed = 0;
for (const [theme, b] of Object.entries(build)) {
  for (const s of SCHEMES.filter((x) => b[x].own)) {
    checked += b[s].checks.length;
    missed += b[s].misses.length;
    for (const m of b[s].misses) process.stdout.write(`${theme} ${s}: ${m.fg} on ${m.bg} ${m.ratio.toFixed(2)} < ${m.min}\n`);
  }
}
process.stdout.write(`themes.css and style.md written: ${Object.keys(THEMES).length} themes, ${checked} pairs checked, ${missed} under the bar.\n`);
