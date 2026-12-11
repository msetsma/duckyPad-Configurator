// F18 R6, from mockup C via D: the open profile's keys under its row in the profile list. Each key shows its
// press-script dot, its release-script square and its error count; a click selects the key, as on the pad.
import { useRef, type KeyboardEvent, type ReactNode } from 'react';
import type { KeyView, ProfileView, SelectKey, State } from './generated/core-protocol';
import { channelCaption, encoderCaption, encoderName, isChannel, isEncoder, switchCaption } from './keyGrid';

interface ProfileKeysProps {
  state: State;
  profile: ProfileView;
  disabled: boolean;
  send: (command: SelectKey) => void;
}

/** The key's place as the pad's caption shows it, and as a screen reader says it. */
function caption(state: State, key: KeyView, said = false): string {
  if (isEncoder(key.slot)) return said ? encoderName(key.slot) : encoderCaption(key.slot);
  if (isChannel(key.slot)) return `${said ? 'Module ' : 'M'}${state.expansion_page + 1} ${channelCaption(key.slot)}`;
  return switchCaption(key.slot, state.device_model, key);
}

function spoken(state: State, key: KeyView, name: string): string {
  const facts = [name, caption(state, key, true)];
  if (key.problems) facts.push(key.problems === 1 ? '1 problem' : `${key.problems} problems`);
  if (!key.has_press_script) facts.push('no press script');
  if (key.has_release_script) facts.push('has a release script');
  return facts.join(', ');
}

/** The shown slots that hold a key, a row each, then one row for the empty slots, which selects the first of them. */
export function ProfileKeys({ state, profile, disabled, send }: ProfileKeysProps) {
  const list = useRef<HTMLUListElement>(null);
  const shown = new Set(state.visible_slots);
  const keys = profile.keys.filter((key) => shown.has(key.slot));
  const held = new Set(keys.map((key) => key.slot));
  const empty = state.visible_slots.filter((slot) => !held.has(slot));
  const slots = [...keys.map((key) => key.slot), ...empty.slice(0, 1)];
  const focusSlot = state.selected_key !== null && slots.includes(state.selected_key) ? state.selected_key : slots[0];

  function select(slot: number) {
    if (!disabled) send({ name: 'select_key', slot });
  }

  function onKeyDown(event: KeyboardEvent<HTMLUListElement>) {
    const rows = [...list.current?.querySelectorAll<HTMLButtonElement>('button') ?? []];
    const at = rows.indexOf(event.target as HTMLButtonElement);
    const steps: Partial<Record<string, number>> = { ArrowUp: at - 1, ArrowDown: at + 1, Home: 0, End: rows.length - 1 };
    const next = steps[event.key];
    if (at < 0 || next === undefined || event.altKey || event.ctrlKey || event.metaKey) return;
    event.preventDefault();
    rows[Math.max(0, Math.min(rows.length - 1, next))]?.focus();
  }

  const row = (slot: number, label: string, content: ReactNode) => (
    <li key={slot}>
      <button type="button" className="key-row" aria-label={label} aria-pressed={state.selected_key === slot}
        aria-disabled={disabled || undefined} tabIndex={slot === focusSlot ? 0 : -1} onClick={() => select(slot)}>
        {content}
      </button>
    </li>
  );

  return (
    <ul ref={list} className="profile-keys" aria-label={`Keys of ${profile.name}`} onKeyDown={onKeyDown}>
      {keys.map((key) => {
        const name = key.label.replace(/\n/g, ' ').trim() || 'no name';
        return row(key.slot, spoken(state, key, name), <>
          <span className="key-row-slot">{caption(state, key)}</span>
          <span className="key-row-name">{name}</span>
          <span className="script-marks" aria-hidden="true">
            {key.problems > 0 && <b>{key.problems}</b>}
            <i className="press-mark" data-off={key.has_press_script ? undefined : ''} />
            <i className="release-mark" data-off={key.has_release_script ? undefined : ''} />
          </span>
        </>);
      })}
      {empty.length > 0 && row(empty[0], `${empty.length} empty ${empty.length === 1 ? 'key' : 'keys'}: select the first`,
        <span className="key-row-empty">+ {empty.length} empty {empty.length === 1 ? 'key' : 'keys'}</span>)}
    </ul>
  );
}
