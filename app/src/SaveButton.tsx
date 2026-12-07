import { Button } from '@ui-sdk/react/button';
import { useEffect, useRef } from 'react';
import type { Command, Reply, State } from './generated/core-protocol';

interface SaveButtonProps {
  state: State | null;
  /** An operation runs (`State.operation`). */
  busy: boolean;
  /** The page waits for a command's reply. */
  pending: boolean;
  send: (command: Command) => Promise<Reply | null>;
}

/** A dialog of the page is open: it holds an edit (a name, a choice) that is not in the model yet. */
function dialogOpen(): boolean {
  return document.querySelector('[role="dialog"], [role="alertdialog"]') !== null;
}

/**
 * Save (features B1, B24) and the Unsaved badge. On while a tree is loaded (`State.editable`) and the page is idle;
 * Ctrl+S or Cmd+S presses it. The core runs every check and asks every question (core-protocol.md, `save`).
 */
export function SaveButton({ state, busy, pending, send }: SaveButtonProps) {
  const enabled = !!state?.editable && !busy && !pending;
  const save = useRef(() => {});
  save.current = () => {
    if (enabled) void send({ name: 'save' });
  };

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key.toLowerCase() !== 's' || !(event.ctrlKey || event.metaKey) || event.altKey || event.shiftKey) return;
      event.preventDefault(); // never the browser's "Save page as"
      if (!event.repeat && !dialogOpen()) save.current();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  return (
    <div className="save-wrap">
      <Button className="btn primary" focusableWhenDisabled={pending} disabled={!enabled}
        aria-keyshortcuts="Control+S Meta+S" onClick={() => save.current()}>
        {busy && state?.operation === 'save' ? 'Saving...' : 'Save'}
      </Button>
      {state?.unsaved && !busy && <span className="unsaved">Unsaved</span>}
    </div>
  );
}
