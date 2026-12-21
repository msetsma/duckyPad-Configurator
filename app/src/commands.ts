// F20: the page's commands as one registry. The rooms, the key strip and the profile menu draw their controls from it
// and the command palette lists all of it, so a palette entry runs the handler its control runs and is off exactly
// when that control is. F24: the palette also inserts (the action builder's actions and the snippets).
import { ACTIONS, offeredKinds, type ActionKind } from './builder/actions';
import type { Command, Keywords, OpenLink, Reply, State } from './generated/core-protocol';
import { copyCommand, oneLine, pasteCommand } from './keyClipboard';
import { REDO, UNDO, redoLabel, undoLabel } from './history';
import { importProfile } from './profileTransfer';
import type { LibraryRootSetting } from './libraryRoot';
import { padLabel } from './PadCopies';
import { deployReady } from './SaveButton';
import { padConnected } from './status';
import { hasModules } from './shortcuts';
import { ZOOM_STEPS, type Zoom } from './zoom';
import type { ModuleStrip } from './moduleStrip';

/** The resource links (A9 to A13) and the 2020's duckyPad Pro link (G13), in menu order. */
const RESOURCE_LINKS: readonly [OpenLink['link'], string][] = [
  ['user_manual', 'User Manual'],
  ['autoswitcher', 'Profile Autoswitcher'],
  ['discord', 'Discord Chatroom'],
  ['troubleshooting', 'Troubleshooting'],
  ['store', 'Accessories & Upgrades'],
  ['duckypad_pro', 'Check out duckyPad Pro'],
];

/** The page dialog that is open (`PageDialogs.tsx`); one at a time. */
export type MenuDialog = 'git_commit' | 'export' | 'shortcuts' | 'profile_settings' | PadDialog | { update: string } | null;

/** F8 §6: the pad copy dialogs (`PadCopies.tsx`), opened from the Device room, the palette and the empty screen. */
export type PadDialog = 'pad_list' | 'new_pad_copy' | 'rename_pad_copy';

/** The profile dialog that is open (`ProfileActions.tsx`); one at a time. */
export type ProfileDialog = 'new_profile' | 'duplicate_profile' | 'rename_profile' | 'move_profile_to';

/** Where a command's control lives. */
export type CommandSection =
  'git' | 'pads' | 'transfer' | 'stdlib' | 'links' | 'update' | 'app' | 'device' | 'profile' | 'view' | 'insert';

/** F24 B2: the rooms of the rail (`shell/Rail.tsx`). */
export type RoomName = 'edit' | 'device' | 'settings';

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
  /** F24: the action builder, on `kind` when given. */
  readonly openBuilder: (kind?: ActionKind) => void;
  readonly openRoom: (room: RoomName) => void;
  /** F24 B2: the editor's own controls: the header card, the split button, the Problems bar, Settings' pane reset. */
  readonly editor: {
    readonly openHeader: () => void;
    readonly split: (direction?: 'right' | 'down') => void;
    readonly canSplit: boolean;
    /** Moves the focused tab into the next group (owner issue 1, the drag's palette twin); off with one group. */
    readonly moveActive: () => void;
    readonly canMove: boolean;
    readonly toggleProblems: () => void;
    readonly toggleNav: () => void;
    readonly resetPanes: () => void;
  };
  /** The compiler's names, for the actions the builder offers; null before the hello. */
  readonly keywords: Keywords | null;
  readonly openDialog: (dialog: MenuDialog) => void;
  readonly openProfileDialog: (dialog: ProfileDialog) => void;
  /** Show the result of the stdlib fetch about to start. */
  readonly expectFetch: () => void;
  readonly zoom: Zoom;
  /** Owner issue 5: whether the expansion module strip shows. */
  readonly modules: ModuleStrip;
  /** Settings "Profile library folder" (F8 §1), and the folder picker its Change... button opens. */
  readonly libraryRoot: LibraryRootSetting;
  readonly chooseFolder: (title: string) => Promise<string | null>;
}

/** Every command of the page. */
export function pageCommands(ctx: CommandContext): readonly PageCommand[] {
  // The pad copy commands come last, so a palette search for "rename" finds Rename profile first.
  return [...roomCommands(ctx), ...menuCommands(ctx), ...deviceCommands(ctx), ...Object.values(profileCommands(ctx)),
    ...viewCommands(ctx), ...insertCommands(ctx), ...gitCommands(ctx), ...padCommands(ctx)];
}

