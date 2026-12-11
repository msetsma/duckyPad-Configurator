import {
  AlertDialog,
  AlertDialogBackdrop,
  AlertDialogClose,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogTitle,
} from '@ui-sdk/react/alert-dialog';
import { Tabs } from '@ui-sdk/react/tabs';
import { useEffect, useState, useSyncExternalStore } from 'react';
import { Button } from './Button';
import { CoreClient, type UiError } from './core/client';
import type { Command, Question, Reply } from './generated/core-protocol';
import { MoreMenu } from './MoreMenu';
import { DevicePicker } from './DevicePicker';
import { useShortcuts } from './shortcuts';
import { useBackupKeep } from './backupKeep';
import { useZoom } from './zoom';
import { HeaderEditor } from './editor/HeaderEditor';
import { TextSender } from './editor/textSender';
import { Inspector } from './Inspector';
import { PadStage } from './PadStage';
import { ProfileList } from './ProfileList';
import { StatusBar } from './StatusBar';
import { TitleBar } from './TitleBar';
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

/**
 * The shell of direction D (F18 R3): a title bar over the workspace (profile list, pad stage, inspector), and the status
 * bar under it. Every region has a fixed place, so the pad stays where it is while the user edits it.
 */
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

  return (
    <div className="app">
      <Tabs className="work" inert={busy} loop={false} value={state?.selected_profile?.toString() ?? null}
        onValueChange={(index) => { if (index !== null) send({ name: 'select_profile', index: Number(index) }); }}>
        <TitleBar>
          {state && <HeaderEditor state={state} busy={busy} pending={awaitingReply} stale={!textIdle} onText={text.put} run={run} />}
          {state && (
            <MoreMenu state={state} disabled={locked} blocked={busy || !!view.question} send={send}
              chooseFolder={(title) => client.choosePath('askdirectory', title)} latest={() => client.getView().state}
              settings={{ theme, onTheme, zoom, backupKeep }} installUpdate={(tag) => transport.installAppUpdate(tag)} />
          )}
        </TitleBar>
        <div className="workspace">
          <ProfileList state={state} busy={busy} pending={awaitingReply} asking={!!view.question} send={send} />
          <PadStage state={state} locked={locked} send={send} />
          <Inspector state={state} busy={busy} pending={awaitingReply} stale={!textIdle} generation={commandCount}
            text={text} send={send} />
        </div>
        {busy && <div className="lock" data-testid="busy-overlay" />}
      </Tabs>

      <StatusBar view={view} state={state} busy={busy} pending={awaitingReply} send={send} />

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
