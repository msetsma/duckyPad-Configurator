// Keyboard shortcuts for the main actions (checklist A18, decision D10), from mockup B's key list.
// Others live with their control: Ctrl+S with Save (`SaveButton.tsx`), Ctrl+Z in the profile panel
// (`keyUndo.ts`), the zoom keys with the zoom (`zoom.ts`), the grid's arrows, M, Enter and Esc in
// `ProfileGrid.tsx`, the profile list's arrows (`ProfileList.tsx`, `profileReorder.ts`), ? with its sheet (`ShortcutSheet.tsx`),
// Ctrl+K with the command palette (`CommandPalette.tsx`). Ctrl+C and Ctrl+V copy and paste the selected key (`keyClipboard.ts`).
import { useEffect, useRef } from 'react';
import type { Connect, CopyKey, OpenFolder, PasteKey, Reply, SelectProfile, State, TurnPage } from './generated/core-protocol';
import { copyCommand, pasteCommand } from './keyClipboard';
import { isChannel } from './keyGrid';
import { inTextBox } from './keyUndo';
import { dialogOpen } from './pageDialog';
import { zoomKey } from './zoom';

export type ShortcutCommand = Connect | OpenFolder | SelectProfile | TurnPage | CopyKey | PasteKey;

/** The keys a shortcut reads from a key event. */
export type ShortcutKey = Pick<KeyboardEvent, 'key' | 'code' | 'ctrlKey' | 'metaKey' | 'altKey' | 'shiftKey' | 'target'>;

/** The list the shortcut sheet shows (`ShortcutSheet.tsx`); Ctrl is Cmd on macOS. */
/** Connect's shortcut as `aria-keyshortcuts` names it, for every Connect button (R10 moved it off Ctrl+K). */
export const CONNECT_KEYS = 'Control+Shift+K Meta+Shift+K';

export const SHORTCUT_LIST: readonly (readonly [string, string])[] = [
  ['Ctrl+K', 'Find a command, profile or key'],
  ['Ctrl+S', 'Save'],
  ['Ctrl+O', 'Open folder'],
  ['Ctrl+Shift+K', 'Connect to a duckyPad'],
  ['Ctrl+1 to Ctrl+9', 'Show profile 1 to 9'],
  ['Page Up, Page Down', 'Show the previous or next profile'],
  ['[ and ]', 'Previous or next expansion module'],
  ['Ctrl+C, Ctrl+V', 'Copy the selected key, paste it into the selected slot'],
  ['Ctrl+Z', 'Undo the last key swap, Remove key or paste'],
  ['Ctrl+= , Ctrl+- , Ctrl+0', 'Zoom in, zoom out, default zoom'],
  ['Ctrl+\\, Ctrl+Shift+\\', 'Split the editor right or down (up to 3 groups)'],
  ['Ctrl+W', 'Close the editor tab'],
  ['Ctrl+Shift+M', 'Show or hide Problems'],
  ['Arrows, Enter, M, Esc', 'In the key grid: move, open, carry a key, cancel'],
  ['Up, Down', 'In the profile list: show the previous or next profile'],
  ['Alt+Up, Alt+Down, Alt+Home, Alt+End', 'In the profile list: move the profile'],
  ['Shift+F10', 'In the profile list: the profile menu'],
  ['?', 'Show this list'],
];

/** macOS names the shortcut key Cmd. */
const MAC = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent);

/** `keys` as `SHORTCUT_LIST` writes them, in the platform's names. */
export function platformKeys(keys: string): string {
  return MAC ? keys.replaceAll('Ctrl', 'Cmd') : keys;
}

/** The digit 1 to 9 of Ctrl+digit: by key, or by key position for layouts that need Shift for digits (AZERTY). */
function profileDigit(key: ShortcutKey): number | null {
  const digit = /^[1-9]$/.test(key.key) ? key.key : /^Digit([1-9])$/.exec(key.code)?.[1];
  return digit ? Number(digit) : null;
}

/** A menu holds the focus: its own keys come first. */
function inMenu(target: EventTarget | null): boolean {
  return target instanceof Element && target.closest('[role="menu"], [role="listbox"]') !== null;
}

/**
 * Text the user selected on the page, with the focus off every control: Ctrl+C copies that text, not the key. A click on
 * a key focuses it without clearing an older selection (Chromium), so a focused control means the key.
 */
