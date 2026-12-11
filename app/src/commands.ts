// F20: the page's commands as one registry. The More menu draws its items from it and the command palette lists all
// of it, so a palette entry runs the handler its control runs and is off exactly when that control is.
import type { Command, OpenLink, Reply, State } from './generated/core-protocol';
import { undoLabel } from './keyUndo';
import { hasModules } from './shortcuts';
import { ZOOM_STEPS, type Zoom } from './zoom';

/** The resource links (A9 to A13) and the 2020's duckyPad Pro link (G13), in menu order. */
const RESOURCE_LINKS: readonly [OpenLink['link'], string][] = [
  ['user_manual', 'User Manual'],
  ['autoswitcher', 'Profile Autoswitcher'],
  ['discord', 'Discord Chatroom'],
  ['troubleshooting', 'Troubleshooting'],
  ['store', 'Accessories & Upgrades'],
  ['duckypad_pro', 'Check out duckyPad Pro'],
];

/** The dialog the More menu has open; one at a time. */
export type MenuDialog = 'export' | 'shortcuts' | 'settings' | { update: string } | null;

/** Where a command's control lives. The More menu shows the first five, a separator between each. */
export type CommandSection = 'transfer' | 'stdlib' | 'links' | 'update' | 'app' | 'device' | 'profile' | 'view';

export const MENU_SECTIONS: readonly CommandSection[] = ['transfer', 'stdlib', 'links', 'update', 'app'];

export interface PageCommand {
  readonly id: string;
  readonly label: string;
  readonly section: CommandSection;
  /** The shortcut, as the shortcut sheet writes it (`SHORTCUT_LIST`). */
  readonly keys?: string;
  readonly disabled: boolean;
  readonly run: () => void;
}

export interface CommandContext {
  readonly state: State;
  /** An operation runs or a reply is due: no command may go out. */
  readonly locked: boolean;
  /** The core asks a question. */
  readonly asking: boolean;
  readonly send: (command: Command) => Promise<Reply | null>;
  /** The core's newest state; after a reply it holds the state that reply caused (client rule 4). */
  readonly latest: () => State | null;
  readonly openDialog: (dialog: MenuDialog) => void;
  /** Show the result of the stdlib fetch about to start. */
  readonly expectFetch: () => void;
  readonly zoom: Zoom;
}

/** Every command of the page, in the More menu's order first. */
export function pageCommands(ctx: CommandContext): readonly PageCommand[] {
  return [...menuCommands(ctx), ...deviceCommands(ctx), ...profileCommands(ctx), ...viewCommands(ctx)];
}

function menuCommands({ state, locked, send, latest, openDialog, expectFetch }: CommandContext): PageCommand[] {
  const fetching = !!state.stdlib_fetch?.running;
  const update = state.app_update;
  const open = (link: OpenLink['link']) => () => void send({ name: 'open_link', link });
  const folder = (name: 'backups' | 'logs') => () => void send({ name: 'open_app_folder', folder: name });

  async function importProfile(): Promise<void> {
    const before = state.profile_names.length;
    const reply = await send({ name: 'import_profile' });
    const after = reply?.ok ? latest()?.profile_names : null;
    // PR-19 (owner 6.4): select the imported profile, which the core adds at the end.
    if (after && after.length === before + 1) await send({ name: 'select_profile', index: after.length - 1 });
  }

  return [
    { id: 'import', section: 'transfer', label: 'Import profile...', disabled: locked || !state.editable, run: () => void importProfile() },
    { id: 'export', section: 'transfer', label: 'Export profiles...', disabled: locked || !state.editable || state.profile_names.length === 0,
      run: () => openDialog('export') },
    { id: 'backups', section: 'transfer', label: 'Backups', disabled: locked, run: folder('backups') },
    { id: 'logs', section: 'transfer', label: 'Logs', disabled: locked, run: folder('logs') },
    { id: 'fetch_stdlib', section: 'stdlib', label: fetching ? 'Fetching standard library...' : 'Fetch latest standard library',
      disabled: locked || fetching, run: () => { expectFetch(); void send({ name: 'fetch_stdlib' }); } },
    { id: 'stdlib_docs', section: 'stdlib', label: 'Standard library docs', disabled: locked, run: open('stdlib_docs') },
    ...RESOURCE_LINKS.map(([link, label]): PageCommand => ({ id: link, section: 'links', label, disabled: locked, run: open(link) })),
    ...(update ? [{ id: 'app_update', section: 'update', label: update.text, disabled: locked || !update.update_available,
      run: () => update.tag ? openDialog({ update: update.tag }) : open('releases')() } as const] : []),
    { id: 'shortcuts', section: 'app', label: 'Keyboard shortcuts', keys: '?', disabled: locked, run: () => openDialog('shortcuts') },
    { id: 'settings', section: 'app', label: 'Settings...', disabled: locked, run: () => openDialog('settings') },
  ];
}

