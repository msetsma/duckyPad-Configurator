// F24 B2: one editor group's view of a key tab. The core edits only the selected key (`State.key_editor`), so the
// focused group's tab of that key is live: the path row, the key strip and the script box. Any other tab shows the
// last script the page saw for it, read-only and marked; a click on its group focuses it and selects the key.
import { useEffect } from 'react';
import { ScriptEditor } from '../editor/ScriptEditor';
import type { KeyView, ScriptTab } from '../generated/core-protocol';
import { slotName } from '../keyGrid';
import { ProfileSettings } from '../ProfileSettings';
import { Dialog, DialogBackdrop, DialogClose, DialogContent, DialogTitle, DialogTrigger } from '@ui-sdk/react/dialog';
import { Button } from '../Button';
import { placeCursor, type EditorEnv } from './editorEnv';
import type { EditorTab } from './editorGroups';
import { KeyStrip } from './KeyStrip';

type KeyTab = EditorTab & { kind: 'key' };

const SIDE_LABEL: Record<ScriptTab, string> = { press: 'On Press', release: 'On Release' };

/** The key's name as its tab and path show it, its place when it has none. */
export function keyTitle(env: EditorEnv, profile: string, slot: number): string {
  const key = env.keys.get(profile)?.find((item) => item.slot === slot);
  const name = key ? [key.name, key.name_line2].filter(Boolean).join(' ') : '';
  return name || slotName(slot, env.state.device_model, key);
}

/** The profile step of the live path row: it opens the profile's settings (J17). */
function ProfileStep({ env }: { env: EditorEnv }) {
  const { state, busy, pending, send } = env;
  const profile = state.profile;
  if (!profile) return null;
  return (
    <Dialog>
      <DialogTrigger render={<button type="button" className="crumb crumb-profile" title="Profile settings" />}>
        <span className="swatch" style={{ background: profile.bg_color }} aria-hidden="true" />{profile.name}
      </DialogTrigger>
      <DialogBackdrop className="question-backdrop" />
      <DialogContent className="question profile-settings-dialog">
        <DialogTitle>{profile.name}: profile settings</DialogTitle>
        <ProfileSettings key={state.selected_profile} profile={profile} model={state.device_model}
          disabled={busy || !state.editable} pending={pending} send={(command) => void send(command)} />
        <div className="question-actions">
          <DialogClose render={<Button tier="primary" />}>Close</DialogClose>
        </div>
      </DialogContent>
    </Dialog>
  );
}

/** The focused group's tab of the selected key. */
export function LiveKey({ env, tab }: { env: EditorEnv; tab: KeyTab }) {
  const { state, busy, pending, generation, text, send } = env;
  const editor = state.key_editor!;
  const index = state.selected_profile!;
  const profile = state.profile!;
  const keyView: KeyView | null = (editor.exists && profile.keys.find((key) => key.slot === editor.slot)) || null;

  // J1: a pick from the pad, the palette or Problems puts the cursor in the script once its reply came in (the box
  // mounts again after it, `mayReplaceScript`), so the focus stays.
  useEffect(() => {
    const view = env.scriptBox.current;
    const want = env.cursor.current;
    if (pending || !want || !view || (want.after !== undefined && generation <= want.after)) return;
    placeCursor(view, want);
    // Cleared after this commit, not in it: a mount that runs its effects twice (React's StrictMode) builds a new box
    // the second time, and that one must take the cursor too.
    const timer = setTimeout(() => { if (env.cursor.current === want) env.cursor.current = null; });
    return () => clearTimeout(timer);
  }, [pending, generation, editor.slot, state.tab]);

  const path = <>
    <ProfileStep env={env} />
    <span className="crumb-sep" aria-hidden="true">›</span>
    <span className="crumb crumb-key">{keyTitle(env, tab.profile, tab.slot)}</span>
    <span className="crumb-sep" aria-hidden="true">›</span>
  </>;
  const strip = <KeyStrip env={env} profileIndex={index} profile={profile} keyView={keyView} slot={editor.slot} />;
  if (!keyView) {
    return <>
      <div className="crumbs">{path}<span className="crumb faint">Empty slot</span></div>
      {strip}
      <div className="blank"><p>This slot holds no key. Type a name above to make one, or use Add action.</p></div>
    </>;
  }
  return (
    <ScriptEditor key={index} state={state} keyEditor={editor} readOnly={busy || !state.editable} pending={pending}
      generation={generation} onText={text.put} send={send} path={path} strip={strip}
      heldText={(target) => { const held = text.pending.peek(target); return held && 'text' in held ? held.text : undefined; }}
      onView={(view) => { env.scriptBox.current = view; }} />
  );
}

/** A tab that is not live: the script the page saw last, read-only. */
export function StaleKey({ env, tab, onEdit }: { env: EditorEnv; tab: KeyTab; onEdit: () => void }) {
  const script = env.cached(tab.profile, tab.slot, tab.side);
  return <>
    <div className="crumbs">
      <span className="crumb">{tab.profile}</span>
      <span className="crumb-sep" aria-hidden="true">›</span>
      <span className="crumb crumb-key">{keyTitle(env, tab.profile, tab.slot)}</span>
      <span className="crumb-sep" aria-hidden="true">›</span>
      <span className="crumb">{SIDE_LABEL[tab.side]}</span>
    </div>
    <div className="stale-note">
      <span>Read-only: this group is not focused.</span>
      <Button tier="quiet" className="small" disabled={env.busy || env.pending || !env.state.editable} onClick={onEdit}>Edit here</Button>
    </div>
    {script === undefined
      ? <div className="blank"><p>Not shown since the folder opened. Click Edit here to load it.</p></div>
      : <pre className="stale-script" aria-label={`${SIDE_LABEL[tab.side]} script, read-only`}>{script || ' '}</pre>}
  </>;
}
