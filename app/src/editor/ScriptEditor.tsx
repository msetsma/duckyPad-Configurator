// The selected key's scripts (slice 4.6): the On Press and On Release tabs, the script box and
// the live check line. The core holds the scripts and runs the check; this panel shows them and
// hands each text to `onText`, which sends it after a pause in typing (core-protocol.md, "Text").
import type { EditorView } from '@codemirror/view';
import { Tabs, TabsList, TabsPanel, TabsTab } from '@ui-sdk/react/tabs';
import { useRef, type ReactNode } from 'react';
import type { Command, KeyEditor, ScriptTab, State, StoreScript } from '../generated/core-protocol';
import { CodeEditor } from './CodeEditor';
import { textTarget } from './pendingText';
import { Button } from '../Button';
import { Icon } from '../icons';

const TAB_LABELS: Record<ScriptTab, string> = { press: 'On Press', release: 'On Release' };

/**
 * Commands that need no extra editor remount when they finish. The editor key already includes the tab,
 * so switching tabs mounts the right box once. A second mount after check_script would drop focus (B214).
 */
const KEEPS_SCRIPT: ReadonlySet<Command['name']> = new Set<Command['name']>([
  'get_state', 'save', 'export_profiles', 'close_request', 'fetch_stdlib', 'open_link', 'open_app_folder',
  'set_backup_keep', 'rename_profile', 'set_profile_color', 'set_keydown_color', 'set_keydown_color_enabled',
  'set_dim_unused', 'rename_key', 'set_key_color', 'set_key_custom_color', 'set_allow_abort', 'set_dont_repeat',
  'select_tab', 'check_script', 'store_header', 'copy_key', 'save_snippet', 'rename_snippet', 'remove_snippet',
]);

/** The commands may replace the selected key or its text, so the script box must show the core's text again. */
export function mayReplaceScript(commands: readonly Command[]): boolean {
  return commands.some((command) => !KEEPS_SCRIPT.has(command.name));
}

export interface ScriptEditorProps {
  state: State;
  /** The selected key; the panel is shown only for a slot that holds a key (G5). */
  keyEditor: KeyEditor;
  /** An operation runs, or nothing is editable: the box is read-only. */
  readOnly: boolean;
  /** A command waits for its reply: the tabs wait too (client rule 3). */
  pending: boolean;
  /** Grows after each command the page sent that may have replaced the key or its text (`mayReplaceScript`). */
  generation: number;
  onText: (edit: StoreScript) => void;
  send: (commands: readonly Command[]) => void;
  /**
   * The text typed for this box that the page has not sent yet. A remount after a command's reply
   * shows it instead of the core's older text, so text typed while the reply was due stays visible.
   */
  heldText?: (target: string) => string | undefined;
  /** The script box's editor, for the action builder (`CodeEditor.onView`). */
  onView?: (view: EditorView | null) => void;
  /** F24: the path row's steps before the press and release choice (`profile › key`). */
  path?: ReactNode;
  /** F24: the key strip, between the path row and the script. */
  strip?: ReactNode;
  /**
   * F24: an empty slot shows this in place of the sides and the script. The strip keeps its place in the tree, so
   * naming the slot (which makes the key) keeps the name box and its focus (KY-6).
   */
  empty?: ReactNode;
  /** A line over the script box (owner issue 13: what typing into an empty slot does). */
  note?: string;
}

/**
 * The path row (`profile › key › On Press | On Release`), the key strip and the script box. The script's check shows in
 * the Problems panel under the editor (`ProblemsPanel`).
 */
export function ScriptEditor({ state, keyEditor, readOnly, pending, generation, onText, send, heldText, onView, path, strip, empty, note }: ScriptEditorProps) {
  const panel = useRef<HTMLElement>(null);
  const profile = state.selected_profile;
  if (profile === null) return null;
  const { slot, check } = keyEditor;
  const tab = state.tab;
  const hasRelease = state.profile?.keys.find((key) => key.slot === slot)?.has_release_script ?? false;
  return (
    <section className="script-editor" aria-label="Script" ref={panel} tabIndex={-1}>
      <Tabs value={tab} loop={false}
        onValueChange={(next) => { if (next !== null && next !== tab) send([{ name: 'select_tab', tab: next as ScriptTab }, { name: 'check_script' }]); }}>
        <div className="crumbs">
          {path}
          {empty ? <span className="crumb faint">Empty slot</span> : <TabsList className="seg sides script-tabs" aria-label="Script">
            {(['press', 'release'] as const).map((value) => {
              // S5, KY-8: the On Release tab is marked when the key has a release script.
              const marked = value === 'release' && hasRelease;
              return (
                <TabsTab key={value} value={value} className="script-tab" disabled={pending || readOnly}
                  data-has-script={marked ? '' : undefined} aria-label={marked ? `${TAB_LABELS[value]}, has a script` : undefined}>
                  {TAB_LABELS[value]}
                  {marked && <span className="tab-mark" aria-hidden="true" />}
                </TabsTab>
              );
            })}
          </TabsList>}
          <span className="grow" />
          {/* S13: the language guide, opened by the core (`open_link`), as the More menu's links are. */}
          <Button tier="quiet" className="link-btn guide-link" disabled={pending} aria-label="duckyScript Instructions"
            title="duckyScript guide: opens in your browser" onClick={() => send([{ name: 'open_link', link: 'duckyscript_docs' }])}>
            Guide<Icon name="external" />
          </Button>
        </div>
        {strip}
        {note && <p className="script-note">{note}</p>}
        {empty ?? <TabsPanel value={tab} className="script-panel">
          {/* A new editor per profile, key and tab, and after each command that may replace its text: its own undo history (KY-27), the text the core shows. */}
          <CodeEditor key={`${state.root_path}\u0000${profile}:${slot}:${tab}:${generation}`} label={`${TAB_LABELS[tab]} script`}
            initialText={heldText?.(textTarget({ name: 'store_script', profile, slot, tab, text: '' })) ?? keyEditor.script} readOnly={readOnly} check={check}
            onChange={(text) => onText({ name: 'store_script', profile, slot, tab, text })}
            onEscape={() => panel.current?.focus()} onView={onView} />
        </TabsPanel>}
      </Tabs>
    </section>
  );
}
