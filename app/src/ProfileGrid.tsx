import { Button } from '@ui-sdk/react/button';
import type { ProfileView, State, TurnPage } from './generated/core-protocol';

interface GridProps {
  state: State;
  profile: ProfileView;
  disabled: boolean;
  onPage: (direction: TurnPage['direction']) => void;
}

export function ProfileGrid({ state, profile, disabled, onPage }: GridProps) {
  const mechanical = state.visible_slots.filter((slot) => slot < 20);
  const encoders = state.visible_slots.filter((slot) => slot >= 20 && slot < 26);
  const channels = state.visible_slots.filter((slot) => slot >= 36);
  const columns = state.device_model === 'dp20' ? 3 : 4;
  const keys = new Map(profile.keys.map((key) => [key.slot, key]));

  function face(slot: number, title: string) {
    const key = keys.get(slot);
    const nameless = !key?.name?.trim();
    const dim = profile.dim_unused && nameless;
    const background = dim ? undefined : key?.background ?? profile.bg_color;
    return (
      <li key={slot} className="key-face" style={{ backgroundColor: background, color: dim ? undefined : key?.foreground }}>
        <span className="key-number">{title}</span>
        {key ? <span className="key-label">{nameless ? '(no name)' : key.label}
          {nameless && key.name_line2 && <small>{key.name_line2}</small>}
        </span> : <span className="empty-key" aria-label="Empty">+</span>}
      </li>
    );
  }

  // A quarter turn left places the rightmost portrait column on the first row.
  if (profile.landscape)
    mechanical.sort((a, b) => (b % 4 - a % 4) || (a - b));
  return (
    <div className="profile-grid">
      <section>
        <h2>{profile.name}</h2>
        <ol className="pad-keys" aria-label="Keys" style={{ gridTemplateColumns: `repeat(${profile.landscape ? 5 : columns}, 1fr)` }}>
          {mechanical.map((slot) => {
            const number = keys.get(slot)?.number ?? Math.floor(slot / 4) * columns + slot % 4 + 1;
            return face(slot, `Key ${number}`);
          })}
        </ol>
      </section>
      {encoders.length > 0 && (
        <div className="aux-keys">
          <section>
            <h3>Encoders</h3>
            <ol className="encoder-keys" aria-label="Encoders">
              {encoders.map((slot) => face(slot, `${slot < 23 ? 'Upper' : 'Lower'} · ${['Right', 'Left', 'Press'][(slot - 20) % 3]}`))}
            </ol>
          </section>
          <section>
            <div className="module-heading">
              <h3>Expansion module {state.expansion_page + 1}</h3>
              <Button className="btn" focusableWhenDisabled disabled={disabled} aria-label="Previous module" onClick={() => onPage('previous')}>‹</Button>
              <Button className="btn" focusableWhenDisabled disabled={disabled} aria-label="Next module" onClick={() => onPage('next')}>›</Button>
            </div>
            <ol className="module-keys" aria-label="Expansion channels">
              {channels.map((slot, index) => face(slot, `CH ${index + 1}`))}
            </ol>
          </section>
        </div>
      )}
    </div>
  );
}
