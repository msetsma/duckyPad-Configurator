import {
  AlertDialog,
  AlertDialogBackdrop,
  AlertDialogClose,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogTitle,
} from '@ui-sdk/react/alert-dialog';
import { Button as UiButton } from '@ui-sdk/react/button';
import { Tabs, TabsList, TabsPanel, TabsTab } from '@ui-sdk/react/tabs';
import { useEffect, useState, useSyncExternalStore } from 'react';
import { Button } from './Button';
import { CoreClient, type UiError } from './core/client';
import type { Command, Question, Reply } from './generated/core-protocol';
import { MoreMenu } from './MoreMenu';
import { ProfileGrid } from './ProfileGrid';
import { ProfileSettings } from './ProfileSettings';
import { ProfileActions } from './ProfileActions';
import { SaveButton } from './SaveButton';
import { ConnectButton, FirmwareLabel, FirmwareUpdateButtons } from './DeviceControls';
import { DevicePicker } from './DevicePicker';
import { useProfileReorder } from './profileReorder';
import { KeySettings } from './KeySettings';
import { onUndoKey } from './keyUndo';
import { useShortcuts } from './shortcuts';
import { useBackupKeep } from './backupKeep';
import { SettingsDialog } from './SettingsDialog';
import { useZoom } from './zoom';
import { HeaderEditor } from './editor/HeaderEditor';
import { ScriptEditor } from './editor/ScriptEditor';
import { TextSender } from './editor/textSender';
import { statusLine } from './status';
import { useTheme, type ThemeChoice } from './theme';
import type { Transport } from './transport';

/** Window title (feature A1). */
export const TITLE = `duckyPad Configurator v${__APP_VERSION__}`;

export function App({ transport }: { transport: Transport }) {
  const [core, setCore] = useState<{ client: CoreClient; text: TextSender } | null>(null);
  const [theme, setTheme] = useTheme(transport);

  useEffect(() => {
    // The core's flush request takes the text the editors still hold (core-protocol.md, rule 6).
    const next = new CoreClient(transport, () => text.pending.forFlush());
    const text = new TextSender(next);
    setCore({ client: next, text });
    void next.start();
    return () => {
      text.dispose();
      next.dispose();
    };
  }, [transport]);

  useEffect(() => {
    transport.setWindowTitle(TITLE).catch(() => {});
  }, [transport]);

  return core ? <Frame client={core.client} text={core.text} theme={theme} onTheme={setTheme} transport={transport} /> : null;
}

interface FrameProps {
  client: CoreClient;
  text: TextSender;
  theme: ThemeChoice;
  onTheme: (choice: ThemeChoice) => void;
  transport: Transport;
}

