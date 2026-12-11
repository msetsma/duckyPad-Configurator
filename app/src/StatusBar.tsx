import { Button as UiButton } from '@ui-sdk/react/button';
import { Button } from './Button';
import type { CoreView } from './core/client';
import { ConnectButton, FirmwareLabel, FirmwareUpdateButtons } from './DeviceControls';
import type { Command, Reply, State } from './generated/core-protocol';
import { SaveButton } from './SaveButton';
import { statusLine } from './status';

interface StatusBarProps {
  view: CoreView;
  state: State | null;
  /** An operation runs (`State.operation`). */
  busy: boolean;
  /** The page waits for a command's reply. */
  pending: boolean;
  send: (command: Command) => Promise<Reply | null>;
}

/**
 * The bar under the workspace, one row of fixed height (edge-case decision 12): the status with the model, the drive and
 * the firmware, then the firmware update, Open folder, Connect and Save, the only Save. Never locked, so the status stays
 * readable during an operation.
 */
export function StatusBar({ view, state, busy, pending, send }: StatusBarProps) {
  const status = statusLine(view);
  return (
    <footer className="statusbar">
      <div className="status-row" role="status" aria-live="polite" data-testid="status">
        <span className={`dot ${status.tone}`} />
        <div className="status-text">
          <div className="status-line">
            <span className="status-title">{status.title}</span>
            <FirmwareLabel state={state} busy={busy} pending={pending} send={send} />
          </div>
          {(status.note || status.sub) && (
            <div className="status-line">
              {status.note && <span className="note">{status.note}</span>}
              {status.sub && <span className="sub">{status.sub}</span>}
            </div>
          )}
        </div>
      </div>
      <FirmwareUpdateButtons state={state} busy={busy} pending={pending} send={send} />
      <div className="actions">
        <UiButton render={<Button icon="folder" />} focusableWhenDisabled={pending} disabled={!state || busy || pending}
          onClick={() => send({ name: 'open_folder' })} aria-keyshortcuts="Control+O Meta+O" title="Open folder (Ctrl+O)">
          Open folder
        </UiButton>
        <ConnectButton state={state} busy={busy} pending={pending} send={send} />
        <SaveButton state={state} busy={busy} pending={pending} send={send} />
      </div>
    </footer>
  );
}
