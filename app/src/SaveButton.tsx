import { Button as UiButton } from '@ui-sdk/react/button';
import { useEffect, useRef } from 'react';
import { Button } from './Button';
import type { Command, Reply, State } from './generated/core-protocol';
import { dialogOpen } from './pageDialog';

interface SaveButtonProps {
  state: State | null;
  /** An operation runs (`State.operation`). */
  busy: boolean;
  /** The page waits for a command's reply. */
  pending: boolean;
  send: (command: Command) => Promise<Reply | null>;
}

/**
 * Save (features B1, B24). On while a tree is loaded (`State.editable`) and the page is idle;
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
    <UiButton render={<Button tier="primary" />} focusableWhenDisabled={pending} disabled={!enabled}
      aria-keyshortcuts="Control+S Meta+S" onClick={() => save.current()}>
      {busy && state?.operation === 'save' ? 'Saving...' : 'Save'}
    </UiButton>
  );
}

/**
 * Deploy (F8 S3, minimal; S4 designs the pair): writes the open pad copy to its duckyPad. On while a linked copy
 * is open, its pad was found by the last Connect or Deploy, and the page is idle. Unsaved edits are saved first;
 * the core runs every check of Save and asks every question (core-protocol.md, `deploy`).
 */
export function DeployButton({ state, busy, pending, send }: SaveButtonProps) {
  const enabled = !!state?.pad_copy?.serial && state.pad_connected && !busy && !pending;
  return (
    <UiButton render={<Button tier="secondary" />} focusableWhenDisabled={pending} disabled={!enabled}
      onClick={() => void send({ name: 'deploy' })}>
      {busy && state?.operation === 'deploy' ? 'Deploying...' : 'Deploy'}
    </UiButton>
  );
}
