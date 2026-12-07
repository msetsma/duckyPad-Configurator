import { Button } from '@ui-sdk/react/button';
import { useCallback, useEffect, useId, useRef, useState } from 'react';
import type {
  KeyEditor, Reply, KeyNameLimitKind, ProfileView, RemoveKey, RenameKey, SetAllowAbort, SetDontRepeat, SetKeyColor,
  SetKeyCustomColor,
} from './generated/core-protocol';
import { cleanKeyName, KEY_NAME_HINT_LETTERS, KEY_NAME_MAX_CHARS } from './keyName';
import type { PendingEdits } from './pendingEdits';
import { ColorSetting, Toggle } from './ProfileSettings';

export type KeySettingCommand = RemoveKey | SetKeyColor | SetKeyCustomColor | SetAllowAbort | SetDontRepeat;

/** The name limit hint, as Tk words it (`ui_key_config.KEY_NAME_LIMIT_*`). The core cuts every line at 7. */
export const KEY_NAME_HINTS: Record<KeyNameLimitKind, string> = {
  portrait: '5 Letters/2 Lines',
  landscape: '4 Letters/2 Lines',
  dp20: '7 Letters/1 Line',
};

/** A pause in typing this long sends the name (core-protocol.md: once per pause, not per key stroke). */
export const NAME_PAUSE_MS = 500;

interface KeySettingsProps {
  /** The profile row the key belongs to (`State.selected_profile`). */
  profileIndex: number;
  profile: ProfileView;
  editor: KeyEditor;
  limit: KeyNameLimitKind | null;
  /** An operation runs or nothing is editable: every control is off. */
  disabled: boolean;
  /** A command waits for its reply: the buttons and boxes wait too; the name box keeps taking text. */
  pending?: boolean;
  send: (command: KeySettingCommand) => void;
  /** Sends a name; a `refused` reply (an operation started meanwhile) puts the text back on hold. */
  sendText: (edit: RenameKey) => Promise<Reply>;
  pendingEdits: PendingEdits;
}

/** The key settings of the selected slot (feature checklist K1 to K9): name, colour and the two options. */
export function KeySettings({
  profileIndex, profile, editor, limit, disabled, pending = false, send, sendText, pendingEdits,
}: KeySettingsProps) {
  const key = profile.keys.find((k) => k.slot === editor.slot) ?? null;
  const exists = editor.exists && key !== null;
  const off = !exists; // Tk: an empty slot shows its options off and unchecked (`_show_empty_slot`).
  return (
    <fieldset className="key-settings" disabled={disabled} aria-label="Key settings">
      <legend>{key?.number != null ? `Key ${key.number}` : 'Key'} settings</legend>
      <KeyNameBox key={`${profileIndex}:${editor.slot}`} profileIndex={profileIndex} slot={editor.slot}
        text={editor.name_text} limit={limit} exists={exists}
        disabled={disabled} sendText={sendText} pendingEdits={pendingEdits} />
      {!exists && <p className="key-hint">Type a name to make a key here.</p>}
      <Button className="btn" focusableWhenDisabled disabled={off || pending} onClick={() => send({ name: 'remove_key' })}>
        Remove key
      </Button>
      <Toggle readOnly={pending} disabled={off} label="Custom key color" checked={key?.color != null}
        onChange={(enabled) => send({ name: 'set_key_custom_color', enabled })} />
      <ColorSetting pending={pending} label="Key color" title={`Key color for ${key?.name ?? ''}`}
        color={key?.color ?? profile.bg_color} disabled={disabled || off}
        onApply={(color) => send({ name: 'set_key_color', color })} />
      <Toggle readOnly={pending} disabled={off} label="Press any key to abort" checked={key?.allow_abort ?? false}
        onChange={(value) => send({ name: 'set_allow_abort', value })} />
      <Toggle readOnly={pending} disabled={off} label="Disable auto-repeat" checked={key?.dont_repeat ?? false}
        onChange={(value) => send({ name: 'set_dont_repeat', value })} />
    </fieldset>
  );
}

interface NameBoxProps {
  profileIndex: number;
  slot: number;
  /** The core's text for the box (`KeyEditor.name_text`). */
  text: string;
  /** The hint; a 2020 (`dp20`) has one line, and the key keeps its own line 2 (B50). */
  limit: KeyNameLimitKind | null;
  exists: boolean;
  disabled: boolean;
  sendText: (edit: RenameKey) => Promise<Reply>;
  pendingEdits: PendingEdits;
}

