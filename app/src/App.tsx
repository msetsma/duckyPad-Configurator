import type { EditorView } from '@codemirror/view';
import { Tabs } from '@ui-sdk/react/tabs';
import { useEffect, useRef, useState, useSyncExternalStore, type CSSProperties } from 'react';
import type { ActionKind } from './builder/actions';
import { Button } from './Button';
import { CoreClient, type UiError } from './core/client';
import type { Command, Reply, ScriptTab, State } from './generated/core-protocol';
import { CommandPalette, usePalette } from './CommandPalette';
import { pageCommands, profileCommands, type CommandContext } from './commands';
import { PageDialogs, useMenuDialogs } from './PageDialogs';
import { DeployDialog } from './DeployDialog';
import { DevicePicker } from './DevicePicker';
import { QuestionDialog } from './QuestionDialog';
import { useShortcuts } from './shortcuts';
import { useBackupKeep } from './backupKeep';
import { useLibraryRoot } from './libraryRoot';
import { useDeployPreview, useSavePreview } from './savePreview';
import { useModuleStrip } from './moduleStrip';
import { useKeyIndex } from './keyIndex';
import { useZoom } from './zoom';
import { mayReplaceScript } from './editor/ScriptEditor';
import { TextSender } from './editor/textSender';
import { useProfileDialog } from './ProfileActions';
import { StatusBar } from './StatusBar';
import { BuilderDialog, SnippetsDialog } from './shell/BuilderDialog';
import { DeviceRoom } from './shell/DeviceRoom';
import { EditRoom } from './shell/EditRoom';
import type { CursorRequest, EditorEnv } from './shell/editorEnv';
import { MAX_GROUPS } from './shell/editorGroups';
import { usePanes } from './shell/panes';
import { useHistoryKeys } from './history';
import { Rail, type Room } from './shell/Rail';
import { SettingsRoom } from './shell/SettingsRoom';
import { useEditorGroups } from './shell/useEditorGroups';
import { WorkspaceMenu } from './shell/WorkspaceMenu';
import { LayoutMenu } from './shell/LayoutMenu';
import { useTheme, type Look } from './theme';
import type { Transport } from './transport';

/** Window title (feature A1). */
export const TITLE = `duckyPad Configurator v${__APP_VERSION__}`;

export function App({ transport }: { transport: Transport }) {
  const [core, setCore] = useState<{ client: CoreClient; text: TextSender } | null>(null);
  const look = useTheme(transport);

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

  return core ? <Frame client={core.client} text={core.text} look={look} transport={transport} /> : null;
}

interface FrameProps {
  client: CoreClient;
  text: TextSender;
  look: Look;
  transport: Transport;
}

/**
 * The last script the page saw for each key's side, by profile name, slot and side. The core sends only the selected
 * key's script (`State.key_editor`), so a group that is not focused, and a cap's reading, show what was seen last.
 */
function useScriptCache(state: State | null) {
  const cache = useRef(new Map<string, string>());
  const loads = useRef<number | null>(null);
  if (state && state.loads !== loads.current) {
    loads.current = state.loads;
    cache.current = new Map();
  }
  const id = (profile: string, slot: number, side: ScriptTab) => `${profile}\u0000${slot}\u0000${side}`;
  const editor = state?.key_editor;
  if (state?.profile && editor) {
    if (editor.exists) cache.current.set(id(state.profile.name, editor.slot, state.tab), editor.script);
    else for (const side of ['press', 'release'] as const) cache.current.delete(id(state.profile.name, editor.slot, side));
  }
  return (profile: string, slot: number, side: ScriptTab) => cache.current.get(id(profile, slot, side));
}

/**
 * The shell (F24 B2, direction D): the rooms rail beside the room, and the status bar under it. The Edit room is the
 * navigator (the user header, the profile list over the pad) beside the editor area, which owns the screen; the Device
 * and Settings rooms take the whole width. The splitters' sizes are kept between visits.
 */
