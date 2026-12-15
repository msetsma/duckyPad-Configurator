// F24 D3: the colour themes, the one source for themes.css and the token tables in ../style.md.
// Run from this folder: node themes.mjs   (it fails when a text and background pair misses WCAG AA)
//
// Three tiers, shaped after Radix Colors and Material Design 3:
//   base       12-step ramps per hue (gray, accent, red, amber, green), made in OKLCH and clipped to sRGB.
//              Radix's step meanings: 1-2 backgrounds, 3-5 component fills (normal, hover, selected), 6-8 borders,
//              9-10 solid fills, 11 low-contrast text, 12 high-contrast text.
//   semantic   roles a screen speaks in (--bg-pane, --text-muted, --accent ...), each a base step, per scheme.
//   component  roles of one control (--tab-active-bg, --cap-ring ...), in tokens.css, from the semantic roles.
import { readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));

// ---------- colour maths: OKLCH to sRGB, WCAG contrast ----------

function oklchToLinear(L, C, h) {
  const a = C * Math.cos((h * Math.PI) / 180);
  const b = C * Math.sin((h * Math.PI) / 180);
  const l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3;
  const m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3;
  const s = (L - 0.0894841775 * a - 1.291485548 * b) ** 3;
  return [
    4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
    -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
    -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s,
  ];
}

const inGamut = (rgb) => rgb.every((v) => v >= -1e-4 && v <= 1 + 1e-4);

/** The colour at L and h with the most chroma up to C that sRGB can show. */
function clip(L, C, h) {
  if (inGamut(oklchToLinear(L, C, h))) return oklchToLinear(L, C, h);
  let lo = 0;
  let hi = C;
  for (let i = 0; i < 24; i++) {
    const mid = (lo + hi) / 2;
    if (inGamut(oklchToLinear(L, mid, h))) lo = mid; else hi = mid;
  }
  return oklchToLinear(L, lo, h);
}

