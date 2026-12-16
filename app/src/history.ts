// Undo and redo of the app's edits (owner round 2, items 20 and 35). The core keeps the history (`State.history`,
// `core_process/history.py`); the page offers it and sends `undo` and `redo`. Ctrl+Z (Cmd+Z) anywhere but a text box
// undoes, Ctrl+Shift+Z or Ctrl+Y redoes; the key name box and the code editor keep their own text undo.
import { useEffect, useRef, type KeyboardEvent as ReactKeyboardEvent } from 'react';
import type { Command, EditHistory } from './generated/core-protocol';
import { dialogOpen } from './pageDialog';

export const UNDO: Command = { name: 'undo' };
export const REDO: Command = { name: 'redo' };

/** "Undo new key", or plain "Undo" with nothing to undo. */
export function undoLabel(history: EditHistory | null | undefined): string {
  return history?.undo ? `Undo ${history.undo}` : 'Undo';
}

export function redoLabel(history: EditHistory | null | undefined): string {
  return history?.redo ? `Redo ${history.redo}` : 'Redo';
}

/** A text box keeps Ctrl+Z for its own text: the key name box and the CodeMirror script box. */
export function inTextBox(target: EventTarget | null): boolean {
  return target instanceof Element && target.closest('input, textarea, select, [contenteditable]:not([contenteditable="false"])') !== null;
}

/** Which history key `event` is: Ctrl+Z undo; Ctrl+Shift+Z or Ctrl+Y redo (Cmd on macOS); null for any other. */
export function historyKey(event: KeyboardEvent | ReactKeyboardEvent): 'undo' | 'redo' | null {
  if (!(event.ctrlKey || event.metaKey) || event.altKey) return null;
  const key = event.key.toLowerCase();
  if (key === 'z') return event.shiftKey ? 'redo' : 'undo';
  if (key === 'y' && !event.shiftKey) return 'redo';
  return null;
}

/**
 * Ctrl+Z and Ctrl+Shift+Z for the whole window but a text box and a page dialog (its draft, a key colour, belongs to
 * the selected key). `enabled` is false while a command waits or an operation runs: the key is then taken, unsent.
 */
export function useHistoryKeys(history: EditHistory | null, enabled: boolean, send: (command: Command) => void): void {
  const latest = useRef({ history, enabled, send });
  latest.current = { history, enabled, send };
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const which = historyKey(event);
      const { history: now, enabled: on, send: run } = latest.current;
      if (!which || !now?.[which] || event.defaultPrevented || inTextBox(event.target) || dialogOpen()) return;
      event.preventDefault();
      if (on) run(which === 'undo' ? UNDO : REDO);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);
}
