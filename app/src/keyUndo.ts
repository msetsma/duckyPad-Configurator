// Undo of the last key swap, Remove key or paste (checklist K10, G18, edge cases KY-7 and KY-17). The core
// holds the edit and its key (`State.key_undo`); the page only offers it and sends `undo_key_edit`.
import type { KeyboardEvent } from 'react';
import type { KeyUndo, UndoKeyEdit } from './generated/core-protocol';
import { dialogOpen } from './pageDialog';

const UNDO: UndoKeyEdit = { name: 'undo_key_edit' };

const UNDO_LABELS: Record<KeyUndo['kind'], string> = { swap: 'Undo swap', remove: 'Undo remove', paste: 'Undo paste' };

/** The Undo button's text. */
export function undoLabel(undo: KeyUndo): string {
  return UNDO_LABELS[undo.kind];
}

/** A text box keeps Ctrl+Z for its own text: the key name box and the CodeMirror script box. */
export function inTextBox(target: EventTarget): boolean {
  return target instanceof Element && target.closest('input, textarea, select, [contenteditable]:not([contenteditable="false"])') !== null;
}

/**
 * Ctrl+Z (Cmd+Z on macOS) anywhere in the profile panel but a text box undoes the core's last key
 * edit. `enabled` is false while a command waits for its reply or an operation runs. While a dialog
 * of the page is open the key does nothing: the dialog's draft (a key colour) belongs to the selected
 * key, and an undo would select another one under it.
 */
export function onUndoKey(event: KeyboardEvent, undo: KeyUndo | null, enabled: boolean, send: (command: UndoKeyEdit) => void): void {
  const ctrlZ = (event.ctrlKey || event.metaKey) && !event.altKey && !event.shiftKey && event.key.toLowerCase() === 'z';
  if (!ctrlZ || !undo || event.defaultPrevented || inTextBox(event.target) || dialogOpen()) return;
  event.preventDefault();
  if (enabled) send(UNDO);
}
