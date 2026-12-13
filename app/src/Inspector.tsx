import type { EditorView } from '@codemirror/view';
import { Button as UiButton } from '@ui-sdk/react/button';
import { Tabs, TabsList, TabsPanel, TabsTab } from '@ui-sdk/react/tabs';
import { useRef, useState } from 'react';
import { ActionBuilder, type BuiltLines } from './builder/ActionBuilder';
import { writeLines } from './builder/writeLines';
import { ScriptEditor } from './editor/ScriptEditor';
import { textTarget } from './editor/pendingText';
import type { TextSender } from './editor/textSender';
import type { Command, Keywords, RenameKey, Reply, State } from './generated/core-protocol';
import { Button } from './Button';
import { copyCommand, pasteCommand, pasteHint } from './keyClipboard';
import { KeySettings } from './KeySettings';
import { onUndoKey } from './keyUndo';
import { ProfileSettings } from './ProfileSettings';
import { SnippetLibrary } from './SnippetLibrary';
import { platformKeys } from './shortcuts';

type InspectorTab = 'key' | 'script' | 'profile' | 'snippets';

/** Snippets stays open while the user picks a destination in another profile. */
export function useInspectorTab(selectedKey: number | null) {
  const [tab, setTab] = useState<InspectorTab>(selectedKey === null ? 'profile' : 'key');
  const [shownKey, setShownKey] = useState(selectedKey);
  if (shownKey !== selectedKey) {
    setShownKey(selectedKey);
    if (selectedKey === null && tab !== 'snippets') setTab('profile');
    else if (selectedKey !== null && tab === 'profile') setTab('key');
  }
  return { tab, setTab };
}

interface InspectorProps {
  tabs: ReturnType<typeof useInspectorTab>;
  state: State | null;
  /** The compiler's names (`HelloReply.keywords`) for the action builder; null before the hello. */
  keywords: Keywords | null;
  /** An operation runs (`State.operation`). */
  busy: boolean;
  /** The page waits for a command's reply. */
  pending: boolean;
  /** The editors hold text the core has not stored yet. */
  stale: boolean;
  /** Grows after each command the page sent that may replace the script box's text (`ScriptEditor`). */
  generation: number;
  text: TextSender;
  send: (command: Command | readonly Command[]) => Promise<Reply | null>;
}

/**
 * The right pane, driven by the selection (F18 R5). A selected slot shows its settings and its scripts; the Script tab
 * is the same panel with the name and colour folded away, so the script box gets the room. With nothing selected the
 * Profile tab shows the profile's settings. Selecting a key shows the Key tab unless the Script tab is open; clearing
 * the selection shows the Profile tab. Both panels stay mounted, so a switch keeps the script box's undo history and
 * the name boxes' drafts. The Key tab opens with the action builder (F19) between the settings and the script.
 */
export function Inspector({ tabs, state, keywords, busy, pending, stale, generation, text, send }: InspectorProps) {
  const { tab, setTab } = tabs;
  const scriptBox = useRef<EditorView | null>(null);

  const index = state?.selected_profile ?? null;
  const profile = state && state.connection !== 'none' && index !== null ? state.profile : null;
  const editor = state?.key_editor ?? null;
  const readOnly = busy || !state?.editable;
  const scriptView = tab === 'script';
  const hint = (line: string) => <p className="inspector-hint">{line}</p>;
  const idle = 'Connect a duckyPad or open a folder, then pick a profile.';

  let slotPanel = hint(idle);
  let profilePanel = hint(idle);
  if (state && profile && index !== null) {
    if (!editor) slotPanel = hint('Select a key on the pad to edit it.');
    else {
      const script = editor.exists ? (
        <ScriptEditor key={index} state={state} keyEditor={editor} readOnly={readOnly} pending={pending} stale={stale}
          generation={generation} onText={text.put} send={send}
          heldText={(target) => { const held = text.pending.peek(target); return held && 'text' in held ? held.text : undefined; }}
          onView={(view) => { scriptBox.current = view; }} />
      ) : scriptView && hint('This slot holds no key. Name it on the Key tab first.');
      const { slot } = editor;
      // A key's script takes the lines as an edit of its box; an empty slot becomes a key named for the action first.
      // A name typed for the slot that the core may not hold yet goes again after the builder's, so it wins (B197);
      // when its first line is empty the core ignores it and the builder's name stays.
      const write = ({ lines, replace, name }: BuiltLines) => {
        if (editor.exists) {
          if (scriptBox.current) writeLines(scriptBox.current, lines, replace);
          return;
        }
        const named: RenameKey = { name: 'rename_key', profile: index, slot, text: name };
        const typed = text.pending.latest(textTarget(named));
        void send([
          named,
          ...(typed ? [typed] : []),
          { name: 'store_script', profile: index, slot, tab: state.tab, text: lines },
          { name: 'check_script' },
        ]);
      };
      const openScript = () => {
        setTab('script');
        scriptBox.current?.focus();
      };
      const builder = keywords && (
        <ActionBuilder key={`${index}:${slot}:${state.tab}`} keywords={keywords} hidden={scriptView}
          script={editor.exists ? editor.script : ''} tab={state.tab}
          profiles={state.profile_names.filter((_, row) => row !== index)}
          disabled={readOnly || (!editor.exists && pending)} onWrite={write} onRaw={openScript} />
      );
      const copy = copyCommand(state);
      const paste = pasteCommand(state);
      // F22c: the core keeps the copied key (`State.clipboard`); a paste over a key replaces it until Undo paste.
      const clipboard = (
        <div className="key-clip" role="group" aria-label="Copy and paste" hidden={scriptView}>
          <UiButton render={<Button tier="quiet" icon="copy" className="small" />} focusableWhenDisabled
            disabled={readOnly || pending || !copy} aria-keyshortcuts="Control+C Meta+C" title={`Copy this key (${platformKeys('Ctrl+C')})`}
            onClick={() => { if (copy) void send(copy); }}>
            Copy key
          </UiButton>
          <UiButton render={<Button tier="quiet" icon="paste" className="small" />} focusableWhenDisabled
            disabled={readOnly || pending || !paste} aria-keyshortcuts="Control+V Meta+V" title={pasteHint(state)}
            onClick={() => { if (paste) void send(paste); }}>
            Paste key
          </UiButton>
        </div>
      );
      slotPanel = <>
        <KeySettings key={index} profileIndex={index} profile={profile} editor={editor} model={state.device_model}
          page={state.expansion_page} limit={state.key_name_limit} disabled={readOnly} pending={pending} stale={stale}
          send={send} onText={text.put} sendNow={() => { if (!busy) void text.run([]); }} scriptView={scriptView} />
        {clipboard}
        {builder}
        {script}
      </>;
    }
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
          <TabsTab className="inspector-tab" value="snippets">Snippets</TabsTab>
        </TabsList>
        {/* One panel serves the Key and Script tabs: its value follows the tab, so its children stay mounted. */}
        <TabsPanel className={scriptView ? 'inspector-panel slot-panel script-view' : 'inspector-panel slot-panel'}
          value={scriptView ? 'script' : 'key'} keepMounted>
          {slotPanel}
        </TabsPanel>
        <TabsPanel className="inspector-panel" value="profile" keepMounted>{profilePanel}</TabsPanel>
        <TabsPanel className="inspector-panel" value="snippets" keepMounted>
          {state && <SnippetLibrary state={state} locked={busy || pending} send={send} />}
        </TabsPanel>
      </Tabs>
    </aside>
  );
}
