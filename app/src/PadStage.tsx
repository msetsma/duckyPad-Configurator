import { TabsPanel } from '@ui-sdk/react/tabs';
import type { ReactNode } from 'react';
import type { Command, Reply, State } from './generated/core-protocol';
import { onUndoKey } from './keyUndo';
import { ProfileGrid } from './ProfileGrid';

interface PadStageProps {
  state: State | null;
  /** No command may go out now (an operation runs, or the last command has no reply yet). */
  locked: boolean;
  send: (command: Command) => Promise<Reply | null>;
  /** What the stage shows while nothing is loaded (`EmptyState`). */
  empty: ReactNode;
}

/**
 * The centre pane: the selected profile's pad, the panel of the frame's profile tabs. Its size depends only on the
 * window, so selecting a key or opening a menu never moves the pad.
 */
export function PadStage({ state, locked, send, empty }: PadStageProps) {
  let content;
  if (!state || state.connection === 'none') content = empty;
  else if (state.profile && state.selected_profile !== null)
    content = (
      <TabsPanel key={state.selected_profile} value={String(state.selected_profile)} className="profile-panel"
        onKeyDown={(event) => onUndoKey(event, state.key_undo, !locked && state.editable, send)}>
        <ProfileGrid state={state} profile={state.profile} disabled={locked || !state.editable} send={send} />
      </TabsPanel>
    );
  else content = <p className="loaded">{state.profile_names.length ? 'Select a profile to view its keys.' : 'No profiles in this folder.'}</p>;
  return <main className="pad-stage">{content}</main>;
}
