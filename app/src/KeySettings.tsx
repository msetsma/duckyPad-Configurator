import { Button as UiButton } from '@ui-sdk/react/button';
import { useEffect, useId, useRef, useState, type KeyboardEvent } from 'react';
import { Button } from './Button';
import type {
  DeviceModel, KeyEditor, KeyNameLimitKind, KeyView, ProfileView, RemoveKey, RenameKey, SetAllowAbort, SetDontRepeat,
  SetHalfstep, SetKeyColor, SetKeyCustomColor,
} from './generated/core-protocol';
import { channelCaption, ENCODER_SLOTS, isChannel, isEncoder, switchCaption } from './keyGrid';
import { cleanKeyName, KEY_NAME_HINT_LETTERS } from './keyName';
import { ColorSetting, Toggle } from './ProfileSettings';

export type KeySettingCommand = RemoveKey | SetKeyColor | SetKeyCustomColor | SetAllowAbort | SetDontRepeat;

/** What the selected slot is. Each kind has its own heading and fields; a knob has no light, so it takes no colour. */
type SlotKind = 'key' | 'knob' | 'channel';

interface SlotHead {
  kind: SlotKind;
  title: string;
  sub: string;
}

const KNOB_ACTIONS = ['turn right', 'turn left', 'press'] as const;

/** The heading of the selected slot: a key by its file number, a knob action by its knob, a channel by its module. */
function slotHead(slot: number, model: DeviceModel, key: KeyView | null, page: number): SlotHead {
  const name = key ? [key.name, key.name_line2].filter(Boolean).join(' / ') || '(no name)' : 'Empty';
  if (isEncoder(slot)) {
    const offset = slot - ENCODER_SLOTS.first;
    const upper = offset < 3;
    return { kind: 'knob', title: `${upper ? 'Upper' : 'Lower'} knob, ${KNOB_ACTIONS[offset % 3]}`, sub: `RE${upper ? 1 : 2} · ${name}` };
  }
  if (isChannel(slot)) return { kind: 'channel', title: `Module ${page + 1}, ${channelCaption(slot)}`, sub: name };
  return { kind: 'key', title: switchCaption(slot, model, key ?? undefined), sub: name };
}

interface KeySettingsProps {
  /** The profile row the key belongs to (`State.selected_profile`). */
  profileIndex: number;
  profile: ProfileView;
  editor: KeyEditor;
  model: DeviceModel;
  /** The shown expansion module (`State.expansion_page`). */
  page: number;
  limit: KeyNameLimitKind | null;
  /** An operation runs or nothing is editable: every control is off. */
  disabled: boolean;
  /** A command waits for its reply: the buttons and boxes wait too; the name boxes keep taking text. */
  pending?: boolean;
  /** Text the page has not handed to the core yet, or text on its way: the boxes keep what the user typed. */
  stale?: boolean;
  send: (command: KeySettingCommand | SetHalfstep) => void;
  /** The name changed: the page's text sender sends it after a pause in typing, or before the next command. */
  onText: (edit: RenameKey) => void;
  /** Send the pending text now (Enter in the last line, a box losing focus). */
  sendNow: () => void;
  /** The inspector's Script tab: only the heading and the options, beside the script. */
  scriptView?: boolean;
}

/**
 * The selected slot's settings (feature checklist K1 to K9): its heading with Remove key, the name, the colour and the
 * two options. A knob action shows its knob's sensitivity in place of the colour. On the inspector's Script tab
 * (`scriptView`) the rest hides but stays mounted, so the name boxes keep their drafts.
 */
