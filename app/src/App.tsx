import { Tabs } from '@ui-sdk/react/tabs';
import { useEffect, useState, useSyncExternalStore } from 'react';
import { Button } from './Button';
import { CoreClient, type UiError } from './core/client';
import type { Command, Reply } from './generated/core-protocol';
import { CommandPalette, usePalette } from './CommandPalette';
import { pageCommands, profileCommands, type CommandContext } from './commands';
import { MoreMenu, useMenuDialogs } from './MoreMenu';
import { DevicePicker } from './DevicePicker';
import { EmptyState } from './EmptyState';
import { QuestionDialog } from './QuestionDialog';
import { useShortcuts } from './shortcuts';
import { useBackupKeep } from './backupKeep';
import { useLibraryRoot } from './libraryRoot';
import { useDeployPreview, useSavePreview } from './savePreview';
import { useKeyIndex } from './keyIndex';
import { useZoom } from './zoom';
import { HeaderEditor } from './editor/HeaderEditor';
import { mayReplaceScript } from './editor/ScriptEditor';
import { TextSender } from './editor/textSender';
import { Inspector, useInspectorTab } from './Inspector';
import { PadStage } from './PadStage';
import { useProfileDialog } from './ProfileActions';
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
  const [scriptGeneration, setScriptGeneration] = useState(0);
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
      if (mayReplaceScript(commands)) setScriptGeneration((n) => n + 1);
    });
  }

  useShortcuts(state, !locked, send);
  const zoom = useZoom(transport, state?.settings.ui_scale ?? null);
  const backupKeep = useBackupKeep(client, state);
  const libraryRoot = useLibraryRoot(client, state);
  const savePreview = useSavePreview(client, state);
  const deployPreview = useDeployPreview(client, state);
  const menu = useMenuDialogs(state);
  const profileDialog = useProfileDialog(state);
  const tabs = useInspectorTab(state?.selected_key ?? null);
  const context: CommandContext | null = state && { state, locked, asking: !!view.question, send,
    latest: () => client.getView().state, openDialog: menu.setDialog, openProfileDialog: profileDialog.open,
    openSnippets: () => tabs.setTab('snippets'), expectFetch: menu.fetchResult.expect, zoom, libraryRoot,
    chooseFolder: (title) => client.choosePath('askdirectory', title) };
  const commands = context ? pageCommands(context) : [];
  const keys = useKeyIndex(state);
  const [palette, setPalette] = usePalette(!!state && !locked && !view.question);

  return (
    <div className="app">
      <Tabs className="work" inert={busy} loop={false} orientation="vertical" value={state?.selected_profile?.toString() ?? null}
        onValueChange={(index) => { if (index !== null) send({ name: 'select_profile', index: Number(index) }); }}>
        <TitleBar>
          {state && <HeaderEditor state={state} busy={busy} pending={awaitingReply} stale={!textIdle} onText={text.put} run={run} />}
          {state && (
            <MoreMenu state={state} disabled={locked} blocked={busy || !!view.question} commands={commands} menu={menu} send={send}
              chooseFolder={(title) => client.choosePath('askdirectory', title)}
              settings={{ theme, onTheme, zoom, backupKeep, savePreview, deployPreview, libraryRoot,
                chooseFolder: (title) => client.choosePath('askdirectory', title) }} installUpdate={(tag) => transport.installAppUpdate(tag)} />
          )}
        </TitleBar>
        <div className="workspace">
          <ProfileList state={state} busy={busy} pending={awaitingReply} asking={!!view.question} send={send}
            commands={context && profileCommands(context)} dialogs={profileDialog}
            chooseFolder={(title) => client.choosePath('askdirectory', title)} latest={() => client.getView().state} />
          <PadStage state={state} locked={locked} send={send} empty={
            <EmptyState state={state} locked={locked} send={send}
              chooseFolder={(title, directory) => client.choosePath('askdirectory', title, directory)} openDialog={menu.setDialog} />
          } />
          <Inspector tabs={tabs} state={state} keywords={view.hello?.keywords ?? null} busy={busy} pending={awaitingReply} stale={!textIdle} generation={scriptGeneration}
            text={text} send={send} />
        </div>
        {busy && <div className="lock" data-testid="busy-overlay" />}
      </Tabs>

      <StatusBar view={view} state={state} busy={busy} pending={awaitingReply} send={send} />

      {palette && state &&
        <CommandPalette state={state} locked={locked} commands={commands} keys={keys} send={send} onClose={() => setPalette(false)} />}

      {view.question?.kind === 'pick_device' &&
        <DevicePicker key={view.question.id} question={view.question} onAnswer={(row) => client.answer(view.question!.id, row)} />}
      {view.question && !['askdirectory', 'askopenfilename', 'pick_device'].includes(view.question.kind) &&
        <QuestionDialog key={view.question.id} question={view.question} onAnswer={(value) => client.answer(view.question!.id, value)} />}
      <ErrorList errors={view.errors} onDismiss={(id) => client.dismissError(id)} />
    </div>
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
