// F24 B2: the sizes of the resizable panes, kept between visits as the theme is (`theme.ts`): the navigator's width,
// the profile list's height over the pad, the Problems panel's height and whether it is open. Settings has a Reset.
import { useEffect, useState } from 'react';

const KEY = 'duckypad.panes';

export interface PaneSizes {
  /** The navigator column (profile list over the pad), px. */
  readonly nav: number;
  /** The profile list over the pad, px. */
  readonly list: number;
  /** The open Problems panel, px. */
  readonly problems: number;
  readonly problemsOpen: boolean;
  /** Owner round 2, item 54: the navigator column is hidden (Customize layout, Ctrl+B). */
  readonly navHidden: boolean;
}

export const DEFAULT_PANES: PaneSizes = { nav: 400, list: 240, problems: 180, problemsOpen: false, navHidden: false };

/** Each size's range: a pane never hides its neighbour. */
export const PANE_LIMITS: Readonly<Record<'nav' | 'list' | 'problems', readonly [number, number]>> = {
  nav: [260, 720], list: [96, 640], problems: [80, 480],
};

const clamp = (value: number, [min, max]: readonly [number, number]) => Math.round(Math.min(max, Math.max(min, value)));

/** The stored sizes, each kept in its range; a size that is missing or no number is the default. */
export function parsePanes(text: string | null): PaneSizes {
  let raw: Partial<Record<keyof PaneSizes, unknown>> = {};
  try {
    const parsed: unknown = text === null ? null : JSON.parse(text);
    if (parsed && typeof parsed === 'object') raw = parsed;
  } catch {
    // An unreadable value is the default.
  }
  const size = (name: 'nav' | 'list' | 'problems') => {
    const value = raw[name];
    return typeof value === 'number' && Number.isFinite(value) ? clamp(value, PANE_LIMITS[name]) : DEFAULT_PANES[name];
  };
  return {
    nav: size('nav'), list: size('list'), problems: size('problems'),
    problemsOpen: typeof raw.problemsOpen === 'boolean' ? raw.problemsOpen : DEFAULT_PANES.problemsOpen,
    navHidden: typeof raw.navHidden === 'boolean' ? raw.navHidden : DEFAULT_PANES.navHidden,
  };
}

function load(): PaneSizes {
  try {
    return parsePanes(localStorage.getItem(KEY));
  } catch {
    return DEFAULT_PANES;
  }
}

export interface Panes {
  readonly sizes: PaneSizes;
  /** Sets one size, kept in its range. */
  readonly resize: (name: 'nav' | 'list' | 'problems', value: number) => void;
  readonly toggleProblems: (open?: boolean) => void;
  readonly toggleNav: (shown?: boolean) => void;
  /** Settings "Reset pane sizes", and a double-click on a splitter for its own size. */
  readonly reset: (name?: 'nav' | 'list' | 'problems') => void;
  /** Whether any size differs from the default. */
  readonly changed: boolean;
}

export function usePanes(): Panes {
  const [sizes, setSizes] = useState(load);
  useEffect(() => {
    try {
      localStorage.setItem(KEY, JSON.stringify(sizes));
    } catch {
      // A store that refuses (private mode) keeps the sizes for this visit only.
    }
  }, [sizes]);
  return {
    sizes,
    resize: (name, value) => setSizes((old) => ({ ...old, [name]: clamp(value, PANE_LIMITS[name]) })),
    toggleProblems: (open) => setSizes((old) => ({ ...old, problemsOpen: open ?? !old.problemsOpen })),
    toggleNav: (shown) => setSizes((old) => ({ ...old, navHidden: shown === undefined ? !old.navHidden : !shown })),
    reset: (name) => setSizes((old) => (name ? { ...old, [name]: DEFAULT_PANES[name] } : DEFAULT_PANES)),
    changed: (['nav', 'list', 'problems'] as const).some((name) => sizes[name] !== DEFAULT_PANES[name]),
  };
}
