import type { ReactNode } from 'react';
// F24 B2 (direction D): the rooms rail. Edit holds the profiles and the editor; Device the pads, their copies, firmware
// and backups; Settings the app's own options. The room is page state (`Frame`); nothing here sends a command.
import { Icon, type IconName } from '../icons';

export type Room = 'edit' | 'device' | 'settings';

// Owner issue 19: the tooltip says what each room holds, so Device (the duckyPad's own things) and Settings (the
// app's) never read as two kinds of settings.
const ROOMS: readonly { room: Room; label: string; icon: IconName; title: string }[] = [
  { room: 'edit', label: 'Edit profiles', icon: 'edit', title: 'Edit profiles: the profiles, their keys and scripts' },
  { room: 'device', label: 'Device', icon: 'device', title: 'Device: your duckyPad, its copies, firmware and backups' },
  { room: 'settings', label: 'Settings', icon: 'settings', title: 'Settings: how this app looks and behaves' },
];

interface RailProps {
  room: Room;
  onRoom: (room: Room) => void;
  /** A room with news (a firmware or app update) carries a dot. */
  news: ReadonlySet<Room>;
  /** Owner round 2, item 54: the Customize layout menu, over the Settings button. */
  layout?: ReactNode;
}

export function Rail({ room, onRoom, news, layout }: RailProps) {
  const button = ({ room: to, label, icon, title }: (typeof ROOMS)[number]) => (
    <button key={to} type="button" className="rail-btn" aria-label={news.has(to) ? `${label} (update available)` : label} title={title}
      aria-current={room === to ? 'page' : undefined} onClick={() => onRoom(to)}>
      <Icon name={icon} />
      {news.has(to) && <span className="update-dot" aria-hidden="true" />}
    </button>
  );
  return (
    <nav className="rail" aria-label="Rooms">
      {ROOMS.slice(0, 2).map(button)}
      <span className="spacer" />
      {layout}
      {button(ROOMS[2])}
    </nav>
  );
}