function Frame({ client, text, look, transport }: FrameProps) {
  const view = useSyncExternalStore(client.subscribe, client.getView);
  const state = view.phase === 'ready' ? view.state : null;
  const busy = !!state?.operation;
  const [awaitingReply, setAwaitingReply] = useState(false);
  const [scriptGeneration, setScriptGeneration] = useState(0);
  const [room, setRoom] = useState<Room>('edit');
  const [builder, setBuilder] = useState<{ kind?: ActionKind } | null>(null);
  const [snippets, setSnippets] = useState(false);
  const locked = busy || awaitingReply;
  text.busy = busy;
  const scriptBox = useRef<EditorView | null>(null);
  const cursor = useRef<CursorRequest | null>(null);

  // The editors' pending text goes first, so a command never acts on a selection the text was not typed for.
  // The reply is the last command's, or null when the page was locked (the dialogs read it).
  function send(command: Command | readonly Command[]): Promise<Reply | null> {
    // dpc-6ub: a click before the last command's reply is lost, which a long script check can delay.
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
  useHistoryKeys(state?.editable ? state.history : null, !locked, (command) => void send(command));
  const zoom = useZoom(transport, state?.settings.ui_scale ?? null);
  const backupKeep = useBackupKeep(client, state);
  const libraryRoot = useLibraryRoot(client, state);
  const savePreview = useSavePreview(client, state);
  const deployPreview = useDeployPreview(client, state);
  const modules = useModuleStrip();
  const menu = useMenuDialogs(state);
  const profileDialog = useProfileDialog(state);
  const panes = usePanes();
  const editor = useEditorGroups(state, (commands) => void send(commands));
  const cached = useScriptCache(state);
  const keys = useKeyIndex(state);
  const chooseFolder = (title: string, directory?: string) => client.choosePath('askdirectory', title, directory);
  const latest = () => client.getView().state;
  const context: CommandContext | null = state && { state, locked, asking: !!view.question, send,
    latest, openDialog: menu.setDialog, openProfileDialog: profileDialog.open,
    openSnippets: () => setSnippets(true), openBuilder: (kind) => { setRoom('edit'); setBuilder({ kind }); },
    openRoom: setRoom, keywords: view.hello?.keywords ?? null, expectFetch: menu.fetchResult.expect, zoom, modules, libraryRoot,
    chooseFolder, editor: { openHeader: editor.openHeader, split: editor.split, canSplit: editor.groups.list.length < MAX_GROUPS,
      moveActive: editor.moveActive, canMove: editor.groups.list.length > 1,
      toggleProblems: () => panes.toggleProblems(), toggleNav: () => panes.toggleNav(), resetPanes: () => panes.reset() } };
  const commands = context ? pageCommands(context) : [];
  const [palette, setPalette] = usePalette(!!state && !busy && !view.question, !awaitingReply);
  const env: EditorEnv | null = state && { state, keywords: view.hello?.keywords ?? null, busy, pending: awaitingReply,
    generation: scriptGeneration, text, send, run, commands, keys, cached, scriptBox, cursor,
    openBuilder: () => setBuilder({}), openSnippets: () => setSnippets(true) };
  const settings = { look, zoom, backupKeep, savePreview, deployPreview, panes, modules, commands };
  const { sizes } = panes;

  let content;
  if (room === 'device') {
    content = <DeviceRoom state={state} busy={busy} pending={awaitingReply} commands={commands} send={send}
      chooseFolder={chooseFolder} libraryFolder={libraryRoot.value} />;
  } else if (room === 'settings') {
    content = <SettingsRoom {...settings} />;
  } else {
    content = <EditRoom state={state} env={env} busy={busy} pending={awaitingReply} asking={!!view.question}
      commands={commands} profileCommands={!sizes.navHidden && context ? profileCommands(context) : null}
      profileDialogs={profileDialog} editor={editor} panes={panes} modules={modules} send={send}
      chooseFolder={chooseFolder} latest={latest} openDialog={menu.setDialog} />;
  }

  return (
    <div className="app">
      <Tabs className="work" inert={busy} loop={false} orientation="vertical" value={state?.selected_profile?.toString() ?? null}
        onValueChange={(index) => { if (index !== null) send({ name: 'select_profile', index: Number(index) }); }}>
        <div className={room !== 'edit' ? 'body room-full' : sizes.navHidden ? 'body nav-hidden' : 'body'}
          style={{ '--nav': `${sizes.nav}px`, '--list': `${sizes.list}px` } as CSSProperties}>
          <Rail room={room} onRoom={setRoom} layout={<LayoutMenu panes={panes} onEdit={() => setRoom('edit')} />} news={new Set<Room>([
            ...(state?.fw_update.update_available ? ['device' as const] : []),
            ...(state?.app_update?.update_available ? ['settings' as const] : []),
          ])} />
          {content}
        </div>
        {busy && <div className="lock" data-testid="busy-overlay" />}
      </Tabs>

      <StatusBar view={view} state={state} busy={busy} pending={awaitingReply} send={send}
        workspace={state && state.connection !== 'none' && <WorkspaceMenu state={state} commands={commands} compact />}
        onProblems={() => { setRoom('edit'); panes.toggleProblems(true); }} onGit={() => setRoom('device')} />

      {state && (
        <PageDialogs state={state} disabled={locked} blocked={busy || !!view.question} menu={menu} send={send}
          chooseFolder={chooseFolder} installUpdate={(tag) => transport.installAppUpdate(tag)} />
      )}
      {builder && env && <BuilderDialog env={env} start={builder.kind} onClose={() => setBuilder(null)} />}
      {snippets && env && <SnippetsDialog env={env} onClose={() => setSnippets(false)} />}
      {palette && state &&
        <CommandPalette state={state} locked={locked} commands={commands} keys={keys} send={send}
          onPick={(key) => { setRoom('edit'); if (key) cursor.current = { at: 'end', after: scriptGeneration }; }} onClose={() => setPalette(false)} />}

      <DeployDialog view={view} />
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
