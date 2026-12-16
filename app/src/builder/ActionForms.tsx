// F19: one form per action kind. Each edits its `Action` and hands the whole new value to `onChange`; the names it
// offers come from the compiler (`Keywords`), the labels from the tables below (a name without one shows as itself).
import { useState, type ReactNode } from 'react';
import type { Keywords } from '../generated/core-protocol';
import { Toggle } from '../ProfileSettings';
import { DELAY_MAX, MODIFIERS, MOUSE_RANGE,type Action, type MouseAction } from './actions';
import { isModifier, recordKey } from './keyRecorder';

const MEDIA_LABELS: Record<string, string> = {
  MK_VOLUP: 'Volume up', MK_VOLDOWN: 'Volume down', MK_MUTE: 'Mute', MK_PP: 'Play or pause', MK_NEXT: 'Next track',
  MK_PREV: 'Previous track', MK_STOP: 'Stop', MK_EJECT: 'Eject',
};

const MOUSE_LABELS: Record<string, string> = {
  LMOUSE: 'Left click', RMOUSE: 'Right click', MMOUSE: 'Middle click', BMOUSE: 'Back', FMOUSE: 'Forward',
};

/** The compiler's `names` as options: the labelled ones in the table's order, then any other under its own name. */
function options(names: readonly string[], labels: Record<string, string>): { value: string; label: string }[] {
  const known = Object.keys(labels).filter((name) => names.includes(name));
  return [...known, ...names.filter((name) => !(name in labels))].map((name) => ({ value: name, label: labels[name] ?? name }));
}

export interface FormProps<A extends Action> {
  action: A;
  keywords: Keywords;
  disabled: boolean;
  onChange: (action: Action) => void;
}

const Row = ({ label, children }: { label: string; children: ReactNode }) => (
  <><span className="builder-field">{label}</span><div className="builder-value">{children}</div></>
);

/** A row of toggle buttons; `pressed` says which are on. */
function Picks({ label, options, pressed, disabled, onPick }: {
  label: string; options: readonly { value: string; label: string }[]; pressed: (value: string) => boolean;
  disabled: boolean; onPick: (value: string) => void;
}) {
  return (
    <div className="picks" role="group" aria-label={label}>
      {options.map((option) => (
        <button key={option.value} type="button" className="pick" aria-pressed={pressed(option.value)} disabled={disabled}
          onClick={() => onPick(option.value)}>{option.label}</button>
      ))}
    </div>
  );
}

const toNumber = (text: string) => (text.trim() === '' ? Number.NaN : Number(text));

function NumberBox({ label, value, min, max, disabled, onChange }: {
  label: string; value: number; min: number; max?: number; disabled: boolean; onChange: (value: number) => void;
}) {
  return (
    <input className="builder-input number" type="number" aria-label={label} value={Number.isNaN(value) ? '' : value}
      min={min} max={max} step={1} disabled={disabled} onChange={(event) => onChange(toNumber(event.target.value))} />
  );
}

export function ShortcutForm({ action, keywords, disabled, onChange }: FormProps<Extract<Action, { kind: 'shortcut' }>>) {
  const [listening, setListening] = useState(false);
  const [missed, setMissed] = useState(false);
  const mods = MODIFIERS.filter((m) => keywords.modifiers.includes(m.name));
  const face = action.key === null ? '?' : action.key.length === 1 ? action.key.toUpperCase() : action.key;
  const note = listening ? 'Press a key' : missed ? 'That key has no duckyScript name' : action.key ? 'Click it to record another key' : 'Click it, then press a key';
  return (
    <>
      <Row label="Hold">
        <Picks label="Modifiers" options={mods.map((m) => ({ value: m.name, label: m.label }))} disabled={disabled}
          pressed={(name) => action.mods.includes(name)}
          onPick={(name) => onChange({ ...action, mods: action.mods.includes(name) ? action.mods.filter((m) => m !== name) : [...action.mods, name] })} />
      </Row>
      <Row label="Then press">
        <button type="button" className="key-well" data-listening={listening ? '' : undefined} disabled={disabled}
          aria-label={listening ? 'Key to press: waiting for a key' : `Key to press: ${action.key ?? 'none'}`}
          onClick={() => { setListening(!listening); setMissed(false); }} onBlur={() => setListening(false)}
          onKeyDown={(event) => {
            if (!listening) return;
            // Escape cancels and Tab or Shift Tab leaves, keeping the key (B198); the named key list offers ESC and TAB.
            // With Ctrl, Alt or Win held (or Shift Escape) the key is recorded.
            const bare = !event.ctrlKey && !event.altKey && !event.metaKey;
            if (bare && (event.key === 'Tab' || (event.key === 'Escape' && !event.shiftKey))) {
              // Escape cancels only the recording, not the dialog around the builder (F24: the "Add an action" dialog).
              if (event.key === 'Escape') { event.preventDefault(); event.stopPropagation(); }
              setListening(false);
              return;
            }
            event.preventDefault();
            const recorded = recordKey(event.nativeEvent, keywords);
            if (isModifier(event.key)) return; // wait for the key held with it
            setListening(false);
            setMissed(!recorded);
            if (recorded) onChange({ ...action, key: recorded.key, mods: recorded.mods.length ? recorded.mods : action.mods });
          }}>
          {listening ? 'Press a key' : face}
        </button>
        <span className="builder-note" aria-live="polite">{note}</span>
      </Row>
      <Row label="Or pick">
        <select className="builder-input" aria-label="Named key" disabled={disabled}
          value={action.key !== null && keywords.keys.includes(action.key) ? action.key : ''}
          onChange={(event) => onChange({ ...action, key: event.target.value || null })}>
          <option value="">A named key...</option>
          {keywords.keys.map((name) => <option key={name} value={name}>{name}</option>)}
        </select>
      </Row>
    </>
  );
}

