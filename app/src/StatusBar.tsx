import { Button as UiButton } from '@ui-sdk/react/button';
import { Button } from './Button';
import type { CoreView } from './core/client';
import { ConnectButton, FirmwareLabel, FirmwareUpdateButtons } from './DeviceControls';
import type { Command, Reply, State } from './generated/core-protocol';
import { DeployButton, SaveButton } from './SaveButton';
import { SaveSteps } from './SaveSteps';
import { SAVING, deployLineText, saveResultText, statusLine } from './status';

interface StatusBarProps {
  view: CoreView;
  state: State | null;
  /** An operation runs (`State.operation`). */
  busy: boolean;
  /** The page waits for a command's reply. */
  pending: boolean;
  send: (command: Command) => Promise<Reply | null>;
}

/** "N unsaved" (F8 §7): marked profiles, removed ones and the header; "Unsaved" when only the core knows what. */
function UnsavedCount({ state }: { state: State }) {
  const count = state.marks.count;
  const where = state.pad_copy ? 'the pad copy' : 'the target';
  return (
    <span className="unsaved" title={`Changes not in ${where} yet. Save writes them.`}>
      <span className="dot" aria-hidden="true" />
      {count ? `${count} unsaved` : 'Unsaved'}
    </span>
  );
}

/**
 * The bar under the workspace, one row of fixed height (edge-case decision 12): the status with the model, the drive and
 * the firmware, then the firmware update, Open folder, Connect, what is unsaved and Save, the only Save.
 * F8 §7: with a pad copy open the status names the copy and whether its duckyPad is connected, then "N unsaved",
 * the Deploy line, Save and Deploy, in that order. Never locked,
 * so the status stays readable during an operation. A Save shows its steps while it runs and what it changed after
 * (F18 R9).
 */
export function StatusBar({ view, state, busy, pending, send }: StatusBarProps) {
  const status = statusLine(view);
  const result = saveResultText(view);
  const saving = SAVING.has(state?.operation ?? '') ? view.saveStep : null;
  return (
    <footer className="statusbar">
      <div className="status-row" role="status" aria-live="polite" data-testid="status">
        <span className={`dot ${status.tone}`} />
        <div className="status-text">
          <div className="status-line">
            <span className="status-title">{status.title}</span>
            {saving ? <SaveSteps step={saving} /> : <FirmwareLabel state={state} busy={busy} pending={pending} send={send} />}
          </div>
          {(status.note || result || status.sub) && (
            <div className="status-line">
              {status.note && <span className="note">{status.note}</span>}
              {result && <span className="result">{result}</span>}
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
        {state?.unsaved && !busy && <UnsavedCount state={state} />}
        {state?.deploy_line && !busy && (
          <span className="deploy-line" data-state={state.deploy_line.state} title="Whether the duckyPad has the saved copy">
            {deployLineText(state.deploy_line)}
          </span>
        )}
        <SaveButton state={state} busy={busy} pending={pending} send={send} />
        <DeployButton state={state} busy={busy} pending={pending} send={send} />
      </div>
    </footer>
  );
}
