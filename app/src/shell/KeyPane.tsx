// F24 B2: one editor group's view of a key tab. The core edits only the selected key (`State.key_editor`), so the
// focused group's tab of that key is live: the path row, the key strip and the script box. Any other tab looks the
// same with the last script the page saw for it, read-only; a click on its group focuses it and selects the key.
import type { EditorView } from '@codemirror/view';
import { useEffect, useRef, useState } from 'react';
import { textTarget } from '../editor/pendingText';
import { draftKeyName } from '../keyName';
import { ScriptEditor } from '../editor/ScriptEditor';
import type { Command, KeyView, ScriptTab, StoreScript } from '../generated/core-protocol';
import { encoderAction, encoderKnob, isEncoder, slotName } from '../keyGrid';
import { CodeEditor } from '../editor/CodeEditor';
import { placeCursor, type EditorEnv } from './editorEnv';
import type { EditorTab } from './editorGroups';
import { KeyStrip } from './KeyStrip';
import { Button } from '../Button';
import { Icon } from '../icons';

type KeyTab = EditorTab & { kind: 'key' };

const SIDE_LABEL: Record<ScriptTab, string> = { press: 'On Press', release: 'On Release' };

/** The key's name as its tab and path show it, its place when it has none. */
export function keyTitle(env: EditorEnv, profile: string, slot: number): string {
  const key = env.keys.get(profile)?.find((item) => item.slot === slot);
  const name = key ? [key.name, key.name_line2].filter(Boolean).join(' ') : '';
  return name || slotName(slot, env.state.device_model, key);
}

/**
 * The profile step of the live path row: the profile's name, then a gear that opens its settings (J17,
 * `ProfileSettingsDialog`). Owner round 2, item 48: the name itself opens nothing.
 */
function ProfileStep({ env }: { env: EditorEnv }) {
  const profile = env.state.profile;
  const command = env.commands.find((item) => item.id === 'profile_settings');
  if (!profile) return null;
  return (
    <>
      <span className="crumb crumb-profile">
        <span className="swatch" style={{ background: profile.bg_color }} aria-hidden="true" />{profile.name}
      </span>
      <Button tier="quiet" icon="settings" className="icon-only crumb-gear" disabled={command?.disabled}
        aria-label="Profile settings" title={`${profile.name}: profile settings (colors, dimming)`} onClick={() => command?.run()} />
    </>
  );
}

/** The focused group's tab of the selected key. */
export function LiveKey({ env, tab }: { env: EditorEnv; tab: KeyTab }) {
  const { state, busy, pending, generation, text, send } = env;
  const editor = state.key_editor!;
  const index = state.selected_profile!;
  const profile = state.profile!;
  const keyView: KeyView | null = (editor.exists && profile.keys.find((key) => key.slot === editor.slot)) || null;

  // J1: a pick from the pad, the palette or Problems puts the cursor in the script once its reply came in. The box is
  // state here, not only `env.scriptBox`: a box built again after the cursor went in (React's StrictMode builds a new
  // component twice) takes it too.
  const [box, setBox] = useState<EditorView | null>(null);
  useEffect(() => {
    const want = env.cursor.current;
    if (pending || !want || (want.after !== undefined && generation <= want.after)) return;
    // The box of this render may be one the reply's remount has just destroyed: wait for its successor.
    if (!box?.dom.isConnected) return;
    placeCursor(box, want);
    // Cleared after this commit, not in it, for the same reason.
    const timer = setTimeout(() => { if (env.cursor.current === want) env.cursor.current = null; });
    return () => clearTimeout(timer);
  }, [pending, generation, editor.slot, state.tab, box]);

  // Owner issue 13: an empty slot shows its script box at once. The first text typed there makes the key, named
  // `draftKeyName` (renamed later in the name box), then stores the text. Both go as held text, the name first, so
  // the box is never rebuilt meanwhile and the letters typed while the key is made stay in it. A name the user typed
  // that the core has not stored yet makes the key itself and is never replaced by the draft (B197).
  const making = useRef(false);
  if (keyView) making.current = false;
  const onText = (edit: StoreScript) => {
    if (!keyView && !making.current) {
      making.current = true;
      const rename = { name: 'rename_key', profile: index, slot: editor.slot, text: draftKeyName(editor.slot) } as const;
      const typed = text.pending.latest(textTarget(rename));
      if (!(typed && 'text' in typed && typed.text.trim())) text.put(rename);
    }
    text.put(edit);
  };

  const path = <>
    <ProfileStep env={env} />
    <span className="crumb-sep" aria-hidden="true">›</span>
    <span className="crumb crumb-key">{keyTitle(env, tab.profile, tab.slot)}</span>
    <span className="crumb-sep" aria-hidden="true">›</span>
  </>;
  const strip = <KeyStrip env={env} profileIndex={index} profile={profile} keyView={keyView} slot={editor.slot} />;
  // One tree for an empty slot and a key, so the strip (and the name box's focus) and the script box survive the key's
  // making (KY-6) and its removal (K10).
  return (
    <ScriptEditor key={index} state={state} keyEditor={editor} readOnly={busy || !state.editable} pending={pending}
      generation={generation} onText={onText} send={send} path={path} strip={strip}
      note={keyView ? undefined : `Empty slot: type a script to make key ${draftKeyName(editor.slot)}, then name it above.`}
      heldText={(target) => { const held = text.pending.peek(target); return held && 'text' in held ? held.text : undefined; }}
      onView={(view) => { env.scriptBox.current = view; setBox(view); }} />
  );
}

