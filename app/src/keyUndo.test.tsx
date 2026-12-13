// Ctrl+Z in the profile panel (K10): it undoes the core's last key edit, except in a text box.
import { fireEvent, render, screen } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import type { KeyUndo, UndoKeyEdit } from './generated/core-protocol';
import { onUndoKey, undoLabel } from './keyUndo';

function panel(undo: KeyUndo | null, enabled = true) {
  const send = vi.fn<(command: UndoKeyEdit) => void>();
  render(
    <div onKeyDown={(event) => onUndoKey(event, undo, enabled, send)}>
      <button type="button">Remove key</button>
      <input aria-label="Key name" />
      <textarea aria-label="Name lines" />
      <div contentEditable aria-label="Script" role="textbox" />
    </div>,
  );
  return send;
}

const REMOVE: KeyUndo = { kind: 'remove', slot: 3 };

it('Ctrl+Z or Cmd+Z on a button sends undo_key_edit', () => {
  const send = panel(REMOVE);
  const button = screen.getByRole('button', { name: 'Remove key' });
  expect(fireEvent.keyDown(button, { key: 'z', ctrlKey: true })).toBe(false);
  fireEvent.keyDown(button, { key: 'Z', metaKey: true });
  expect(send.mock.calls).toEqual([[{ name: 'undo_key_edit' }], [{ name: 'undo_key_edit' }]]);
});

it('a text box keeps Ctrl+Z for its own text', () => {
  const send = panel(REMOVE);
  for (const name of ['Key name', 'Name lines', 'Script'])
    expect(fireEvent.keyDown(screen.getByRole('textbox', { name }), { key: 'z', ctrlKey: true })).toBe(true);
  expect(send).not.toHaveBeenCalled();
});

it('with nothing to undo the key goes on', () => {
  const button = () => screen.getByRole('button', { name: 'Remove key' });
  const send = panel(null);
  expect(fireEvent.keyDown(button(), { key: 'z', ctrlKey: true })).toBe(true);
  expect(send).not.toHaveBeenCalled();
});

it('Shift or Alt with Ctrl+Z is not undo', () => {
  const send = panel(REMOVE);
  const button = screen.getByRole('button', { name: 'Remove key' });
  fireEvent.keyDown(button, { key: 'z', ctrlKey: true, shiftKey: true });
  fireEvent.keyDown(button, { key: 'z', ctrlKey: true, altKey: true });
  expect(send).not.toHaveBeenCalled();
});

it('while a command waits Ctrl+Z is taken but sends nothing', () => {
  const send = panel(REMOVE, false);
  expect(fireEvent.keyDown(screen.getByRole('button', { name: 'Remove key' }), { key: 'z', ctrlKey: true })).toBe(false);
  expect(send).not.toHaveBeenCalled();
});

it('while a dialog of the page is open Ctrl+Z does nothing, so a colour draft stays on its key', () => {
  // React bubbles a key press in a portalled dialog (the key colour picker) through the panel.
  const send = vi.fn<(command: UndoKeyEdit) => void>();
  render(
    <div onKeyDown={(event) => onUndoKey(event, REMOVE, true, send)}>
      <div role="dialog" aria-label="Key color"><button type="button">Apply</button></div>
    </div>,
  );
  expect(fireEvent.keyDown(screen.getByRole('button', { name: 'Apply' }), { key: 'z', ctrlKey: true })).toBe(true);
  expect(send).not.toHaveBeenCalled();
});

it('the Undo button names the edit it undoes, a paste included', () => {
  expect([undoLabel({ kind: 'swap', slot: 1 }), undoLabel(REMOVE), undoLabel({ kind: 'paste', slot: 2 })])
    .toEqual(['Undo swap', 'Undo remove', 'Undo paste']);
});