/** Layout B: top bar, the pad on a canvas, and a bottom bar with the status and Connect and Save. */
function Frame({ client, text, theme, onTheme, transport }: FrameProps) {
  const view = useSyncExternalStore(client.subscribe, client.getView);
  const state = view.phase === 'ready' ? view.state : null;
  const busy = !!state?.operation;
  const [awaitingReply, setAwaitingReply] = useState(false);
  const [commandCount, setCommandCount] = useState(0);
  const locked = busy || awaitingReply;
  text.busy = busy;
  const textIdle = useSyncExternalStore(text.pending.subscribe, text.pending.idle);

  // The editors' pending text goes first, so a command never acts on a selection the text was not typed for.
  // The reply is the last command's, or null when the page was locked (MoreMenu reads it).
  function send(command: Command | readonly Command[]): Promise<Reply | null> {
    if (locked) return Promise.resolve(null);
    return run(Array.isArray(command) ? command : [command]);
  }

  function run(commands: readonly Command[]): Promise<Reply | null> {
    setAwaitingReply(true);
    return text.run(commands).finally(() => {
      setAwaitingReply(false);
      setCommandCount((n) => n + 1);
    });
  }

  useShortcuts(state, !locked, send);
  const zoom = useZoom(transport, state?.settings.ui_scale ?? null);
  const backupKeep = useBackupKeep(client, state);
  const status = statusLine(view);
  const reorder = useProfileReorder({ count: state?.profile_names.length ?? 0, selected: state?.selected_profile ?? null,
    disabled: locked || !state?.editable, send });

  return (
    <div className="app">
      <Tabs className="work" inert={busy} loop={false} value={state?.selected_profile?.toString() ?? null}
        onValueChange={(index) => { if (index !== null) send({ name: 'select_profile', index: Number(index) }); }}>
        <header className="topbar">
          <div className="brand">
            duckyPad Configurator<small>v{__APP_VERSION__}</small>
          </div>
          <TabsList className="profiles" aria-label="Profiles" onKeyDown={(event) => {
            if (reorder.onListKeyDown(event)) return;
            if (!['ArrowUp', 'ArrowDown', 'PageUp', 'PageDown'].includes(event.key)) return;
            const tabs = [...event.currentTarget.querySelectorAll<HTMLButtonElement>('[role=tab]')];
            const current = tabs.findIndex((tab) => tab === event.target);
            if (current < 0) return;
            event.preventDefault();
            const step = event.key.endsWith('Up') ? -1 : 1;
            const next = tabs[current + step];
            next?.focus();
            next?.click();
          }}>
            {state?.profile_names.map((name, index) => (
              <TabsTab key={index} disabled={awaitingReply || !state.editable} className="profile-tab" value={String(index)} {...reorder.tabProps(index)}>{name}</TabsTab>
            ))}
          </TabsList>
          {state?.editable && !busy && !view.question && (
            <ProfileActions key={JSON.stringify([state.root_path, state.selected_profile, state.profile?.name])}
              state={state} disabled={awaitingReply} send={send} />
          )}
          {state && (
            <MoreMenu state={state} disabled={locked} blocked={busy || !!view.question} send={send}
              chooseFolder={(title) => client.choosePath('askdirectory', title)} latest={() => client.getView().state} />
          )}
          {state && <HeaderEditor state={state} busy={busy} pending={awaitingReply} stale={!textIdle} onText={text.put} run={run} />}
          <label className="theme-pick">
            Theme
            <select value={theme} onChange={(e) => onTheme(e.target.value as ThemeChoice)}>
              <option value="system">System</option>
              <option value="light">Light</option>
              <option value="dark">Dark</option>
            </select>
          </label>
          <SettingsDialog zoom={zoom} backupKeep={backupKeep} />
        </header>
        <main className="stage">
          <section className="canvas">
            {state && state.connection !== 'none' ? (
              state.profile && state.selected_profile !== null ? (
                <TabsPanel key={state.selected_profile} value={String(state.selected_profile)} className="profile-panel"
                  onKeyDown={(event) => onUndoKey(event, state.key_undo, !locked && state.editable, send)}>
                  <ProfileGrid state={state} profile={state.profile} disabled={locked || !state.editable} send={send} />
                  <ProfileSettings profile={state.profile} model={state.device_model}
                    disabled={busy || !state.editable} pending={awaitingReply} send={send} />
                  {state.key_editor && (
                    <KeySettings profileIndex={state.selected_profile} profile={state.profile} editor={state.key_editor}
                      limit={state.key_name_limit} disabled={busy || !state.editable} pending={awaitingReply}
                      stale={!textIdle} send={send} onText={text.put} sendNow={() => { if (!busy) void text.run([]); }} />
                  )}
                  {state.key_editor?.exists && (
                    <ScriptEditor state={state} keyEditor={state.key_editor} readOnly={busy || !state.editable}
                      pending={awaitingReply} stale={!textIdle} generation={commandCount} onText={text.put} send={send}
                      heldText={(target) => { const held = text.pending.peek(target); return held && 'text' in held ? held.text : undefined; }} />
                  )}
                </TabsPanel>
              ) : <p className="loaded">{state.profile_names.length ? 'Select a profile to view its keys.' : 'No profiles in this folder.'}</p>
            ) : (
              <div className="empty-card">
                <b>No duckyPad loaded</b>
                <p>Connect a duckyPad, or open a backup or profile folder, to view its keys.</p>
              </div>
            )}
          </section>
        </main>
        {busy && <div className="lock" data-testid="busy-overlay" />}
      </Tabs>

      <footer className="bottombar">
        <div className="status-row" role="status" aria-live="polite" data-testid="status">
          <span className={`dot ${status.tone}`} />
          <div>
            <div className="status-title">{status.title}</div>
            {status.sub && <div className="sub">{status.sub}</div>}
            {status.note && <div className="note">{status.note}</div>}
            <FirmwareLabel state={state} busy={busy} pending={awaitingReply} send={send} />
            <FirmwareUpdateButtons state={state} busy={busy} pending={awaitingReply} send={send} />
          </div>
        </div>
        <div className="actions">
          <UiButton render={<Button icon="folder" />} focusableWhenDisabled={awaitingReply} disabled={!state || locked}
            onClick={() => send({ name: 'open_folder' })} aria-keyshortcuts="Control+O Meta+O" title="Open folder (Ctrl+O)">
            Open folder
          </UiButton>
          <ConnectButton state={state} busy={busy} pending={awaitingReply} send={send} />
          <SaveButton state={state} busy={busy} pending={awaitingReply} send={send} />
        </div>
      </footer>

      {view.question?.kind === 'pick_device' &&
        <DevicePicker key={view.question.id} question={view.question} onAnswer={(row) => client.answer(view.question!.id, row)} />}
      {view.question && !['askdirectory', 'askopenfilename', 'pick_device'].includes(view.question.kind) &&
        <QuestionDialog key={view.question.id} question={view.question} onAnswer={(value) => client.answer(view.question!.id, value)} />}
      <ErrorList errors={view.errors} onDismiss={(id) => client.dismissError(id)} />
    </div>
  );
}

