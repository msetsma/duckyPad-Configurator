// F20: the page's commands as one registry. The More menu and the profile menu draw their items from it and the
// command palette lists all of it, so a palette entry runs the handler its control runs and is off exactly when that
// control is.
import type { Command, OpenLink, Reply, State } from './generated/core-protocol';
import { copyCommand, pasteCommand } from './keyClipboard';
import { undoLabel } from './keyUndo';
import { importProfile } from './profileTransfer';
import type { LibraryRootSetting } from './libraryRoot';
import { padLabel } from './PadCopies';
import { deployReady } from './SaveButton';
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
export type MenuDialog = 'export' | 'shortcuts' | 'settings' | PadDialog | { update: string } | null;

/** F8 §6: the pad copy dialogs (`PadCopies.tsx`), opened from the More menu, the palette and the empty screen. */
export type PadDialog = 'pad_list' | 'new_pad_copy' | 'rename_pad_copy';

/** The profile dialog that is open (`ProfileActions.tsx`); one at a time. */
export type ProfileDialog = 'new_profile' | 'duplicate_profile' | 'rename_profile' | 'move_profile_to';

/** Where a command's control lives. The More menu shows the first five, a separator between each. */
export type CommandSection = 'pads' | 'transfer' | 'stdlib' | 'links' | 'update' | 'app' | 'device' | 'profile' | 'view';

/** The More menu's sections; the pad copies come first until F24 B3 moves them to the device view. */
export const MENU_SECTIONS: readonly CommandSection[] = ['pads', 'transfer', 'stdlib', 'links', 'update', 'app'];

export interface PageCommand {
  readonly id: string;
  readonly label: string;
  /** The label in a menu that names the profile already (the profile menu). */
  readonly menuLabel?: string;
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
  readonly openSnippets: () => void;
  readonly openDialog: (dialog: MenuDialog) => void;
  readonly openProfileDialog: (dialog: ProfileDialog) => void;
  /** Show the result of the stdlib fetch about to start. */
  readonly expectFetch: () => void;
  readonly zoom: Zoom;
  /** Settings "Profile library folder" (F8 §1), and the folder picker its Change... button opens. */
  readonly libraryRoot: LibraryRootSetting;
  readonly chooseFolder: (title: string) => Promise<string | null>;
}

/** Every command of the page; the More menu orders its sections by `MENU_SECTIONS`. */
export function pageCommands(ctx: CommandContext): readonly PageCommand[] {
  // The pad copy commands come last, so a palette search for "rename" finds Rename profile first.
  return [...menuCommands(ctx), ...deviceCommands(ctx), ...Object.values(profileCommands(ctx)), ...viewCommands(ctx),
    ...padCommands(ctx)];
}

/** F8 §6: the pad list, New pad copy and Rename pad copy, and in the palette one Open per copy in the library and the
 * two buttons of Settings "Profile library folder" (owner rule 2026-12-16: every action is in the palette too). */
function padCommands({ state, locked, send, openDialog, libraryRoot, chooseFolder }: CommandContext): PageCommand[] {
  const open = state.pad_copy?.folder;
  const library = locked || libraryRoot.busy;
  return [
    { id: 'pad_list', section: 'pads', label: 'Pad copies...', disabled: locked, run: () => openDialog('pad_list') },
    { id: 'new_pad_copy', section: 'pads', label: 'New pad copy...', disabled: locked, run: () => openDialog('new_pad_copy') },
    { id: 'rename_pad_copy', section: 'pads', label: 'Rename pad copy...', disabled: locked || !state.pad_copy,
      run: () => openDialog('rename_pad_copy') },
    ...state.pad_copies.filter((row) => row.folder !== open && row.model).map((row): PageCommand => ({
      id: `open_pad_copy:${row.folder}`, section: 'device', label: `Open pad copy: ${padLabel(row)}`, disabled: locked,
      run: () => void send({ name: 'open_pad_copy', folder: row.folder }),
    })),
    { id: 'library_folder', section: 'device', label: 'Change profile library folder...',
      disabled: library || libraryRoot.value === null,
      run: () => void chooseFolder('Profile library folder').then((path) => { if (path) libraryRoot.choose(path); }) },
    { id: 'library_default', section: 'device', label: 'Use the default profile library folder (~/.duckypad_config)',
      disabled: library || !libraryRoot.chosen, run: () => libraryRoot.choose(null) },
  ];
}

