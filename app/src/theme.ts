// The look (A3, F24): a theme (the colours, `themes/`) and a scheme (Auto, Light, Dark). The theme registry writes the
// chosen theme's base and semantic tiers into one <style> element; `styles/tokens.css` holds the component tier.
import { useEffect, useLayoutEffect, useState, useSyncExternalStore } from 'react';
import { darkOnly, THEME_IDS, themeDeclarations, themeLabel, type Scheme, type ThemeId } from './themes/build';
import type { Transport } from './transport';

export type ThemeChoice = 'system' | 'light' | 'dark';
export type { ThemeId };

/** The schemes in the order Settings lists them, with their labels; "system" follows the OS. */
export const THEME_CHOICES: readonly (readonly [ThemeChoice, string])[] = [
  ['system', 'Auto'],
  ['light', 'Light'],
  ['dark', 'Dark'],
];

/** The themes in the order Settings lists them, with their labels. */
export const THEMES: readonly (readonly [ThemeId, string])[] = THEME_IDS.map((id) =>
  [id, darkOnly(id) ? `${themeLabel(id)} (dark only)` : themeLabel(id)] as const);

/** The app's own palette until F24 B3 makes Catppuccin Mocha the default (owner gate 2). */
export const DEFAULT_THEME: ThemeId = 'duckypad';
export const DEFAULT_SCHEME: ThemeChoice = 'system';

const SCHEME_KEY = 'duckypad.theme';
const THEME_KEY = 'duckypad.palette';
const DARK = '(prefers-color-scheme: dark)';
const STYLE_ID = 'duckypad-theme';

function read(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null; // Storage blocked: the defaults hold.
  }
}

function write(key: string, value: string): void {
  try {
    localStorage.setItem(key, value);
  } catch {
    // Not stored; the choice still holds for this session.
  }
}

export function loadChoice(): ThemeChoice {
  const value = read(SCHEME_KEY);
  return value === 'light' || value === 'dark' || value === 'system' ? value : DEFAULT_SCHEME;
}

export function loadTheme(): ThemeId {
  const value = read(THEME_KEY);
  return (THEME_IDS as readonly string[]).includes(value ?? '') ? value as ThemeId : DEFAULT_THEME;
}

function systemIsDark(): boolean {
  return window.matchMedia?.(DARK).matches ?? false;
}

function onSystemChange(fn: () => void): () => void {
  const query = window.matchMedia?.(DARK);
  query?.addEventListener('change', fn);
  return () => query?.removeEventListener('change', fn);
}

/** The scheme a theme shows: the choice, the OS's for "system", always dark for a theme with no light version. */
export function resolveScheme(theme: ThemeId, choice: ThemeChoice, systemDark: boolean): Scheme {
  if (darkOnly(theme)) return 'dark';
  if (choice === 'system') return systemDark ? 'dark' : 'light';
  return choice;
}

/** Writes the theme's tiers and marks <html> with the scheme (`data-theme`) and the theme (`data-palette`). */
export function applyLook(theme: ThemeId, scheme: Scheme): void {
  const root = document.documentElement;
  root.dataset.theme = scheme;
  root.dataset.palette = theme;
  let style = document.getElementById(STYLE_ID);
  if (!style) {
    style = document.createElement('style');
    style.id = STYLE_ID;
    document.head.append(style);
  }
  style.textContent = `:root {\n  ${themeDeclarations(theme, scheme)}\n}\n`;
}

/** Writes the stored look before React renders, so the first paint is in it. */
export function applyStoredTheme(): void {
  const theme = loadTheme();
  applyLook(theme, resolveScheme(theme, loadChoice(), systemIsDark()));
}

export interface Look {
  theme: ThemeId;
  choice: ThemeChoice;
  scheme: Scheme;
  setTheme: (theme: ThemeId) => void;
  setChoice: (choice: ThemeChoice) => void;
}

/**
 * The theme and scheme (feature A3, F24). Writes the look into the page and the window theme, so the title bar
 * follows (edge case WN-11). With Auto, the window follows the OS (null) and the page `prefers-color-scheme`.
 */
export function useTheme(transport: Transport): Look {
  const [choice, setChoiceState] = useState<ThemeChoice>(loadChoice);
  const [theme, setThemeState] = useState<ThemeId>(loadTheme);
  const dark = useSyncExternalStore(onSystemChange, systemIsDark);
  const scheme = resolveScheme(theme, choice, dark);

  useLayoutEffect(() => applyLook(theme, scheme), [theme, scheme]);

  const windowTheme = darkOnly(theme) ? 'dark' : choice === 'system' ? null : choice;
  useEffect(() => {
    transport.setWindowTheme(windowTheme).catch(() => {});
  }, [transport, windowTheme]);

  return {
    theme,
    choice,
    scheme,
    setTheme: (next) => { write(THEME_KEY, next); setThemeState(next); },
    setChoice: (next) => { write(SCHEME_KEY, next); setChoiceState(next); },
  };
}