type AnswerValue = boolean | number | string | null;

function QuestionDialog({ question, onAnswer }: { question: Question; onAnswer: (value: AnswerValue) => void }) {
  const buttons = (pairs: [string, AnswerValue][]) =>
    pairs.map(([label, value]) => (
      <AlertDialogClose key={label} render={<Button />} onClick={() => onAnswer(value)}>
        {label}
      </AlertDialogClose>
    ));
  let actions;
  switch (question.kind) {
    case 'askyesno':
      actions = buttons([['Yes', true], ['No', false]]);
      break;
    case 'askyesno_warning':
      actions = buttons([['No', false], ['Yes', true]]);
      break;
    case 'askokcancel':
      actions = buttons([['Cancel', false], ['OK', true]]);
      break;
    default:
      actions = buttons([['OK', null]]);
  }
  // Not dismissible: Escape has no safe answer, since No goes on writing for some questions (D17).
  // Errors stay usable so a failure during the question can still be read and dismissed.
  return (
    <AlertDialog open dismissible={false} persistentElements={['.errors']}>
      <AlertDialogBackdrop className="question-backdrop" />
      <AlertDialogContent className="question" data-kind={question.kind}>
        <AlertDialogTitle>{question.title ?? 'Question'}</AlertDialogTitle>
        {question.message && <AlertDialogDescription>{question.message}</AlertDialogDescription>}
        <div className="question-actions">{actions}</div>
      </AlertDialogContent>
    </AlertDialog>
  );
}

/** Core and shell errors (feature A17), kept until dismissed. They sit above the busy overlay. */
function ErrorList({ errors, onDismiss }: { errors: UiError[]; onDismiss: (id: number) => void }) {
  if (errors.length === 0) return null;
  return (
    <div className="errors" aria-label="Errors">
      {errors.map((e) => (
        <div className="error-card" role="alert" key={e.id}>
          <div className="error-head">
            <b>{e.title}</b>
            <Button tier="quiet" icon="x" onClick={() => onDismiss(e.id)} aria-label={`Dismiss: ${e.title}`}>
              Dismiss
            </Button>
          </div>
          {e.detail && <pre>{e.detail}</pre>}
        </div>
      ))}
    </div>
  );
}
