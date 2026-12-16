import { TabsPanel } from '@ui-sdk/react/tabs';
import type { ReactNode } from 'react';
import type { Command, Reply, State } from './generated/core-protocol';
import { onUndoKey } from './keyUndo';
import type { ModuleStrip } from './moduleStrip';
import { ProfileGrid } from './ProfileGrid';

/** F24: the pad's view and readings, which the frame keeps (`ProfileGrid`). */
export interface PadOptions {
  hint: (slot: number) => string | undefined;
  onPointerPick: (slot: number) => void;
  /** Any pick of a slot on the pad (click or keyboard), before its `select_key`. */
  onPick: (slot: number) => void;
  /** Owner issue 5: whether the expansion module strip shows, and the choice. */
  modules: ModuleStrip;
}

interface PadStageProps {
  state: State | null;
  /** No command may go out now (an operation runs, or the last command has no reply yet). */
  locked: boolean;
  send: (command: Command) => Promise<Reply | null>;
  /** What the stage shows while nothing is loaded. */
  empty: ReactNode;
  options: PadOptions;
}

/**
 * The navigator's pad pane (F24 B2): the selected profile's pad, the panel of the frame's profile tabs. Its size
 * depends only on the navigator, so selecting a key or opening a menu never moves the pad.
 */
export function PadStage({ state, locked, send, empty, options }: PadStageProps) {
  let content;
  if (!state || state.connection === 'none') content = empty;
  else if (state.profile && state.selected_profile !== null)
    content = (
      <TabsPanel key={state.selected_profile} value={String(state.selected_profile)} className="profile-panel"
        onKeyDown={(event) => onUndoKey(event, state.key_undo, !locked && state.editable, send)}>
        <ProfileGrid state={state} profile={state.profile} disabled={locked || !state.editable} send={send} {...options} />
      </TabsPanel>
    );
  else content = <p className="loaded">{state.profile_names.length ? 'Select a profile to view its keys.' : 'No profiles in this folder.'}</p>;
  return <section className="pad-stage pad-pane scroll" aria-label="Pad">{content}</section>;
}
