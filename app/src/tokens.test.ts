// F18 R2: the contrast rules of the palette in styles.css, for both themes. Text tokens reach 4.5:1 on every
// background token, control edges and the focus ring 3:1 (WCAG 1.4.3 and 1.4.11).
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

const css = readFileSync('src/styles.css', 'utf8');

/** The custom properties of the first rule whose selector is exactly `selector`. */
function block(selector: string): Record<string, string> {
  const start = css.indexOf(`${selector} {`);
  if (start < 0) throw new Error(`no ${selector} rule in styles.css`);
  const body = css.slice(css.indexOf('{', start) + 1, css.indexOf('}', start));
  return Object.fromEntries([...body.matchAll(/--([\w-]+):\s*([^;]+);/g)].map(([, name, value]) => [name, value.trim()]));
}

const light = block(':root');
const themes = { light, dark: { ...light, ...block(':root[data-theme="dark"]') } };

function hex(theme: Record<string, string>, name: string): string {
  const value = theme[name];
  const alias = value?.match(/^var\(--([\w-]+)\)$/);
  if (alias) return hex(theme, alias[1]);
  if (!value || !/^#[0-9a-f]{6}$/i.test(value)) throw new Error(`--${name} is not a #rrggbb colour: ${value}`);
  return value;
}

function luminance(color: string): number {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(color.slice(i, i + 2), 16) / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

const BACKGROUNDS = ['chrome', 'canvas', 'surface', 'surface-2'];
const TEXT = ['ink', 'ink-2', 'ink-3', 'accent-ink', 'ok', 'warn', 'danger'];
const EDGES = ['edge', 'accent-line', 'danger-line', 'ring'];
/** Text on a filled control or card: primary, primary hover, danger hover, the error card. */
const FILLED: [string, string][] = [['on-accent', 'accent'], ['on-accent', 'accent-hover'], ['danger', 'danger-bg'], ['ink', 'danger-bg']];

const pairs = (fgs: string[], bgs: string[]) => fgs.flatMap((fg) => bgs.map((bg): [string, string] => [fg, bg]));

describe.each(Object.entries(themes))('%s theme', (_, theme) => {
  const ratio = (fg: string, bg: string) => contrast(hex(theme, fg), hex(theme, bg));

  it.each([...pairs(TEXT, BACKGROUNDS), ...FILLED])('text --%s on --%s reaches 4.5:1', (fg, bg) => {
    expect(ratio(fg, bg)).toBeGreaterThanOrEqual(4.5);
  });

  it.each(pairs(EDGES, BACKGROUNDS))('control edge --%s on --%s reaches 3:1', (fg, bg) => {
    expect(ratio(fg, bg)).toBeGreaterThanOrEqual(3);
  });
});
