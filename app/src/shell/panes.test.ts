import { describe, expect, it } from 'vitest';
import { DEFAULT_PANES, PANE_LIMITS, parsePanes } from './panes';

describe('parsePanes', () => {
  it('gives the defaults for nothing stored or an unreadable value', () => {
    expect(parsePanes(null)).toEqual(DEFAULT_PANES);
    expect(parsePanes('not json')).toEqual(DEFAULT_PANES);
    expect(parsePanes('42')).toEqual(DEFAULT_PANES);
    expect(parsePanes('null')).toEqual(DEFAULT_PANES);
  });

  it('reads the stored sizes and switches', () => {
    expect(parsePanes(JSON.stringify({ nav: 500, list: 300, problems: 200, problemsOpen: true, padFlat: true })))
      .toEqual({ nav: 500, list: 300, problems: 200, problemsOpen: true, padFlat: true });
  });

  it('keeps each size in its range, rounded', () => {
    const parsed = parsePanes(JSON.stringify({ nav: 10, list: 9999, problems: 123.6 }));
    expect(parsed.nav).toBe(PANE_LIMITS.nav[0]);
    expect(parsed.list).toBe(PANE_LIMITS.list[1]);
    expect(parsed.problems).toBe(124);
  });

  it('takes the default for a value of the wrong type', () => {
    const parsed = parsePanes(JSON.stringify({ nav: '500', list: null, problems: Infinity, problemsOpen: 'yes', padFlat: 1 }));
    expect(parsed).toEqual(DEFAULT_PANES);
  });
});
