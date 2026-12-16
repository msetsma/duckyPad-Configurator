// F18 R8: the pad stage while nothing is loaded. The three ways in are buttons here, and a Connect that loaded
// nothing leaves the core's hint (`State.connect_hint`) in view after its question is gone.
// F8 §8: launch reopens the copy edited last; when there is none to reopen, the pad list is here, with New pad copy.
import { Button as UiButton } from '@ui-sdk/react/button';
import { Button } from './Button';
import type { PadDialog } from './commands';
import { PadList } from './PadCopies';
import { CONNECT_KEYS } from './shortcuts';
import type { Command, ConnectHint, Reply, State } from './generated/core-protocol';

interface EmptyStateProps {
  state: State | null;
  /** No command may go out now (an operation runs, or the last command has no reply yet). */
  locked: boolean;
  send: (command: Command) => Promise<Reply | null>;
  /** A folder picker the page opens, starting in `directory`; null for Cancel. */
  chooseFolder: (title: string, directory: string) => Promise<string | null>;
  /** Open a pad copy dialog (New pad copy). */
  openDialog: (dialog: PadDialog) => void;
}

export function EmptyState({ state, locked, send, chooseFolder, openDialog }: EmptyStateProps) {
  const off = !state || locked;

  async function openBackup(backups: string): Promise<void> {
    const path = await chooseFolder('Open a backup', backups);
    if (path) await send({ name: 'open_folder', path });
  }

  return (
    <section className="empty-state" aria-labelledby="empty-state-title">
      <h2 id="empty-state-title">No duckyPad loaded</h2>
      <p>Connect a duckyPad, or open a backup or profile folder, to view its keys.</p>
      <div className="empty-actions">
        <UiButton render={<Button tier="primary" icon="plug" />} focusableWhenDisabled={locked} disabled={off}
          aria-keyshortcuts={CONNECT_KEYS} onClick={() => void send({ name: 'connect' })}>
          Connect a duckyPad
        </UiButton>
        <UiButton render={<Button icon="folder" />} focusableWhenDisabled={locked} disabled={off}
          aria-keyshortcuts="Control+O Meta+O" onClick={() => void send({ name: 'open_folder' })}>
          Open a profile folder
        </UiButton>
        <UiButton render={<Button icon="ccw" />} focusableWhenDisabled={locked} disabled={off}
          onClick={() => state && void openBackup(state.backups_dir)}>
          Open a backup
        </UiButton>
      </div>
      {state?.connect_hint && <Hint hint={state.connect_hint} />}
      {state && state.pad_copies.length > 0 && (
        <section className="empty-pads" aria-labelledby="empty-pads-title">
          <h3 id="empty-pads-title">Your pad copies</h3>
          <PadList state={state} locked={off} send={send} />
        </section>
      )}
      <UiButton render={<Button tier="quiet" />} focusableWhenDisabled={locked} disabled={off} onClick={() => openDialog('new_pad_copy')}>
        New pad copy...
      </UiButton>
    </section>
  );
}

/** The core's hint: its paragraphs, and its `* ` lines as a list. */
function Hint({ hint }: { hint: ConnectHint }) {
  const blocks = hint.text.split('\n\n');
  const tips = blocks.filter((block) => block.startsWith('* ')).map((block) => block.slice(2));
  const paragraphs = blocks.filter((block) => !block.startsWith('* '));
  return (
    <div className="empty-hint" role="note" aria-label={hint.title}>
      <b>{hint.title}</b>
      {paragraphs.map((text) => <p key={text}>{text}</p>)}
      {tips.length > 0 && <ul>{tips.map((tip) => <li key={tip}>{tip}</li>)}</ul>}
    </div>
  );
}