export function TextForm({ action, disabled, onChange, label }: FormProps<Extract<Action, { kind: 'text' | 'oled' }>> & { label: string }) {
  return (
    <>
      <Row label={action.kind === 'text' ? 'Type' : 'Show'}>
        <input className="builder-input" aria-label={label} value={action.text} disabled={disabled} spellCheck={false}
          onChange={(event) => onChange({ ...action, text: event.target.value })} />
      </Row>
      {action.kind === 'text' && (
        <Row label="">
          <Toggle label="Press Enter after" checked={action.enter} readOnly={disabled}
            onChange={(enter) => onChange({ ...action, enter })} />
        </Row>
      )}
    </>
  );
}

export function MediaForm({ action, keywords, disabled, onChange }: FormProps<Extract<Action, { kind: 'media' }>>) {
  return (
    <Row label="Key">
      <Picks label="Media key" options={options(keywords.media_keys, MEDIA_LABELS)}
        pressed={(name) => action.key === name} disabled={disabled} onPick={(key) => onChange({ ...action, key })} />
    </Row>
  );
}

const MOUSE_MOVES: Record<'move' | 'scroll', { label: string; start: MouseAction }> = {
  move: { label: 'Move', start: { do: 'move', x: 10, y: 0 } },
  scroll: { label: 'Scroll', start: { do: 'scroll', lines: -1 } },
};

export function MouseForm({ action, keywords, disabled, onChange }: FormProps<Extract<Action, { kind: 'mouse' }>>) {
  const { mouse } = action;
  const choices = [
    ...options(keywords.mouse_buttons, MOUSE_LABELS),
    ...Object.entries(MOUSE_MOVES).map(([value, move]) => ({ value, label: move.label })),
  ];
  const picked = mouse.do === 'click' ? mouse.button : mouse.do;
  const set = (next: MouseAction) => onChange({ ...action, mouse: next });
  const range = { min: -MOUSE_RANGE, max: MOUSE_RANGE, disabled };
  return (
    <>
      <Row label="Do">
        <Picks label="Mouse action" options={choices} pressed={(value) => value === picked} disabled={disabled}
          onPick={(value) => set(value === 'move' || value === 'scroll' ? MOUSE_MOVES[value].start : { do: 'click', button: value })} />
      </Row>
      {mouse.do === 'move' && (
        <Row label="By">
          <NumberBox label="Right" value={mouse.x} {...range} onChange={(x) => set({ ...mouse, x })} />
          <NumberBox label="Down" value={mouse.y} {...range} onChange={(y) => set({ ...mouse, y })} />
          <span className="builder-note">right, down ({-MOUSE_RANGE} to {MOUSE_RANGE})</span>
        </Row>
      )}
      {mouse.do === 'scroll' && (
        <Row label="Lines">
          <NumberBox label="Lines" value={mouse.lines} {...range} onChange={(lines) => set({ ...mouse, lines })} />
          <span className="builder-note">up is more than 0</span>
        </Row>
      )}
    </>
  );
}

export function DelayForm({ action, disabled, onChange }: FormProps<Extract<Action, { kind: 'delay' }>>) {
  return (
    <Row label="Wait">
      <NumberBox label="Milliseconds" value={action.ms} min={0} max={DELAY_MAX} disabled={disabled} onChange={(ms) => onChange({ ...action, ms })} />
      <span className="builder-note">milliseconds</span>
    </Row>
  );
}

export function ProfileForm({ action, disabled, onChange, profiles }: FormProps<Extract<Action, { kind: 'profile' }>> & {
  profiles: readonly string[];
}) {
  const { to } = action;
  // A script may name a profile the list no longer has; it stays a choice.
  const names = to.go === 'to' && !profiles.includes(to.name) ? [to.name, ...profiles] : profiles;
  return (
    <Row label="Go to">
      <select className="builder-input" aria-label="Profile to go to" disabled={disabled}
        value={to.go === 'to' ? `to:${to.name}` : to.go}
        onChange={(event) => {
          const value = event.target.value;
          onChange({ ...action, to: value === 'next' || value === 'prev' ? { go: value } : { go: 'to', name: value.slice(3) } });
        }}>
        {names.map((name) => <option key={name} value={`to:${name}`}>{name}</option>)}
        <option value="next">Next profile</option>
        <option value="prev">Previous profile</option>
      </select>
    </Row>
  );
}