/** Focuses a group that is not live and selects its key, then runs `then` (a toggle the user pressed there) on it. */
export type FocusGroup = (then?: readonly Command[], side?: ScriptTab) => void;

/** A switch of a group that is not live: it looks as the live one's, and a press focuses the group and applies it. */
function MirrorSwitch({ label, checked, onPress }: { label: string; checked: boolean; onPress: () => void }) {
  return (
    <label className="switch">
      <button type="button" role="switch" className="track" aria-checked={checked} data-checked={checked ? '' : undefined}
        onClick={onPress}><span className="thumb" /></button>
      <span>{label}</span>
    </label>
  );
}

/**
 * A key tab that is not live (owner issue 3): it looks as the live one does, with the path row, the key strip and the
 * script the page saw last in the same code sheet, read-only. One click anywhere in its group focuses the group and
 * selects the key; Allow abort and Don't repeat also apply there (owner issue 4).
 */
export function StaleKey({ env, tab, focus }: { env: EditorEnv; tab: KeyTab; focus: FocusGroup }) {
  const { state } = env;
  const script = env.cached(tab.profile, tab.slot, tab.side);
  const keyView = env.keys.get(tab.profile)?.find((key) => key.slot === tab.slot) ?? null;
  const row = state.profile_names.indexOf(tab.profile);
  const color = state.profile_summaries[row]?.bg_color;
  const title = keyTitle(env, tab.profile, tab.slot);
  const lines = state.key_name_limit === 'dp20' || isEncoder(tab.slot) ? 1 : 2;
  const names = [keyView?.name ?? '', keyView?.name_line2 ?? ''].slice(0, lines);
  const off = env.busy || env.pending || !state.editable;
  const toggle = (name: 'set_allow_abort' | 'set_dont_repeat', value: boolean) => () => { if (!off) focus([{ name, value }]); };
  const run = (command: Command) => () => { if (!off) focus([command]); };
  return (
    <section className="script-editor mirror" aria-label={`Script of ${title}, not focused`}>
      <div className="crumbs">
        <span className="crumb crumb-profile">
          {color && <span className="swatch" style={{ background: color }} aria-hidden="true" />}{tab.profile}
        </span>
        <span className="crumb-sep" aria-hidden="true">›</span>
        <span className="crumb crumb-key">{title}</span>
        <span className="crumb-sep" aria-hidden="true">›</span>
        {keyView && <span className="seg sides script-tabs" role="group" aria-label="Script side">
          {(['press', 'release'] as const).map((side) => (
            <button key={side} type="button" className="script-tab" aria-pressed={side === tab.side}
              onClick={() => focus([], side)}>{SIDE_LABEL[side]}</button>
          ))}
        </span>}
        {!keyView && <span className="crumb faint">Empty slot</span>}
        <span className="grow" />
        <Button tier="quiet" className="link-btn guide-link" disabled={env.pending} aria-label={`duckyScript Instructions, ${title}`}
          title="duckyScript guide: opens in your browser" onClick={() => void env.send({ name: 'open_link', link: 'duckyscript_docs' })}>
          Guide<Icon name="external" />
        </Button>
      </div>
      <div className="strip" role="group" aria-label={`Key ${title}, not focused`}>
        {isEncoder(tab.slot) ? (
          <span className="knob-title"><Icon name={encoderAction(tab.slot).icon} />Knob {encoderKnob(tab.slot)}
            <span className="knob-verb">{encoderAction(tab.slot).verb}</span></span>
        ) : <div className="key-name">
          <div className="name-lines" data-lines={lines}>
            {names.map((name, line) => (
              <span key={line} className="name-line">
                <input readOnly tabIndex={-1} value={name} placeholder={line === 1 ? 'Line 2' : undefined}
                  aria-label={line === 0 ? `Name of ${title}` : `Line 2 of ${title}`} />
              </span>
            ))}
          </div>
        </div>}
        {keyView && !isEncoder(tab.slot) && (
          <span className="color">
            <span className="btn color-btn" aria-hidden="true">
              <span className="profile-color-swatch" style={{ backgroundColor: keyView.color ?? color }} />
              {(keyView.color ?? color ?? '').toUpperCase()}
            </span>
          </span>
        )}
        {keyView && (
          <span className="flags">
            <MirrorSwitch label="Allow abort" checked={keyView.allow_abort} onPress={toggle('set_allow_abort', !keyView.allow_abort)} />
            <MirrorSwitch label="Don't repeat" checked={keyView.dont_repeat} onPress={toggle('set_dont_repeat', !keyView.dont_repeat)} />
          </span>
        )}
        <span className="grow" />
        {/* Owner round 2, item 40: the same controls as the focused group; each focuses this group, then acts there. */}
        <Button className="add" icon="code" disabled={off} aria-label={`Actions, ${title}`} title="Focus this group and add an action"
          onClick={() => { focus(); requestAnimationFrame(() => env.openBuilder()); }}><span className="lbl">Actions</span></Button>
        <span className="key-tools" role="group" aria-label={`Key tools, ${title}`}>
          <Button tier="quiet" icon="copy" className="icon-only" disabled={off || !keyView} aria-label={`Copy key, ${title}`}
            title="Copy key" onClick={run({ name: 'copy_key', slot: tab.slot })} />
          <Button tier="quiet" icon="paste" className="icon-only" disabled={off || !state.clipboard} aria-label={`Paste key, ${title}`}
            title="Paste key" onClick={run({ name: 'paste_key', slot: tab.slot })} />
          <Button tier="quiet" icon="duplicate" className="icon-only" disabled={off || !keyView} aria-label={`Duplicate key, ${title}`}
            title="Duplicate key into the next empty slot" onClick={run({ name: 'duplicate_key', slot: tab.slot })} />
          <Button tier="quiet" icon="trash" className="icon-only danger-hover" disabled={off || !keyView} aria-label={`Remove key, ${title}`}
            title="Remove key (Undo brings it back)" onClick={run({ name: 'remove_key' })} />
        </span>
        <Button tier="quiet" className="icon-only" disabled={off} aria-label={`Key menu, ${title}`} title="Key menu"
          onClick={() => focus()}><Icon name="more" /></Button>
      </div>
      {script === undefined
        ? <div className="blank"><p>Click to edit this key here.</p></div>
        : (
          <div className="script-panel">
            <CodeEditor key={script} label={`${SIDE_LABEL[tab.side]} script of ${title}, not focused`} initialText={script}
              readOnly check={null} onChange={() => {}} />
          </div>
        )}
    </section>
  );
}
