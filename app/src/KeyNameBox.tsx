// The key's name boxes (K1 to K4), in the key strip of the editor (F24 B2, `shell/KeyStrip.tsx`).
import { useEffect, useId, useRef, useState, type KeyboardEvent } from 'react';
import type { KeyNameLimitKind, RenameKey } from './generated/core-protocol';
import { cleanKeyName, KEY_NAME_HINT_LETTERS } from './keyName';

export interface NameBoxProps {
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
export function KeyNameBox({ profileIndex, slot, text, limit, lines, exists, disabled, stale, hidden, onText, sendNow }: NameBoxProps) {
  const [draft, setDraft] = useState(() => splitName(text));
  const id = useId();
  const focused = useRef(false);
  const second = useRef<HTMLInputElement>(null);
  const letters = limit ? KEY_NAME_HINT_LETTERS[limit] : null;

  // Follow the core's text (another key command, a reload) unless the user is typing or text is on its way. The box
  // stays mounted when its key is made or removed (KY-6, K10): a removal empties it even with the focus in it.
  const existed = useRef(exists);
  useEffect(() => {
    const removed = existed.current && !exists;
    existed.current = exists;
    if (removed || (!stale && !focused.current)) setDraft(splitName(text));
  }, [text, stale, exists]);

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