export function KeySettings({
  profileIndex, profile, editor, model, page, limit, disabled, pending = false, stale = false, send, onText, sendNow,
  scriptView = false,
}: KeySettingsProps) {
  const key = profile.keys.find((k) => k.slot === editor.slot) ?? null;
  const exists = editor.exists && key !== null;
  const off = !exists; // An empty slot shows its options off and unchecked.
  const head = slotHead(editor.slot, model, exists ? key : null, page);
  const upperKnob = editor.slot < ENCODER_SLOTS.first + 3;
  return (
    <fieldset className="key-settings" disabled={disabled} aria-label="Key settings">
      <div className="slot-head">
        <SlotMark kind={head.kind} keyView={exists ? key : null} />
        <div className="slot-title">
          <h3>{head.title}</h3>
          <p>{head.sub}</p>
        </div>
        <UiButton render={<Button tier="danger" icon="trash" className="small" hidden={scriptView} />} focusableWhenDisabled
          disabled={off || pending} onClick={() => send({ name: 'remove_key' })}>
          Remove key
        </UiButton>
      </div>
      <KeyNameBox key={`${profileIndex}:${editor.slot}`} profileIndex={profileIndex} slot={editor.slot}
        text={editor.name_text} limit={limit} lines={limit === 'dp20' || head.kind === 'knob' ? 1 : 2} exists={exists}
        disabled={disabled} stale={stale} hidden={scriptView} onText={onText} sendNow={sendNow} />
      {!exists && <p className="key-hint" hidden={scriptView}>Type a name to make a key here.</p>}
      {head.kind === 'knob' ? (
        <div className="setting-rows" hidden={scriptView}>
          <Toggle readOnly={pending} label={`Increase ${upperKnob ? 'upper' : 'lower'} encoder sensitivity`}
            hint="Only for smooth encoders" checked={upperKnob ? profile.upper_halfstep : profile.lower_halfstep}
            onChange={(value) => send({
              name: 'set_halfstep',
              upper: upperKnob ? value : profile.upper_halfstep,
              lower: upperKnob ? profile.lower_halfstep : value,
            })} />
          <p className="key-hint">Knobs have no light, so their actions take no color.</p>
        </div>
      ) : (
        <div className="setting-rows" hidden={scriptView}>
          <div className="setting-row">
            <Toggle readOnly={pending} disabled={off} label="Custom key color" checked={key?.color != null}
              onChange={(enabled) => send({ name: 'set_key_custom_color', enabled })} />
            <ColorSetting pending={pending} label="Key color" title={`Key color for ${key?.name ?? ''}`}
              color={key?.color ?? profile.bg_color} disabled={disabled || off}
              onApply={(color) => send({ name: 'set_key_color', color })} />
          </div>
        </div>
      )}
      <div className="key-options">
        <Toggle readOnly={pending} disabled={off} label="Press any key to abort" checked={key?.allow_abort ?? false}
          onChange={(value) => send({ name: 'set_allow_abort', value })} />
        <Toggle readOnly={pending} disabled={off} label="Disable auto-repeat" checked={key?.dont_repeat ?? false}
          onChange={(value) => send({ name: 'set_dont_repeat', value })} />
      </div>
    </fieldset>
  );
}

/** A small picture of the slot: the key cap in its colours with its label, a dashed cap when empty, or a knob. */
function SlotMark({ kind, keyView }: { kind: SlotKind; keyView: KeyView | null }) {
  if (kind === 'knob') return <span className="slot-mark knob" aria-hidden="true" />;
  if (!keyView) return <span className="slot-mark empty" aria-hidden="true" />;
  return (
    <span className="slot-mark" aria-hidden="true" style={{ backgroundColor: keyView.background, color: keyView.foreground }}>
      {keyView.label}
    </span>
  );
}

interface NameBoxProps {
  profileIndex: number;
  slot: number;
  /** The core's text for the name (`KeyEditor.name_text`), line 2 after a line break. */
  text: string;
  /** The hint; a 2020 (`dp20`) has one line, and the key keeps its own line 2 (B50). */
  limit: KeyNameLimitKind | null;
  /** The lines shown: 1 on a 2020 and for a knob action (the pad shows only its line 1), else 2. */
  lines: 1 | 2;
  exists: boolean;
  disabled: boolean;
  stale: boolean;
  hidden: boolean;
  onText: (edit: RenameKey) => void;
  sendNow: () => void;
}

type NameLines = readonly [string, string];

function splitName(text: string): NameLines {
  const [line1 = '', line2 = ''] = text.replaceAll('\r', '').split('\n');
  return [line1, line2];
}

/** The text for `rename_key`. A 2020 sends line 1 only; elsewhere a hidden line 2 goes back as the core gave it. */
function joinName([line1, line2]: NameLines, limit: KeyNameLimitKind | null): string {
  return limit === 'dp20' || !line2 ? line1 : `${line1}\n${line2}`;
}

