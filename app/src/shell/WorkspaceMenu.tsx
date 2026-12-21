// Owner round 2, item 52: the navigator's head names what is open (a folder, a pad copy, a duckyPad) and its menu
// leaves it for another: Open folder (a backup is a folder too), Connect, a pad copy or a new one. Each entry is the
// command palette's command of the same id, so the palette has them all as well.
import { Menu, MenuContent, MenuItem, MenuSeparator, MenuTrigger } from '@ui-sdk/react/menu';
import type { PageCommand } from '../commands';
import type { State } from '../generated/core-protocol';
import { Icon } from '../icons';
import { connectionLine } from '../status';

/** The entries, in menu order; a null is a separator. */
const ENTRIES: readonly (string | null)[] = ['open_folder', 'connect', null, 'pad_list', 'new_pad_copy', null, 'backups', 'room_device'];

const MENU_LABELS: Readonly<Record<string, string>> = {
  open_folder: 'Open folder... (a backup too)',
  backups: 'Show backups folder',
  room_device: 'Device and pad copies',
};

/**
 * `compact`: the status bar's twin at its left end, VS Code's remote indicator: an icon only, there in every window. The
 * navigator's full-width one gives way to it in a short window, where the pad needs the height (CSS).
 */
export function WorkspaceMenu({ state, commands, compact = false }: {
  state: State; commands: readonly PageCommand[]; compact?: boolean;
}) {
  const line = connectionLine(state);
  const entries = state.git?.kind === 'repo' ? [...ENTRIES, null, 'git_commit'] : ENTRIES;
  const byId = new Map(commands.map((command) => [command.id, command]));
  return (
    <div className={compact ? 'workspace compact' : 'workspace'}>
      <Menu>
        <MenuTrigger className="workspace-trigger" aria-label={`${compact ? 'Switch' : 'Open'}: ${line.title}. Open another folder, pad copy or duckyPad`}
          title={`${line.title}${line.sub ? `\n${line.sub}` : ''}\nOpen another folder, pad copy or duckyPad`}>
          <Icon name={state.connection === 'local_dir' && !state.pad_copy ? 'folder' : 'device'} />
          {/* One line, so the pad keeps its height; the path is in the tooltip. */}
          {!compact && <span className="workspace-title">{line.title}</span>}
          <Icon name="down" />
        </MenuTrigger>
        <MenuContent className="profile-menu workspace-menu" align="start" side={compact ? 'top' : 'bottom'}>
          {entries.map((id, at) => {
            if (id === null) return <MenuSeparator key={`sep-${at}`} className="menu-separator" />;
            const command = byId.get(id);
            if (!command) return null;
            return (
              <MenuItem key={id} disabled={command.disabled} onSelect={command.run}>
                {MENU_LABELS[id] ?? command.label}{command.keys && <kbd aria-hidden="true">{command.keys}</kbd>}
              </MenuItem>
            );
          })}
        </MenuContent>
      </Menu>
    </div>
  );
}
