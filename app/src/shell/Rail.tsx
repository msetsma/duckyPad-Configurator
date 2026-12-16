// F24 B2 (direction D): the rooms rail. Edit holds the profiles and the editor; Device the pads, their copies, firmware
// and backups; Settings the app's own options. The room is page state (`Frame`); nothing here sends a command.
import { Icon, type IconName } from '../icons';

export type Room = 'edit' | 'device' | 'settings';

const ROOMS: readonly { room: Room; label: string; icon: IconName }[] = [
  { room: 'edit', label: 'Edit profiles', icon: 'edit' },
  { room: 'device', label: 'Device', icon: 'device' },
  { room: 'settings', label: 'Settings', icon: 'settings' },
];

interface RailProps {
  room: Room;
  onRoom: (room: Room) => void;
  /** A room with news (a firmware or app update) carries a dot. */
  news: ReadonlySet<Room>;
}

export function Rail({ room, onRoom, news }: RailProps) {
  const button = ({ room: to, label, icon }: (typeof ROOMS)[number]) => (
    <button key={to} type="button" className="rail-btn" aria-label={news.has(to) ? `${label} (update available)` : label} title={label}
      aria-current={room === to ? 'page' : undefined} onClick={() => onRoom(to)}>
      <Icon name={icon} />
      {news.has(to) && <span className="update-dot" aria-hidden="true" />}
    </button>
  );
  return (
    <nav className="rail" aria-label="Rooms">
      {ROOMS.slice(0, 2).map(button)}
      <span className="spacer" />
      {button(ROOMS[2])}
    </nav>
  );
}
