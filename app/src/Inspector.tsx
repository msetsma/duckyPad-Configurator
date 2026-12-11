import { Tabs, TabsList, TabsPanel, TabsTab } from '@ui-sdk/react/tabs';
import { useState } from 'react';
import { ScriptEditor } from './editor/ScriptEditor';
import type { TextSender } from './editor/textSender';
import type { Command, Reply, State } from './generated/core-protocol';
import { KeySettings } from './KeySettings';
import { onUndoKey } from './keyUndo';
import { ProfileSettings } from './ProfileSettings';

type InspectorTab = 'key' | 'script' | 'profile';

interface InspectorProps {
  state: State | null;
  /** An operation runs (`State.operation`). */
  busy: boolean;
  /** The page waits for a command's reply. */
  pending: boolean;
  /** The editors hold text the core has not stored yet. */
  stale: boolean;
  /** Grows after each command the page sent (`ScriptEditor`). */
  generation: number;
  text: TextSender;
  send: (command: Command | readonly Command[]) => Promise<Reply | null>;
}

/**
 * The right pane: the selected key's settings, its scripts and the profile's settings, one tab each. Selecting a key
 * shows the Key tab unless the Script tab is open; clearing the selection shows the Profile tab. Every panel stays
 * mounted, so a switch keeps the script box's undo history and the name box's draft.
 */
export function Inspector({ state, busy, pending, stale, generation, text, send }: InspectorProps) {
  const selectedKey = state?.selected_key ?? null;
  const [tab, setTab] = useState<InspectorTab>(selectedKey === null ? 'profile' : 'key');
  const [shownKey, setShownKey] = useState(selectedKey);
  if (shownKey !== selectedKey) {
    setShownKey(selectedKey);
    if (selectedKey === null) setTab('profile');
    else if (tab === 'profile') setTab('key');
  }

  const index = state?.selected_profile ?? null;
  const profile = state && state.connection !== 'none' && index !== null ? state.profile : null;
  const editor = state?.key_editor ?? null;
  const readOnly = busy || !state?.editable;
  const hint = (line: string) => <p className="inspector-hint">{line}</p>;
  const idle = 'Connect a duckyPad or open a folder, then pick a profile.';

  let keyPanel = hint(idle);
  let scriptPanel = hint(idle);
  let profilePanel = hint(idle);
  if (state && profile && index !== null) {
    keyPanel = editor ? (
      <KeySettings key={index} profileIndex={index} profile={profile} editor={editor} limit={state.key_name_limit}
        disabled={readOnly} pending={pending} stale={stale} send={send} onText={text.put}
        sendNow={() => { if (!busy) void text.run([]); }} />
    ) : hint('Select a key on the pad to edit it.');
    scriptPanel = editor?.exists ? (
      <ScriptEditor key={index} state={state} keyEditor={editor} readOnly={readOnly} pending={pending} stale={stale}
        generation={generation} onText={text.put} send={send}
        heldText={(target) => { const held = text.pending.peek(target); return held && 'text' in held ? held.text : undefined; }} />
    ) : hint(editor ? 'This slot holds no key. Name it on the Key tab first.' : 'Select a key on the pad to edit its script.');
    profilePanel = <ProfileSettings key={index} profile={profile} model={state.device_model} disabled={readOnly}
      pending={pending} send={send} />;
  }

  return (
    <aside className="inspector" aria-label="Inspector"
      onKeyDown={(event) => { if (state) onUndoKey(event, state.key_undo, !busy && !pending && state.editable, send); }}>
      <Tabs className="inspector-tabs" value={tab} onValueChange={(next) => { if (next) setTab(next as InspectorTab); }}>
        <TabsList className="inspector-tablist" aria-label="Inspector">
          <TabsTab className="inspector-tab" value="key">Key</TabsTab>
          <TabsTab className="inspector-tab" value="script">Script</TabsTab>
          <TabsTab className="inspector-tab" value="profile">Profile</TabsTab>
        </TabsList>
        <TabsPanel className="inspector-panel" value="key" keepMounted>{keyPanel}</TabsPanel>
        <TabsPanel className="inspector-panel" value="script" keepMounted>{scriptPanel}</TabsPanel>
        <TabsPanel className="inspector-panel" value="profile" keepMounted>{profilePanel}</TabsPanel>
      </Tabs>
    </aside>
  );
}
