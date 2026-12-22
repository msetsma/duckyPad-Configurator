import type { ReactNode } from 'react';
import { Button as UiButton } from '@ui-sdk/react/button';
import { Button } from './Button';
import type { CoreView } from './core/client';
import { ConnectButton, FirmwareLabel } from './DeviceControls';
import type { Command, Reply, State } from './generated/core-protocol';
import { GitStatusButton } from './GitCard';
import { REDO, UNDO, redoLabel, undoLabel } from './history';
import { Icon } from './icons';
import { longNameKeys } from './keyName';
import { DeployButton, SaveButton } from './SaveButton';
import { problemCount } from './shell/ProblemsPanel';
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
  /** Opens the Problems panel (a click on the counts, as VS Code's status bar). */
  onProblems: () => void;
  /** Opens the Device room, where the Git card is. */
  onGit: () => void;
  /** Owner round 2, item 52: the menu that leaves what is open for another folder, pad copy or duckyPad. */
  workspace?: ReactNode;
}

/** VS Code's error and warning counts: the scripts with problems, and the names a turned pad may cut. */
function ProblemCounts({ state, onProblems }: { state: State; onProblems: () => void }) {
  const errors = problemCount(state);
  const warnings = longNameKeys(state).length;
  const title = `${errors} ${errors === 1 ? 'error' : 'errors'}, ${warnings} ${warnings === 1 ? 'warning' : 'warnings'}: show Problems (Ctrl+Shift+M)`;
  return (
    <button type="button" className="status-item problem-counts" title={title} aria-label={title} onClick={onProblems}>
      <span className={errors ? 'count err' : 'count'}><Icon name="error" />{errors}</span>
      <span className={warnings ? 'count warn' : 'count'}><Icon name="warning" />{warnings}</span>
    </button>
  );
}

/** Undo and Redo as buttons (owner round 2, items 20 and 35): the core's last edit, named in the tooltip. */
function HistoryButtons({ state, locked, send }: { state: State; locked: boolean; send: StatusBarProps['send'] }) {
  const { history } = state;
  return (
    <span className="history-buttons" role="group" aria-label="Undo and redo">
      <Button tier="quiet" className="icon-only small" disabled={locked || !history.undo} aria-label={undoLabel(history)}
        aria-keyshortcuts="Control+Z Meta+Z" title={`${undoLabel(history)} (Ctrl+Z)`} onClick={() => void send(UNDO)}>
        <Icon name="undo" /></Button>
      <Button tier="quiet" className="icon-only small" disabled={locked || !history.redo} aria-label={redoLabel(history)}
        aria-keyshortcuts="Control+Shift+Z Meta+Shift+Z" title={`${redoLabel(history)} (Ctrl+Shift+Z)`} onClick={() => void send(REDO)}>
        <Icon name="redo" /></Button>
    </span>
  );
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
 * The bar under the rooms, one row of fixed height (edge-case decision 12): the status with the model, the drive and
 * the firmware, then Open folder, Connect, what is unsaved and Save, the only Save. F24 B3 moved the firmware update
 * to the Device room.
 * F8 §7: with a pad copy open the status names the copy and whether its duckyPad is connected, then "N unsaved",
 * the Deploy line, Save and Deploy, in that order. Never locked,
 * so the status stays readable during an operation. A Save shows its steps while it runs and what it changed after
 * (F18 R9).
 */
export function StatusBar({ view, state, busy, pending, send, onProblems, onGit, workspace }: StatusBarProps) {
  const status = statusLine(view);
  const result = saveResultText(view);
  const saving = SAVING.has(state?.operation ?? '') ? view.saveStep : null;
  return (
    <footer className="statusbar">
      {workspace}
      {state?.editable && <ProblemCounts state={state} onProblems={onProblems} />}
      {state?.git?.repo && <GitStatusButton git={state.git} onOpen={onGit} />}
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
      <div className="actions">
        {state?.editable && <HistoryButtons state={state} locked={busy || pending} send={send} />}
        <UiButton render={<Button tier="quiet" icon="folder" />} focusableWhenDisabled={pending} disabled={!state || busy || pending}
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
