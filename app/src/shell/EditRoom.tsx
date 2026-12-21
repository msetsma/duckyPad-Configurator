// F24 B2 (direction D): the Edit room. The navigator (the workspace menu, the user header card, the profile list over
// the pad) beside the editor area, which owns the screen.
import type { MenuDialog, PageCommand, ProfileCommands } from '../commands';
import { EmptyState } from '../EmptyState';
import type { Command, Reply, State } from '../generated/core-protocol';
import type { ModuleStrip } from '../moduleStrip';
import { PadStage } from '../PadStage';
import type { ProfileDialogs } from '../ProfileActions';
import { ProfileList } from '../ProfileList';
import { EditorArea } from './EditorArea';
import type { EditorEnv } from './editorEnv';
import { HeaderCard } from './HeaderCard';
import { PANE_LIMITS, type Panes } from './panes';
import { Splitter } from './Splitter';
import type { EditorGroups } from './useEditorGroups';
import { WorkspaceMenu } from './WorkspaceMenu';

/** The first line of a script that does something, as a cap's reading of its key (J10). */
export function scriptHint(script: string | undefined): string | undefined {
  const line = script?.split('\n').map((text) => text.trim()).find((text) => text && !/^(REM|\/\/)\b/.test(text));
  return line && (line.length > 18 ? `${line.slice(0, 17)}…` : line);
}

export interface EditRoomProps {
  state: State | null;
  env: EditorEnv | null;
  busy: boolean;
  pending: boolean;
  asking: boolean;
  commands: readonly PageCommand[];
  profileCommands: ProfileCommands | null;
  profileDialogs: ProfileDialogs;
  editor: EditorGroups;
  panes: Panes;
  modules: ModuleStrip;
  send: (command: Command | readonly Command[]) => Promise<Reply | null>;
  chooseFolder: (title: string, directory?: string) => Promise<string | null>;
  latest: () => State | null;
  openDialog: (dialog: MenuDialog) => void;
}

export function EditRoom({
  state, env, busy, pending, asking, commands, profileCommands, profileDialogs, editor, panes, modules, send,
  chooseFolder, latest, openDialog,
}: EditRoomProps) {
  const locked = busy || pending;
  const loaded = !!state && state.connection !== 'none';
  const focused = editor.groups.list[editor.groups.focus];
  const headerOpen = focused?.tabs[focused.active]?.kind === 'header';
  const { sizes } = panes;
  const shownProfile = state?.profile?.name;

  return (
    <>
      {!sizes.navHidden && (
        <>
          <aside className="nav" aria-label="Navigator">
            {loaded && <WorkspaceMenu state={state} commands={commands} />}
            {loaded && <HeaderCard state={state} open={headerOpen} disabled={locked || !state.editable} onOpen={editor.openHeader} />}
            <div className="list">
              <ProfileList state={state} busy={busy} pending={pending} asking={asking} send={send}
                commands={profileCommands} dialogs={profileDialogs} chooseFolder={chooseFolder} latest={latest} />
            </div>
            <Splitter orientation="h" label="Profile list size" value={sizes.list} min={PANE_LIMITS.list[0]} max={PANE_LIMITS.list[1]}
              onResize={(value) => panes.resize('list', value)} onReset={() => panes.reset('list')} />
            <PadStage state={state} locked={locked} send={send}
              empty={<p className="loaded">Connect a duckyPad or open a folder to see its keys.</p>}
              options={{
                hint: (slot) => (shownProfile && env ? scriptHint(env.cached(shownProfile, slot, 'press')) : undefined),
                onPointerPick: () => { if (env) env.cursor.current = { at: 'end', after: env.generation }; },
                onPick: editor.reveal,
                modules,
              }} />
          </aside>
          <Splitter orientation="v" label="Navigator width" value={sizes.nav} min={PANE_LIMITS.nav[0]} max={PANE_LIMITS.nav[1]}
            onResize={(value) => panes.resize('nav', value)} onReset={() => panes.reset('nav')} />
        </>
      )}
      <EditorArea env={env} editor={editor} panes={panes} empty={
        <EmptyState state={state} locked={locked} send={send} chooseFolder={chooseFolder} openDialog={openDialog} />
      } />
    </>
  );
}