function menuCommands({ state, locked, send, latest, openDialog, expectFetch }: CommandContext): PageCommand[] {
  const fetching = !!state.stdlib_fetch?.running;
  const update = state.app_update;
  const open = (link: OpenLink['link']) => () => void send({ name: 'open_link', link });
  const folder = (name: 'backups' | 'logs') => () => void send({ name: 'open_app_folder', folder: name });

  return [
    { id: 'import', section: 'transfer', label: 'Import profile...', disabled: locked || !state.editable,
      run: () => void importProfile(state, send, latest) },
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
    // F8: Deploy has no shortcut; the palette has it while a pad copy is open.
    ...(state.pad_copy ? [{ id: 'deploy', section: 'device', label: 'Deploy', disabled: locked || !deployReady(state),
      run: sender({ name: 'deploy' }) } as const] : []),
    { id: 'update_firmware', section: 'device', label: 'Update firmware', disabled: locked,
      run: sender({ name: 'flash_firmware', source: 'latest' }) },
    { id: 'flash_file', section: 'device', label: 'Flash a file...', disabled: locked, run: sender({ name: 'flash_firmware', source: 'file' }) },
    ...(state.fw_update.update_available
      ? [{ id: 'firmware_page', section: 'device', label: state.fw_update.text, disabled: locked,
        run: sender({ name: 'open_link', link: 'firmware_update' }) } as const]
      : []),
  ];
}

type ProfileCommandId =
  'new_profile' | 'duplicate_profile' | 'rename_profile' | 'move_up' | 'move_down' | 'move_profile_to' | 'remove_profile';

/** The profile commands. The New profile button and the profile menu (`ProfileActions.tsx`) draw from them. */
export type ProfileCommands = Readonly<Record<ProfileCommandId, PageCommand>>;

type ProfileContext = Pick<CommandContext, 'state' | 'locked' | 'asking' | 'send' | 'openProfileDialog'>;

export function profileCommands({ state, locked, asking, send, openProfileDialog }: ProfileContext): ProfileCommands {
  const selected = state.selected_profile;
  const last = state.profile_names.length - 1;
  const off = locked || asking || !state.editable;
  const none = off || selected === null;
  const full = state.profile_names.length >= state.max_profiles;
  const item = (id: ProfileCommandId, label: string, menuLabel: string, disabled: boolean, run: () => void, keys?: string) =>
    ({ id, section: 'profile', label, menuLabel, disabled, run, keys }) satisfies PageCommand;
  const dialog = (id: ProfileDialog) => () => openProfileDialog(id);
  const move = (direction: 'up' | 'down') => () => void send({ name: 'move_profile', direction });
  return {
    new_profile: item('new_profile', 'New profile', 'New profile', off || full, dialog('new_profile')),
    duplicate_profile: item('duplicate_profile', 'Duplicate profile', 'Duplicate', none || full, dialog('duplicate_profile')),
    rename_profile: item('rename_profile', 'Rename profile', 'Rename', none, dialog('rename_profile')),
    move_up: item('move_up', 'Move profile up', 'Move up', none || selected === 0, move('up'), 'Alt+↑'),
    move_down: item('move_down', 'Move profile down', 'Move down', none || selected === last, move('down'), 'Alt+↓'),
    move_profile_to: item('move_profile_to', 'Move profile to position...', 'Move to position...', none || last < 1,
      dialog('move_profile_to')),
    remove_profile: item('remove_profile', 'Remove profile', 'Remove', none, () => void send({ name: 'remove_profile' })),
  };
}

/** The pad's own keys and the zoom. */
function viewCommands({ state, locked, send, zoom, openSnippets }: CommandContext): PageCommand[] {
  const modules = state.editable && !!state.profile && hasModules(state);
  const undo = state.key_undo;
  const copy = copyCommand(state);
  const paste = pasteCommand(state);
  return [
    { id: 'copy_key', section: 'view', label: 'Copy key', keys: 'Ctrl+C', disabled: locked || !copy,
      run: () => { if (copy) void send(copy); } },
    { id: 'paste_key', section: 'view', label: 'Paste key', keys: 'Ctrl+V', disabled: locked || !paste,
      run: () => { if (paste) void send(paste); } },
    { id: 'snippets', section: 'view', label: 'Snippet library', disabled: locked, run: openSnippets },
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