function textSelected(target: EventTarget): boolean {
  const selection = window.getSelection();
  const onControl = target instanceof Element && target.closest('button, [role="button"], [role="checkbox"], [role="tab"]') !== null;
  return !onControl && !!selection && !selection.isCollapsed && selection.toString() !== '';
}

/**
 * Ctrl+C or Ctrl+V on the selected key, or null. A text box (the name boxes, the CodeMirror script box), a menu and a
 * dialog keep their own copy and paste, and so does text selected on the page.
 */
function clipCommand(key: ShortcutKey, state: State): CopyKey | PasteKey | null {
  const target = key.target as EventTarget;
  if (inTextBox(target) || inMenu(target) || dialogOpen() || textSelected(target)) return null;
  return key.key.toLowerCase() === 'v' ? pasteCommand(state) : copyCommand(state);
}

/** The shown profile's pad has expansion module channels: the grid shows them only on a Pro (`State.visible_slots`). */
export function hasModules(state: State): boolean {
  return state.visible_slots.some(isChannel);
}

/** Ctrl+K opens the command palette, also from a text box. */
export function isPaletteKey(key: ShortcutKey): boolean {
  return (key.ctrlKey || key.metaKey) && !key.altKey && !key.shiftKey && key.key.toLowerCase() === 'k';
}

/** `?` outside a text box and a menu opens the shortcut sheet. */
export function isSheetKey(key: ShortcutKey): boolean {
  return key.key === '?' && !key.ctrlKey && !key.metaKey && !key.altKey
    && !inTextBox(key.target as EventTarget) && !inMenu(key.target as EventTarget);
}

/** The command a key press stands for in `state`, or null. The page's locks are the hook's. */
export function shortcutCommand(key: ShortcutKey, state: State): ShortcutCommand | null {
  // A zoom key is the zoom's alone: on AZERTY `-` is the Digit6 key, so Ctrl+- would also show profile 6.
  if (zoomKey(key) !== null) return null;
  const mod = (key.ctrlKey || key.metaKey) && !key.altKey;
  if (mod && !key.shiftKey && key.key.toLowerCase() === 'o') return { name: 'open_folder' };
  if (mod && !key.shiftKey && /^[cv]$/i.test(key.key)) return clipCommand(key, state);
  // Plain Ctrl+K is the command palette's (F20).
  if (mod && key.shiftKey && key.key.toLowerCase() === 'k') return { name: 'connect' };
  const digit = mod ? profileDigit(key) : null;
  if (digit !== null)
    return state.editable && digit <= state.profile_names.length ? { name: 'select_profile', index: digit - 1 } : null;
  if (key.ctrlKey || key.metaKey || key.altKey || inTextBox(key.target as EventTarget) || inMenu(key.target as EventTarget))
    return null;
  const selected = state.selected_profile;
  if ((key.key === 'PageUp' || key.key === 'PageDown') && state.editable && selected !== null) {
    const index = selected + (key.key === 'PageDown' ? 1 : -1);
    return index >= 0 && index < state.profile_names.length ? { name: 'select_profile', index } : null;
  }
  if ((key.key === '[' || key.key === ']') && state.editable && state.profile && hasModules(state))
    return { name: 'turn_page', direction: key.key === ']' ? 'next' : 'previous' };
  return null;
}

/** Shortcuts a held key does not repeat: each opens a dialog or makes one edit. */
const ONCE: ReadonlySet<ShortcutCommand['name']> = new Set(['open_folder', 'connect', 'copy_key', 'paste_key']);

/**
 * Listen for the shortcuts on the window. A shortcut does nothing while `enabled` is false (an
 * operation runs or a reply is due) and while a dialog of the page is open, since that dialog holds an
 * edit not yet in the model; its key still never reaches the webview (Ctrl+O). A key another control
 * took first (the profile tabs' Page Up) is left alone.
 */
export function useShortcuts(state: State | null, enabled: boolean, send: (command: ShortcutCommand) => Promise<Reply | null>): void {
  const latest = useRef({ state, enabled, send });
  latest.current = { state, enabled, send };
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const { state, enabled, send } = latest.current;
      if (!state || event.defaultPrevented || event.isComposing) return;
      const command = shortcutCommand(event, state);
      if (!command) return;
      event.preventDefault();
      if (!enabled || dialogOpen() || (event.repeat && ONCE.has(command.name))) return;
      if (command.name === 'select_profile' && command.index === state.selected_profile) return;
      void send(command);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);
}
