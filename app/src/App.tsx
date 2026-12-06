import {
  AlertDialog,
  AlertDialogBackdrop,
  AlertDialogClose,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogTitle,
} from '@ui-sdk/react/alert-dialog';
import { Input } from '@ui-sdk/react/input';
import { useEffect, useState, useSyncExternalStore } from 'react';
import { CoreClient, type UiError } from './core/client';
import type { Question } from './generated/core-protocol';
import { statusLine } from './status';
import { useTheme, type ThemeChoice } from './theme';
import type { Transport } from './transport';

/** Window title (feature A1). */
export const TITLE = `duckyPad Configurator v${__APP_VERSION__}`;

export function App({ transport }: { transport: Transport }) {
  const [client, setClient] = useState<CoreClient | null>(null);
  const [theme, setTheme] = useTheme(transport);

  useEffect(() => {
    const next = new CoreClient(transport);
    setClient(next);
    void next.start();
    return () => next.dispose();
  }, [transport]);

  useEffect(() => {
    transport.setWindowTitle(TITLE).catch(() => {});
  }, [transport]);

  return client ? <Frame client={client} theme={theme} onTheme={setTheme} /> : null;
}

interface FrameProps {
  client: CoreClient;
  theme: ThemeChoice;
  onTheme: (choice: ThemeChoice) => void;
}

/** Layout B: top bar, the pad on a canvas, and a bottom bar with the status and Connect and Save. */
function Frame({ client, theme, onTheme }: FrameProps) {
  const view = useSyncExternalStore(client.subscribe, client.getView);
  const state = view.phase === 'ready' ? view.state : null;
  const busy = !!state?.operation;
  const status = statusLine(view);

  return (
    <div className="app">
      <div className="work" inert={busy}>
        <header className="topbar">
          <div className="brand">
            duckyPad Configurator<small>v{__APP_VERSION__}</small>
          </div>
          <nav className="profiles" aria-label="Profiles" />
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
              <p className="loaded">{state.profile_names.length} profiles loaded.</p>
            ) : (
              <div className="empty-card">
                <b>No duckyPad loaded</b>
                <p>Plug in your duckyPad and press Connect, or open a backup or profile folder to edit it offline.</p>
              </div>
            )}
          </section>
        </main>
        {busy && <div className="lock" data-testid="busy-overlay" />}
      </div>

      <footer className="bottombar">
        <div className="status-row" role="status" aria-live="polite" data-testid="status">
          <span className={`dot ${status.tone}`} />
          <div>
            <div className="status-title">{status.title}</div>
            {status.sub && <div className="sub">{status.sub}</div>}
          </div>
        </div>
        <div className="actions">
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

      {view.question && <QuestionDialog key={view.question.id} question={view.question} onAnswer={(value) => client.answer(view.question!.id, value)} />}
      <ErrorList errors={view.errors} onDismiss={(id) => client.dismissError(id)} />
    </div>
  );
}

type AnswerValue = boolean | number | string | null;

/**
 * A plain dialog for the core's questions, so every question gets its answer (client rule 6).
 * Slice 4.2 replaces it with the designed dialogs and native file pickers.
 */
function QuestionDialog({ question, onAnswer }: { question: Question; onAnswer: (value: AnswerValue) => void }) {
  const [path, setPath] = useState('');
  const buttons = (pairs: [string, AnswerValue][]) =>
    pairs.map(([label, value]) => (
      <AlertDialogClose key={label} className="btn" onClick={() => onAnswer(value)}>
        {label}
      </AlertDialogClose>
    ));
  let actions;
  switch (question.kind) {
    case 'askyesno':
    case 'askyesno_warning':
      actions = buttons([['Yes', true], ['No', false]]);
      break;
    case 'askokcancel':
      actions = buttons([['OK', true], ['Cancel', false]]);
      break;
    case 'askdirectory':
    case 'askopenfilename':
      actions = (
        <>
          <Input aria-label="Path" value={path} onValueChange={setPath} />
          {buttons([['OK', path], ['Cancel', '']])}
        </>
      );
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
      <AlertDialogContent className="question">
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
