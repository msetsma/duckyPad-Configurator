import { useEffect, useLayoutEffect, useState, useSyncExternalStore } from 'react';
import type { Transport } from './transport';

export type ThemeChoice = 'system' | 'light' | 'dark';

/** The choices in the order Settings lists them, with their labels. */
export const THEME_CHOICES: readonly (readonly [ThemeChoice, string])[] = [
  ['system', 'System'],
  ['light', 'Light'],
  ['dark', 'Dark'],
];

const KEY = 'duckypad.theme';
const DARK = '(prefers-color-scheme: dark)';

export function loadChoice(): ThemeChoice {
  try {
    const value = localStorage.getItem(KEY);
    if (value === 'light' || value === 'dark' || value === 'system') return value;
  } catch {
    // Storage blocked: fall back to the OS theme.
  }
  return 'system';
}

function saveChoice(choice: ThemeChoice): void {
  try {
    localStorage.setItem(KEY, choice);
  } catch {
    // Not stored; the choice still holds for this session.
  }
}

function systemIsDark(): boolean {
  return window.matchMedia?.(DARK).matches ?? false;
}

function onSystemChange(fn: () => void): () => void {
  const query = window.matchMedia?.(DARK);
  query?.addEventListener('change', fn);
  return () => query?.removeEventListener('change', fn);
}

/** Set `data-theme` before React renders, so a dark start never paints the light tokens. */
export function applyStoredTheme(): void {
  const choice = loadChoice();
  document.documentElement.dataset.theme = choice === 'system' ? (systemIsDark() ? 'dark' : 'light') : choice;
}

/**
 * The theme choice (system, light, dark; feature A3) and the theme it resolves to. Sets
 * `data-theme` on <html> and the window theme, so the title bar follows (edge case WN-11).
 * With "system", the window follows the OS (null) and the page follows `prefers-color-scheme`.
 */
export function useTheme(transport: Transport): [ThemeChoice, (choice: ThemeChoice) => void, 'light' | 'dark'] {
  const [choice, setChoice] = useState<ThemeChoice>(loadChoice);
  const dark = useSyncExternalStore(onSystemChange, systemIsDark);
  const resolved = choice === 'system' ? (dark ? 'dark' : 'light') : choice;

  useLayoutEffect(() => {
    document.documentElement.dataset.theme = resolved;
  }, [resolved]);

  useEffect(() => {
    transport.setWindowTheme(choice === 'system' ? null : choice).catch(() => {});
  }, [transport, choice]);

  const choose = (next: ThemeChoice) => {
    saveChoice(next);
    setChoice(next);
  };
  return [choice, choose, resolved];
}
