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
 * F8: the accent button while there are unsaved edits. For a pad copy it writes the copy, never the pad.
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
    <UiButton render={<Button tier={state?.unsaved ? 'primary' : 'secondary'} />} focusableWhenDisabled={pending}
      disabled={!enabled} aria-keyshortcuts="Control+S Meta+S" onClick={() => save.current()}
      title={state?.pad_copy ? 'Save your edits into the pad copy on this computer (Ctrl+S)' : 'Save (Ctrl+S)'}>
      {busy && state?.operation === 'save' ? 'Saving...' : 'Save'}
    </UiButton>
  );
}

/** Whether Deploy can run: a linked pad copy is loaded and its duckyPad was found by the last Connect or Deploy. */
export function deployReady(state: State | null): boolean {
  return !!state?.editable && !!state.pad_copy?.serial && state.pad_connected;
}

/** Why Deploy is off, as its tooltip; null while it can run. */
function deployHint(state: State): string | null {
  const copy = state.pad_copy;
  if (!copy) return null;
  if (!state.editable) return 'The files of this copy did not load. Fix them, then Connect again (Ctrl+Shift+K) to deploy.';
  if (!copy.serial) return 'Connect this copy\'s duckyPad once to link it, then Deploy.';
  if (!state.pad_connected) return `Connect ${copy.pad_name} to deploy.`;
  return null;
}

/**
 * Deploy (F8 §4, §7): writes the open pad copy to its duckyPad. There only while a pad copy is open (an opened
 * folder has no Deploy); on while its pad is connected and the page is idle. The accent button while the copy is not
 * on the pad. Unsaved edits are saved first; the core runs every check of Save and asks every question
 * (core-protocol.md, `deploy`). No shortcut: the command palette has it.
 */
export function DeployButton({ state, busy, pending, send }: SaveButtonProps) {
  if (!state?.pad_copy) return null;
  const enabled = deployReady(state) && !busy && !pending;
  const accent = !!state.deploy_line && state.deploy_line.state !== 'on_pad';
  return (
    <UiButton render={<Button tier={accent ? 'primary' : 'secondary'} />} focusableWhenDisabled disabled={!enabled}
      title={deployHint(state) ?? `Write this copy to ${state.pad_copy.pad_name}`} onClick={() => void send({ name: 'deploy' })}>
      {busy && state.operation === 'deploy' ? 'Deploying...' : 'Deploy'}
    </UiButton>
  );
}
