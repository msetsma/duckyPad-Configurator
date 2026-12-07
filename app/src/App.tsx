import {
  AlertDialog,
  AlertDialogBackdrop,
  AlertDialogClose,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogTitle,
} from '@ui-sdk/react/alert-dialog';
import { Button } from '@ui-sdk/react/button';
import { Tabs, TabsList, TabsPanel, TabsTab } from '@ui-sdk/react/tabs';
import { useEffect, useState, useSyncExternalStore } from 'react';
import { CoreClient, type UiError } from './core/client';
import type { Command, Question, Reply } from './generated/core-protocol';
import { MoreMenu } from './MoreMenu';
import { ProfileGrid } from './ProfileGrid';
import { ProfileSettings } from './ProfileSettings';
import { ProfileActions } from './ProfileActions';
import { useProfileReorder } from './profileReorder';
import { KeySettings } from './KeySettings';
import { PendingEdits } from './pendingEdits';
import { statusLine } from './status';
import { useTheme, type ThemeChoice } from './theme';
import type { Transport } from './transport';

/** Window title (feature A1). */
export const TITLE = `duckyPad Configurator v${__APP_VERSION__}`;

export function App({ transport }: { transport: Transport }) {
  const [client, setClient] = useState<CoreClient | null>(null);
  const [theme, setTheme] = useTheme(transport);
  const [pendingEdits] = useState(() => new PendingEdits());

  useEffect(() => {
    const next = new CoreClient(transport, pendingEdits.take);
    setClient(next);
    void next.start();
    return () => next.dispose();
  }, [transport, pendingEdits]);

  useEffect(() => {
    transport.setWindowTitle(TITLE).catch(() => {});
  }, [transport]);

  return client ? <Frame client={client} pendingEdits={pendingEdits} theme={theme} onTheme={setTheme} /> : null;
}

interface FrameProps {
  client: CoreClient;
  pendingEdits: PendingEdits;
  theme: ThemeChoice;
  onTheme: (choice: ThemeChoice) => void;
}

/** Layout B: top bar, the pad on a canvas, and a bottom bar with the status and Connect and Save. */
function Frame({ client, pendingEdits, theme, onTheme }: FrameProps) {
  const view = useSyncExternalStore(client.subscribe, client.getView);
  const state = view.phase === 'ready' ? view.state : null;
  const busy = !!state?.operation;
  const [awaitingReply, setAwaitingReply] = useState(false);
  const locked = busy || awaitingReply;

  /** The text edits the page still holds go first, so each lands on the selection it was typed for. */
  function sendHeldText(): void {
    for (const edit of pendingEdits.take()) void client.command(edit);
  }

  function send(command: Command): Promise<Reply | null> {
    if (locked) return Promise.resolve(null);
    sendHeldText();
    setAwaitingReply(true);
    return client.command(command).finally(() => setAwaitingReply(false));
  }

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
              <TabsTab key={index} disabled={awaitingReply} className="profile-tab" value={String(index)} {...reorder.tabProps(index)}>{name}</TabsTab>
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
          <label className="theme-pick">
            Theme
            <select value={theme} onChange={(e) => onTheme(e.target.value as ThemeChoice)}>
              <option value="system">System</option>
              <option value="light">Light</option>
              <option value="dark">Dark</option>
            </select>
          </label>
        </header>
        <main className="stage">
          <section className="canvas">
            {state && state.connection !== 'none' ? (
              state.profile && state.selected_profile !== null ? (
                <TabsPanel key={state.selected_profile} value={String(state.selected_profile)} className="profile-panel">
                  <ProfileGrid state={state} profile={state.profile} disabled={locked} send={send} />
                  <ProfileSettings profile={state.profile} model={state.device_model}
                    disabled={busy || !state.editable} pending={awaitingReply} send={send} />
                  {state.key_editor && (
                    <KeySettings profileIndex={state.selected_profile} profile={state.profile} editor={state.key_editor}
                      limit={state.key_name_limit} disabled={busy || !state.editable} pending={awaitingReply}
                      send={send} sendText={(edit) => client.command(edit, ['refused'])} pendingEdits={pendingEdits} />
                  )}
                </TabsPanel>
              ) : <p className="loaded">{state.profile_names.length ? 'Select a profile to view its keys.' : 'No profiles in this folder.'}</p>
            ) : (
              <div className="empty-card">
                <b>No duckyPad loaded</b>
                <p>Open a backup or profile folder to view its keys.</p>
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
          </div>
        </div>
        <div className="actions">
          <Button className="btn" focusableWhenDisabled={awaitingReply} disabled={!state || locked} onClick={() => send({ name: 'open_folder' })}>Open folder</Button>
          {/* Connect and Save come with slices 4.8 and 4.9; until then they stay off. */}
          <button className="btn" disabled>
            Connect
          </button>
          <div className="save-wrap">
            <button className="btn primary" disabled>
              {busy && state?.operation === 'save' ? 'Saving...' : 'Save'}
            </button>
            {state?.unsaved && !busy && <span className="unsaved">Unsaved</span>}
          </div>
        </div>
      </footer>

      {view.question && view.question.kind !== 'askdirectory' && view.question.kind !== 'askopenfilename' &&
        <QuestionDialog key={view.question.id} question={view.question} onAnswer={(value) => client.answer(view.question!.id, value)} />}
      <ErrorList errors={view.errors} onDismiss={(id) => client.dismissError(id)} />
    </div>
  );
}

type AnswerValue = boolean | number | string | null;

function QuestionDialog({ question, onAnswer }: { question: Question; onAnswer: (value: AnswerValue) => void }) {
  const buttons = (pairs: [string, AnswerValue][]) =>
    pairs.map(([label, value]) => (
      <AlertDialogClose key={label} className="btn" onClick={() => onAnswer(value)}>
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
    case 'pick_device':
      actions = buttons([...question.choices.map((row, i): [string, AnswerValue] => [row, i]), ['Cancel', -1]]);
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
            <button className="btn ghost" onClick={() => onDismiss(e.id)} aria-label={`Dismiss: ${e.title}`}>
              Dismiss
            </button>
          </div>
          {e.detail && <pre>{e.detail}</pre>}
        </div>
      ))}
    </div>
  );
}