/** The status bar's controls (`StatusBar.tsx`, `DeviceControls.tsx`, `SaveButton.tsx`). */
function deviceCommands({ state, locked, send }: CommandContext): PageCommand[] {
  const sender = (command: Command) => () => void send(command);
  return [
    { id: 'open_folder', section: 'device', label: 'Open folder', keys: 'Ctrl+O', disabled: locked, run: sender({ name: 'open_folder' }) },
    { id: 'connect', section: 'device', label: 'Connect', keys: 'Ctrl+Shift+K', disabled: locked, run: sender({ name: 'connect' }) },
    { id: 'save', section: 'device', label: 'Save', keys: 'Ctrl+S', disabled: locked || !state.editable, run: sender({ name: 'save' }) },
    { id: 'update_firmware', section: 'device', label: 'Update firmware', disabled: locked,
      run: sender({ name: 'flash_firmware', source: 'latest' }) },
    { id: 'flash_file', section: 'device', label: 'Flash a file...', disabled: locked, run: sender({ name: 'flash_firmware', source: 'file' }) },
    ...(state.fw_update.update_available
      ? [{ id: 'firmware_page', section: 'device', label: state.fw_update.text, disabled: locked,
        run: sender({ name: 'open_link', link: 'firmware_update' }) } as const]
      : []),
  ];
}

/** The profile actions menu's commands that need no dialog of its own (`ProfileActions.tsx`). */
function profileCommands({ state, locked, asking, send }: CommandContext): PageCommand[] {
  const selected = state.selected_profile;
  const off = locked || asking || !state.editable || selected === null;
  return [
    { id: 'move_up', section: 'profile', label: 'Move profile up', disabled: off || selected === 0,
      run: () => void send({ name: 'move_profile', direction: 'up' }) },
    { id: 'move_down', section: 'profile', label: 'Move profile down', disabled: off || selected === state.profile_names.length - 1,
      run: () => void send({ name: 'move_profile', direction: 'down' }) },
    { id: 'remove_profile', section: 'profile', label: 'Remove profile', disabled: off, run: () => void send({ name: 'remove_profile' }) },
  ];
}

/** The pad's own keys and the zoom. */
function viewCommands({ state, locked, send, zoom }: CommandContext): PageCommand[] {
  const modules = state.editable && !!state.profile && hasModules(state);
  const undo = state.key_undo;
  return [
    ...(undo ? [{ id: 'undo_key', section: 'view', label: undoLabel(undo), keys: 'Ctrl+Z', disabled: locked || !state.editable,
      run: () => void send({ name: 'undo_key_edit' }) } as const] : []),
    { id: 'previous_module', section: 'view', label: 'Previous expansion module', keys: '[', disabled: locked || !modules,
      run: () => void send({ name: 'turn_page', direction: 'previous' }) },
    { id: 'next_module', section: 'view', label: 'Next expansion module', keys: ']', disabled: locked || !modules,
      run: () => void send({ name: 'turn_page', direction: 'next' }) },
    { id: 'zoom_in', section: 'view', label: 'Zoom in', keys: 'Ctrl+=', disabled: zoom.factor >= ZOOM_STEPS[ZOOM_STEPS.length - 1],
      run: zoom.zoomIn },
    { id: 'zoom_out', section: 'view', label: 'Zoom out', keys: 'Ctrl+-', disabled: zoom.factor <= ZOOM_STEPS[0], run: zoom.zoomOut },
    { id: 'zoom_reset', section: 'view', label: 'Default zoom', keys: 'Ctrl+0', disabled: !zoom.chosen, run: zoom.reset },
  ];
}
