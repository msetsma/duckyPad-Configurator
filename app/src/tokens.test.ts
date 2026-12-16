// F24: the token tiers. Every theme defines every semantic role in both schemes, and the component tier and the
// regions' styles name only roles a theme defines. Owner gate 2 (2026-12-15): the themes keep their own colours,
// so there is no contrast rule.
import { readdirSync, readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { THEMES } from './themes/data';
import { DEVICE_ROLES, ROLE_OF, semantic, swatch, THEME_IDS, themeDeclarations, variantOf } from './themes/build';

const SCHEMES = ['light', 'dark'] as const;
const HEX = /^#[0-9a-f]{6}$/i;

/** Every custom property each theme declares, as `themeDeclarations` writes it. */
function declared(id: (typeof THEME_IDS)[number], scheme: (typeof SCHEMES)[number]): Set<string> {
  return new Set([...themeDeclarations(id, scheme).matchAll(/--([\w-]+):/g)].map(([, name]) => name));
}

describe.each(THEME_IDS)('theme %s', (id) => {
  it.each(SCHEMES)('defines every semantic role as a palette colour in %s', (scheme) => {
    const { variant, scheme: shown } = variantOf(id, scheme);
    const roles = semantic(variant, shown);
    for (const role of Object.keys(ROLE_OF)) expect(roles[role as keyof typeof ROLE_OF].hex, role).toMatch(HEX);
    for (const role of [...Object.keys(ROLE_OF), ...DEVICE_ROLES]) expect(declared(id, scheme), role).toContain(role);
  });

  it('has a source and a swatch', () => {
    expect(THEMES[id].source).not.toBe('');
    expect(swatch(id).accent).toMatch(HEX);
  });
});

describe('the styles', () => {
  const styles = readdirSync('src/styles').filter((name) => name.endsWith('.css'))
    .map((name) => readFileSync(`src/styles/${name}`, 'utf8')).join('\n');
  const defined = new Set([
    ...declared('duckypad', 'light'),
    ...[...styles.matchAll(/(--[\w-]+)\s*:/g)].map(([, name]) => name.slice(2)),
  ]);
  /** Set by ui-sdk, or by the page on an element (a key's colour, a swatch, a pane size). */
  const local = /^(segmented-control-[\w-]+|color-[\w-]+|swatch-[\w-]+|c|t|kd|swatch|open-row|keys-rows|nav|list|problems)$/;

  it('name only custom properties that a theme or the tokens define', () => {
    const used = new Set([...styles.matchAll(/var\(--([\w-]+)/g)].map(([, name]) => name));
    const missing = [...used].filter((name) => !defined.has(name) && !local.test(name));
    expect(missing).toEqual([]);
  });
});