/** F24 B2: the rail's rooms. */
function roomCommands({ state, locked, openRoom, editor }: CommandContext): PageCommand[] {
  return [
    { id: 'room_edit', section: 'app', label: 'Edit profiles', disabled: false, run: () => openRoom('edit') },
    { id: 'room_device', section: 'app', label: 'Device', disabled: false, run: () => openRoom('device') },
    { id: 'user_header', section: 'view', label: 'Open the user header', disabled: locked || !state.editable,
      run: () => { openRoom('edit'); editor.openHeader(); } },
    { id: 'split_editor', section: 'view', label: 'Split editor', keys: 'Ctrl+\\', disabled: !editor.canSplit,
      run: () => editor.split('right') },
    { id: 'split_editor_down', section: 'view', label: 'Split editor down', keys: 'Ctrl+Shift+\\', disabled: !editor.canSplit,
      run: () => editor.split('down') },
    { id: 'move_editor', section: 'view', label: 'Move editor into next group', disabled: locked || !editor.canMove,
      run: editor.moveActive },
    { id: 'problems', section: 'view', label: 'Show or hide Problems', keys: 'Ctrl+Shift+M', disabled: false,
      run: editor.toggleProblems },
    { id: 'toggle_nav', section: 'view', label: 'Show or hide the navigator', disabled: false,
      run: () => { openRoom('edit'); editor.toggleNav(); } },
    { id: 'reset_panes', section: 'view', label: 'Reset pane sizes', disabled: false, run: editor.resetPanes },
  ];
}

/**
 * F24 B2: the command bar inserts into the selected key: each action of the builder (F19), which opens on it, and each
 * saved snippet, which replaces the selected slot (`insert_snippet`; Undo brings the key back).
 */
function insertCommands({ state, locked, send, keywords, openBuilder }: CommandContext): PageCommand[] {
  const slot = state.editable && state.profile ? state.selected_key : null;
  const off = locked || slot === null;
  const actions = keywords ? offeredKinds(keywords) : [];
  return [
    ...actions.map((kind): PageCommand => ({
      id: `action:${kind}`, section: 'insert', label: `Add action: ${ACTIONS[kind].label}`, disabled: off,
      run: () => openBuilder(kind),
    })),
    ...state.snippets.map((snippet): PageCommand => ({
      id: `snippet:${snippet.id}`, section: 'insert',
      label: `Insert snippet: ${snippet.name} (${oneLine(snippet.key_name, snippet.key_name_line2)})`, disabled: off,
      run: () => { if (slot !== null) void send({ name: 'insert_snippet', id: snippet.id, slot }); },
    })),
  ];
}

function gitCommands({ state, locked, send, openDialog }: CommandContext): PageCommand[] {
  const git = state.git;
  const repo = git?.kind === 'repo' && !git.has_conflicts;
  const remote = repo && !!git.upstream;
  const pull = remote && !git.dirty_count && !(git.ahead && git.behind);
  return [
    { id: 'git_init', section: 'git', label: 'Initialize Git repository', disabled: locked || git?.kind !== 'not_repo',
      run: () => void send({ name: 'git_init' }) },
    { id: 'git_commit', section: 'git', label: 'Git commit...', disabled: locked || !repo || (!git.dirty_count && !state.unsaved),
      run: () => openDialog('git_commit') },
    { id: 'git_pull', section: 'git', label: 'Git pull', disabled: locked || !pull, run: () => void send({ name: 'git_pull' }) },
    { id: 'git_push', section: 'git', label: 'Git push', disabled: locked || !remote || !!git.behind || !git.ahead,
      run: () => void send({ name: 'git_push' }) },
    { id: 'git_sync', section: 'git', label: 'Git sync', disabled: locked || !pull, run: () => void send({ name: 'git_sync' }) },
    { id: 'git_refresh', section: 'git', label: 'Refresh Git status', disabled: locked || !git,
      run: () => void send({ name: 'git_refresh' }) },
  ];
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

function menuCommands({ state, locked, send, latest, openDialog, openRoom, expectFetch }: CommandContext): PageCommand[] {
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
    { id: 'settings', section: 'app', label: 'Settings', disabled: false, run: () => openRoom('settings') },
  ];
}