const gamma = (v) => (v <= 0.0031308 ? 12.92 * v : 1.055 * v ** (1 / 2.4) - 0.055);
const toHex = (lin) => `#${lin.map((v) => Math.round(Math.min(1, Math.max(0, gamma(v))) * 255).toString(16).padStart(2, '0')).join('')}`;
const fromHex = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
const luminance = (hex) => { const [r, g, b] = fromHex(hex); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
const contrast = (x, y) => { const [a, b] = [luminance(x), luminance(y)].sort((p, q) => q - p); return (a + 0.05) / (b + 0.05); };

// ---------- base tier: ramps ----------

const GRAY_L = {
  light: [0.995, 0.982, 0.958, 0.937, 0.915, 0.893, 0.862, 0.8, 0.62, 0.58, 0.5, 0.22],
  dark: [0.17, 0.195, 0.23, 0.26, 0.29, 0.32, 0.37, 0.45, 0.58, 0.62, 0.79, 0.945],
};
const GRAY_C = [0.3, 0.5, 0.8, 1, 1, 1.1, 1.2, 1.4, 1.6, 1.6, 1.4, 1];
const HUE_L = {
  light: [0.993, 0.978, 0.95, 0.92, 0.885, 0.845, 0.79, 0.72, null, null, 0.5, 0.3],
  dark: [0.18, 0.21, 0.26, 0.3, 0.34, 0.39, 0.45, 0.53, null, null, 0.82, 0.95],
};
const HUE_C = [0.06, 0.15, 0.3, 0.45, 0.55, 0.65, 0.72, 0.85, 1, 1, 0.8, 0.45];

function grayRamp(scheme, h, c) {
  return GRAY_L[scheme].map((L, i) => toHex(clip(L, c * GRAY_C[i], h)));
}

/** A hue's ramp. Step 9 is the solid fill at `solid` lightness; step 10, its hover, a notch darker in both schemes,
 * so text on the fill keeps its contrast on hover. */
function hueRamp(scheme, h, c, solid) {
  return HUE_L[scheme].map((L, i) => {
    const l = i === 8 ? solid : i === 9 ? solid - 0.04 : L;
    return toHex(clip(l, c * HUE_C[i], h));
  });
}

// Status hues are the same in every theme, so red always means an error.
const STATUS = { red: [27, 0.2, 0.58, 0.62], amber: [75, 0.17, 0.8, 0.8], green: [150, 0.15, 0.6, 0.66] };

const THEMES = {
  graphite: { label: 'Graphite', note: 'neutral grey, system blue; the Apple default', gray: [265, 0.006], accent: [255, 0.2, 0.55, 0.57] },
  amber: { label: 'Amber', note: "cool grey with today's duckyPad yellow", gray: [250, 0.008], accent: [85, 0.17, 0.84, 0.84] },
  sage: { label: 'Sage', note: 'green-grey with a teal accent; calm', gray: [165, 0.01], accent: [180, 0.12, 0.55, 0.55] },
  iris: { label: 'Iris', note: 'violet-grey with an iris accent', gray: [290, 0.012], accent: [285, 0.19, 0.53, 0.56] },
};

function baseTier(theme, scheme) {
  const t = THEMES[theme];
  const [ah, ac, al, ad] = t.accent;
  const ramps = {
    gray: grayRamp(scheme, ...t.gray),
    accent: hueRamp(scheme, ah, ac, scheme === 'light' ? al : ad),
  };
  for (const [name, [h, c, l, d]] of Object.entries(STATUS)) ramps[name] = hueRamp(scheme, h, c, scheme === 'light' ? l : d);
  return ramps;
}

// ---------- semantic tier ----------

/** Each role names a base step: ['gray', 3]. Light and dark differ: light panes sit on a darker window,
 * dark panes are lifted from it. */
const ROLES = {
  light: {
    'bg-window': ['gray', 3], 'bg-pane': ['gray', 1], 'bg-nav': ['gray', 2], 'bg-chrome': ['gray', 2], 'bg-editor': ['gray', 1],
    'bg-raised': ['gray', 1], 'bg-control': ['gray', 3], 'bg-control-hover': ['gray', 4], 'bg-hover': ['gray', 3],
    'bg-selected': ['accent', 4], 'bg-selected-hover': ['accent', 5],
    'border-subtle': ['gray', 6], 'border-input': ['gray', 7], 'border-strong': ['gray', 8],
    'text': ['gray', 12], 'text-muted': ['gray', 11], 'text-faint': ['gray', 9], 'text-accent': ['accent', 11],
    'accent': ['accent', 9], 'accent-hover': ['accent', 10],
    'danger': ['red', 11], 'danger-solid': ['red', 9], 'danger-bg': ['red', 3],
    'warning': ['amber', 11], 'warning-solid': ['amber', 9], 'warning-bg': ['amber', 3],
    'success': ['green', 11], 'success-solid': ['green', 9],
  },
  dark: {
    'bg-window': ['gray', 1], 'bg-pane': ['gray', 2], 'bg-nav': ['gray', 2], 'bg-chrome': ['gray', 3], 'bg-editor': ['gray', 1],
    'bg-raised': ['gray', 3], 'bg-control': ['gray', 4], 'bg-control-hover': ['gray', 5], 'bg-hover': ['gray', 4],
    'bg-selected': ['accent', 4], 'bg-selected-hover': ['accent', 5],
    'border-subtle': ['gray', 6], 'border-input': ['gray', 7], 'border-strong': ['gray', 8],
    'text': ['gray', 12], 'text-muted': ['gray', 11], 'text-faint': ['gray', 9], 'text-accent': ['accent', 11],
    'accent': ['accent', 9], 'accent-hover': ['accent', 10],
    'danger': ['red', 11], 'danger-solid': ['red', 9], 'danger-bg': ['red', 3],
    'warning': ['amber', 11], 'warning-solid': ['amber', 9], 'warning-bg': ['amber', 3],
    'success': ['green', 11], 'success-solid': ['green', 9],
  },
};

function semanticTier(ramps, scheme) {
  const hex = {};
  const ref = {};
  for (const [role, [ramp, step]] of Object.entries(ROLES[scheme])) {
    hex[role] = ramps[ramp][step - 1];
    ref[role] = `${ramp}-${step}`;
  }
  // Text on the accent fill: white, or the darkest gray when the fill is light (a yellow accent).
  const white = '#ffffff';
  const onAccent = contrast(white, hex.accent) >= 4.5 ? white : '#1a1600';
  hex['text-on-accent'] = onAccent; ref['text-on-accent'] = onAccent === white ? 'white' : 'near black';
  // The selection line (a ring, an on switch, the focused tab's mark) must reach 3:1 on the pane (WCAG 1.4.11);
  // a light accent on a light pane does not, so it takes the accent's text step there.
  const line = contrast(hex.accent, hex['bg-pane']) >= 3 ? 'accent' : 'text-accent';
  hex['accent-line'] = hex[line]; ref['accent-line'] = ref[line];
  hex['focus-ring'] = hex['accent-line']; ref['focus-ring'] = ref[line];
  return { hex, ref };
}

// ---------- the contrast check (the polish bar: every text and background pair passes AA) ----------

const TEXT_BGS = ['bg-window', 'bg-pane', 'bg-nav', 'bg-chrome', 'bg-editor', 'bg-raised', 'bg-control', 'bg-selected'];
const PAIRS = [
  ...TEXT_BGS.map((bg) => ['text', bg, 4.5]),
  ...TEXT_BGS.map((bg) => ['text-muted', bg, 4.5]),
  ...['bg-pane', 'bg-editor', 'bg-selected', 'bg-chrome'].map((bg) => ['text-accent', bg, 4.5]),
  ['text-on-accent', 'accent', 4.5], ['text-on-accent', 'accent-hover', 4.5],
  ...['bg-pane', 'bg-editor', 'bg-chrome', 'danger-bg'].map((bg) => ['danger', bg, 4.5]),
  ['warning', 'warning-bg', 4.5], ['warning', 'bg-pane', 4.5], ['success', 'bg-pane', 4.5],
  // Incidental text (placeholders, line numbers, empty key numbers) and UI lines need 3:1.
  ...['bg-pane', 'bg-editor', 'bg-chrome', 'bg-window'].map((bg) => ['text-faint', bg, 3]),
  ['accent-line', 'bg-pane', 3], ['accent-line', 'bg-editor', 3], ['border-strong', 'bg-pane', 1.5],
];

// ---------- output ----------

const build = {};
const failures = [];
for (const theme of Object.keys(THEMES)) {
  build[theme] = {};
  for (const scheme of ['light', 'dark']) {
    const ramps = baseTier(theme, scheme);
    const sem = semanticTier(ramps, scheme);
    const checks = PAIRS.map(([fg, bg, min]) => {
      const ratio = contrast(sem.hex[fg], sem.hex[bg]);
      if (ratio < min) failures.push(`${theme} ${scheme}: ${fg} on ${bg} is ${ratio.toFixed(2)}, needs ${min}`);
      return { fg, bg, min, ratio };
    });
    build[theme][scheme] = { ramps, sem, checks };
  }
}

function block(theme, scheme) {
  const { ramps, sem } = build[theme][scheme];
  const base = Object.entries(ramps).map(([name, steps]) => `  ${steps.map((hex, i) => `--${name}-${i + 1}: ${hex};`).join(' ')}`).join('\n');
  const semantic = Object.keys(sem.hex).map((role) => {
    const r = sem.ref[role];
    return `--${role}: ${/^(white|near black)$/.test(r) ? sem.hex[role] : `var(--${r})`};`;
  });
  const lines = [];
  for (let i = 0; i < semantic.length; i += 4) lines.push(`  ${semantic.slice(i, i + 4).join(' ')}`);
  return `  color-scheme: ${scheme};\n  /* base */\n${base}\n  /* semantic */\n${lines.join('\n')}`;
}

let css = '/* Written by themes.mjs. Do not edit: change themes.mjs and run it. */\n';
// Each theme's accent, for the theme picker's dots (the light accent, or the dark one when the light is too pale).
css += `:root {\n${Object.keys(THEMES).map((t) => `  --swatch-${t}: ${build[t].light.sem.hex['accent']};`).join('\n')}\n}\n`;
for (const theme of Object.keys(THEMES)) {
  for (const scheme of ['light', 'dark']) {
    css += `\n/* ${THEMES[theme].label}, ${scheme} */\n:root[data-theme="${theme}"][data-scheme="${scheme}"] {\n${block(theme, scheme)}\n}\n`;
    css += `@media (prefers-color-scheme: ${scheme}) {\n:root[data-theme="${theme}"][data-scheme="auto"] {\n${block(theme, scheme)}\n}\n}\n`;
  }
}
writeFileSync(join(here, 'themes.css'), css);

// The token tables in style.md, between its markers.
function tables() {
  let md = '';
  for (const [theme, t] of Object.entries(THEMES)) {
    md += `\n### ${t.label}: ${t.note}\n\n| Role | Light | Dark |\n|---|---|---|\n`;
    for (const role of Object.keys(build[theme].light.sem.hex)) {
      const cell = (scheme) => `\`${build[theme][scheme].sem.hex[role]}\` (${build[theme][scheme].sem.ref[role]})`;
      md += `| \`--${role}\` | ${cell('light')} | ${cell('dark')} |\n`;
    }
    const worst = (scheme) => {
      const text = build[theme][scheme].checks.filter((c) => c.min === 4.5).sort((a, b) => a.ratio - b.ratio)[0];
      return `${text.fg} on ${text.bg} ${text.ratio.toFixed(2)}:1`;
    };
    md += `\nLowest text pair: light ${worst('light')}; dark ${worst('dark')}.\n`;
    md += `\nBase ramps, steps 1 to 12:\n\n| Ramp | Light | Dark |\n|---|---|---|\n`;
    for (const ramp of Object.keys(build[theme].light.ramps)) {
      md += `| ${ramp} | ${build[theme].light.ramps[ramp].map((h) => `\`${h}\``).join(' ')} | ${build[theme].dark.ramps[ramp].map((h) => `\`${h}\``).join(' ')} |\n`;
    }
  }
  return md;
}

const stylePath = join(here, '..', 'style.md');
const START = '<!-- tokens:start -->';
const END = '<!-- tokens:end -->';
const style = readFileSync(stylePath, 'utf8');
if (!style.includes(START)) throw new Error(`${stylePath} has no ${START} marker`);
writeFileSync(stylePath, `${style.slice(0, style.indexOf(START) + START.length)}\n${tables()}\n${style.slice(style.indexOf(END))}`);

const pairs = Object.values(build).flatMap((b) => [...b.light.checks, ...b.dark.checks]).length;
if (failures.length) {
  process.stderr.write(`${failures.length} pairs miss their contrast:\n${failures.join('\n')}\n`);
  process.exit(1);
}
process.stdout.write(`themes.css and style.md written: ${Object.keys(THEMES).length} themes, light and dark, ${pairs} pairs pass.\n`);