/**
 * The key name, one box per line, each with its letter counter. Each change goes to the page's text sender
 * (`editor/textSender.ts`), which sends `rename_key` after a pause in typing and before the next command, and hands it
 * to the core's flush. Enter moves to line 2, and in the last line sends the name at once; so does a box losing
 * focus. The boxes show what the user typed; the core cleans it (printable ASCII, 7 per line).
 */
function KeyNameBox({ profileIndex, slot, text, limit, lines, exists, disabled, stale, hidden, onText, sendNow }: NameBoxProps) {
  const [draft, setDraft] = useState(() => splitName(text));
  const id = useId();
  const focused = useRef(false);
  const second = useRef<HTMLInputElement>(null);
  const letters = limit ? KEY_NAME_HINT_LETTERS[limit] : null;

  // Follow the core's text (another key command, a reload) unless the user is typing or text is on its way.
  useEffect(() => {
    if (!stale && !focused.current) setDraft(splitName(text));
  }, [text, stale]);

  function change(line: 0 | 1, value: string): void {
    const next: NameLines = line === 0 ? [value, draft[1]] : [draft[0], value];
    setDraft(next);
    onText({ name: 'rename_key', profile: profileIndex, slot, text: joinName(next, limit) });
  }

  function onKeyDown(line: 0 | 1, event: KeyboardEvent<HTMLInputElement>): void {
    if (event.key !== 'Enter') return;
    if (line === 0 && lines === 2) second.current?.focus();
    else sendNow();
  }

  const box = (line: 0 | 1) => (
    <span className="name-line">
      <input ref={line === 1 ? second : undefined} id={`${id}-${line}`} value={draft[line]} disabled={disabled}
        spellCheck={false} autoComplete="off" aria-label={line === 0 ? 'Key name' : 'Key name line 2'}
        aria-describedby={`${id}-hint ${id}-count${line} ${id}-fit`} placeholder={line === 1 ? 'Line 2' : undefined}
        onFocus={() => { focused.current = true; }} onBlur={() => { focused.current = false; sendNow(); }}
        onChange={(e) => change(line, e.target.value)} onKeyDown={(e) => onKeyDown(line, e)} />
      <small id={`${id}-count${line}`} className="name-count"
        data-over={letters !== null && draft[line].length > letters ? '' : undefined}>
        {letters === null ? draft[line].length : `${draft[line].length}/${letters}`}
      </small>
    </span>
  );
  return (
    <div className="key-name" hidden={hidden}>
      <div className="setting-label">
        <label htmlFor={`${id}-0`}>Name on the pad</label>
        <small id={`${id}-hint`}>{letters === null ? '' : nameHint(letters, lines)}</small>
      </div>
      <div className="name-lines" data-lines={lines}>
        {box(0)}
        {lines === 2 && box(1)}
      </div>
      <small id={`${id}-fit`} className="key-name-fit" aria-live="polite">
        {nameFit(joinName(draft, limit), limit, exists)}
      </small>
    </div>
  );
}

function nameHint(letters: number, lines: 1 | 2): string {
  return `${letters} letters, ${lines === 1 ? '1 line' : '2 lines'}`;
}

/**
 * What the core will store for `draft` beyond the counters (edge cases KY-3, KY-4, KY-28): a warning past the hint's
 * letters, the cleaned name when cleaning changes it, and why an empty line 1 changes nothing.
 */
export function nameFit(draft: string, limit: KeyNameLimitKind | null, exists: boolean): string {
  const oneLine = limit === 'dp20';
  const cleaned = cleanKeyName(draft);
  const lines = oneLine ? cleaned.slice(0, 1) : cleaned;
  if (!lines[0]) return exists ? 'Line 1 is empty, so the name stays. Use Remove key to empty the slot.' : '';
  const parts: string[] = [];
  if (limit && lines.some((line) => line.length > KEY_NAME_HINT_LETTERS[limit])) parts.push('May not fit on the OLED');
  const typed = draft.replaceAll('\r', '').split('\n').slice(0, lines.length);
  if (typed.some((line, i) => line !== (lines[i] ?? ''))) parts.push(`Saved as "${lines.filter(Boolean).join(' / ')}"`);
  return parts.join('. ');
}