/**
 * The key name box. It sends `rename_key` after a pause in typing, on Enter (one line) and when it
 * loses focus. Until then the text is a held edit: the page sends it before its next command and
 * with a flush. The box shows what the user typed; the core cleans it (printable ASCII, 7 per line).
 */
function KeyNameBox({ profileIndex, slot, text, limit, exists, disabled, sendText, pendingEdits }: NameBoxProps) {
  const oneLine = limit === 'dp20';
  const [draft, setDraft] = useState(text);
  const id = useId();
  const held = useRef<RenameKey | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const focused = useRef(false);
  const disabledNow = useRef(disabled);
  disabledNow.current = disabled;

  const take = useCallback((): RenameKey | null => {
    clearTimeout(timer.current);
    timer.current = undefined;
    const edit = held.current;
    held.current = null;
    return edit;
  }, []);

  useEffect(() => pendingEdits.register(take), [pendingEdits, take]);
  useEffect(() => () => clearTimeout(timer.current), []);
  // Follow the core's text (another key command, a reload) unless the user is typing or holds an edit.
  useEffect(() => {
    if (!held.current && !focused.current) setDraft(text);
  }, [text]);

  const sendHeld = useCallback(() => {
    // While an operation runs the edit stays held: the core asks for it with its flush.
    if (disabledNow.current) return;
    const edit = take();
    if (!edit) return;
    void sendText(edit).then((reply) => {
      // The core took an operation just before this text (the shell's close, say): hold it again
      // for that operation's flush, or for the next pause once the operation ends. Newer text wins.
      if (reply.error?.code === 'refused' && !held.current) held.current = edit;
    });
  }, [take, sendText]);

  // An operation ended or editing came back: send what is still held.
  // Only a change of `disabled` re-arms the pause; a parent render (a new `sendHeld`) must not.
  useEffect(() => {
    if (disabled || !held.current) return;
    clearTimeout(timer.current);
    timer.current = setTimeout(sendHeld, NAME_PAUSE_MS);
  }, [disabled]);

  function change(value: string): void {
    const next = oneLine ? value.replace(/[\r\n]/g, '') : value;
    setDraft(next);
    held.current = { name: 'rename_key', profile: profileIndex, slot, text: next };
    clearTimeout(timer.current);
    timer.current = setTimeout(sendHeld, NAME_PAUSE_MS);
  }

  const common = {
    id: `${id}-box`,
    className: 'key-name-box',
    value: draft,
    disabled,
    spellCheck: false,
    autoComplete: 'off',
    'aria-describedby': `${id}-hint ${id}-fit`,
    onFocus: () => { focused.current = true; },
    onBlur: () => { focused.current = false; sendHeld(); },
  };
  return (
    <div className="key-name">
      <label htmlFor={`${id}-box`}>Key name</label>
      {oneLine ? (
        <input {...common} onChange={(e) => change(e.target.value)}
          onKeyDown={(e) => { if (e.key === 'Enter') sendHeld(); }} />
      ) : (
        <textarea {...common} rows={2} onChange={(e) => change(e.target.value)} />
      )}
      <small id={`${id}-hint`} className="key-name-hint">{limit ? KEY_NAME_HINTS[limit] : ''}</small>
      <small id={`${id}-fit`} className="key-name-fit" aria-live="polite">
        {nameFit(draft, limit, exists)}
      </small>
    </div>
  );
}

/**
 * What the core will store for `draft` (edge cases KY-3, KY-4, KY-28): characters per line out of 7,
 * a warning past the hint's letters, the cleaned name when cleaning changes it, and why an
 * empty line 1 changes nothing.
 */
export function nameFit(draft: string, limit: KeyNameLimitKind | null, exists: boolean): string {
  const oneLine = limit === 'dp20';
  const cleaned = cleanKeyName(draft);
  const lines = oneLine ? cleaned.slice(0, 1) : cleaned;
  if (!lines[0]) return exists ? 'Line 1 is empty, so the name stays. Use Remove key to empty the slot.' : '';
  const parts = [lines.map((line) => `${line.length}/${KEY_NAME_MAX_CHARS}`).join(' · ')];
  if (draft.replaceAll('\r', '').split('\n').length > lines.length) parts.push('only 2 lines are kept');
  if (limit && lines.some((line) => line.length > KEY_NAME_HINT_LETTERS[limit])) parts.push('may not fit on the OLED');
  const typed = draft.replaceAll('\r', '').split('\n').slice(0, lines.length);
  if (typed.some((line, i) => line !== lines[i])) parts.push(`saved as "${lines.filter(Boolean).join(' / ')}"`);
  return parts.join(' · ');
}