/** The status bar's controls (`StatusBar.tsx`, `DeviceControls.tsx`, `SaveButton.tsx`). */
function deviceCommands({ state, locked, send }: CommandContext): PageCommand[] {
  const sender = (command: Command) => () => void send(command);
  return [
    { id: 'open_folder', section: 'device', label: 'Open folder', keys: 'Ctrl+O', disabled: locked, run: sender({ name: 'open_folder' }) },
    { id: 'connect', section: 'device', label: padConnected(state) ? 'Connect again' : 'Connect', keys: 'Ctrl+Shift+K', disabled: locked, run: sender({ name: 'connect' }) },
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
  'new_profile' | 'duplicate_profile' | 'rename_profile' | 'profile_settings' | 'move_up' | 'move_down' | 'move_profile_to' | 'remove_profile';

/** The profile commands. The New profile button and the profile menu (`ProfileActions.tsx`) draw from them. */
export type ProfileCommands = Readonly<Record<ProfileCommandId, PageCommand>>;

type ProfileContext = Pick<CommandContext, 'state' | 'locked' | 'asking' | 'send' | 'openProfileDialog' | 'openDialog'>;

export function profileCommands({ state, locked, asking, send, openProfileDialog, openDialog }: ProfileContext): ProfileCommands {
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
    // J17: open even while locked; the dialog shows the settings and turns them off.
    profile_settings: item('profile_settings', 'Profile settings...', 'Settings...', selected === null,
      () => openDialog('profile_settings')),
    move_up: item('move_up', 'Move profile up', 'Move up', none || selected === 0, move('up'), 'Alt+↑'),
    move_down: item('move_down', 'Move profile down', 'Move down', none || selected === last, move('down'), 'Alt+↓'),
    move_profile_to: item('move_profile_to', 'Move profile to position...', 'Move to position...', none || last < 1,
      dialog('move_profile_to')),
    remove_profile: item('remove_profile', 'Remove profile', 'Remove', none, () => void send({ name: 'remove_profile' })),
  };
}

/** The pad's own keys and the zoom. */
function viewCommands({ state, locked, send, zoom, modules: strip, openSnippets, openBuilder }: CommandContext): PageCommand[] {
  const modules = state.editable && !!state.profile && hasModules(state);
  const copy = copyCommand(state);
  const paste = pasteCommand(state);
  return [
    { id: 'copy_key', section: 'view', label: 'Copy key', keys: 'Ctrl+C', disabled: locked || !copy,
      run: () => { if (copy) void send(copy); } },
    { id: 'paste_key', section: 'view', label: 'Paste key', keys: 'Ctrl+V', disabled: locked || !paste,
      run: () => { if (paste) void send(paste); } },
    { id: 'duplicate_key', section: 'view', label: 'Duplicate key', disabled: locked || !copy,
      run: () => { if (copy) void send({ name: 'duplicate_key', slot: copy.slot }); } },
    { id: 'remove_key', section: 'view', label: 'Remove key', disabled: locked || !copy, run: () => void send({ name: 'remove_key' }) },
    { id: 'snippets', section: 'view', label: 'Snippet library', disabled: locked, run: openSnippets },
    { id: 'add_action', section: 'view', label: 'Actions...', disabled: locked || !state.editable || state.selected_key === null,
      run: () => openBuilder() },
    { id: 'undo', section: 'view', label: undoLabel(state.history), keys: 'Ctrl+Z', disabled: locked || !state.history.undo,
      run: () => void send(UNDO) },
    { id: 'redo', section: 'view', label: redoLabel(state.history), keys: 'Ctrl+Shift+Z', disabled: locked || !state.history.redo,
      run: () => void send(REDO) },
    { id: 'previous_module', section: 'view', label: 'Previous expansion module', keys: '[', disabled: locked || !modules,
      run: () => void send({ name: 'turn_page', direction: 'previous' }) },
    { id: 'next_module', section: 'view', label: 'Next expansion module', keys: ']', disabled: locked || !modules,
      run: () => void send({ name: 'turn_page', direction: 'next' }) },
    { id: 'module_strip', section: 'view', label: strip.shown ? 'Hide expansion module strip' : 'Show expansion module strip',
      disabled: state.device_model !== 'pro', run: () => strip.choose(!strip.shown) },
    { id: 'zoom_in', section: 'view', label: 'Zoom in', keys: 'Ctrl+=', disabled: zoom.factor >= ZOOM_STEPS[ZOOM_STEPS.length - 1],
      run: zoom.zoomIn },
    { id: 'zoom_out', section: 'view', label: 'Zoom out', keys: 'Ctrl+-', disabled: zoom.factor <= ZOOM_STEPS[0], run: zoom.zoomOut },
    { id: 'zoom_reset', section: 'view', label: 'Default zoom', keys: 'Ctrl+0', disabled: !zoom.chosen, run: zoom.reset },
  ];
}
