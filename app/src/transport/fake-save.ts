// The fake core's Save (slice 4.8): the refusals, questions and status lines of `save_flow.save_click`
// in their order, over the fake's profile list. No file is written. `FakeSaveSetup` holds what a real
// load and target would add: skipped paths, old key files, a sync that fails part way.
// Its steps and result go out as `save_feedback` sends them (F18 R9). With `State.settings.save_preview` on, the
// last question before the writes is the preview of what the sync changes (F21).
// F8: a Save into a pad copy asks neither the preview nor "Delete profiles?"; both are Deploy's, which runs the
// same steps on the pad (`SaveTarget`, `fake-pad-copies.ts`).
import type { ConnectionKind, Question, SaveResult, SaveStep, SaveStepName, State } from '../generated/core-protocol';

type Ask = (question: Omit<Question, 'type' | 'id' | 'choices' | 'devices' | 'buttons' | 'preview' | 'diff'>
  & Partial<Pick<Question, 'buttons' | 'preview' | 'diff'>>) => Promise<unknown>;
type Step = (name: SaveStepName) => void;

/** `save_feedback.planned_steps` by the target. */
const PLANNED_STEPS: Record<ConnectionKind, readonly SaveStepName[]> = {
  none: ['compile', 'backup', 'write'],
  local_dir: ['compile', 'backup', 'write'],
  usb_drive: ['compile', 'backup', 'write', 'eject', 'reboot'],
  hid: ['compile', 'backup', 'write', 'reboot'],
};

/** Where a Save writes: the connection its steps follow, its preview (null: none) and whether it asks before it deletes. */
export interface SaveTarget {
  connection: ConnectionKind;
  preview: ((changes: SaveResult) => Promise<boolean>) | null;
  asksDelete: boolean;
}

/** What the fake target holds besides the model; tests set it, and so can a browser (`window.__fakeCore.saveSetup`). */
export interface FakeSaveSetup {
  /** Paths the load skipped: the "Some files were not loaded" notice, once per load (D11). */
  skipped: readonly string[];
  /** Old key files of a reassigned key: "Delete old key files?" (D13); any answer settles them for this load. */
  staleKeyFiles: readonly string[];
  /** The sync fails part way, as a full disk would (B25 after the sync started): the target state is unknown. */
  failSync: boolean;
  /** A Pro drive's eject after the sync (B19): it ends, it times out (saved), or the OS cannot confirm it (unsaved). */
  eject?: 'ok' | 'timeout' | 'unconfirmed';
}

export interface SaveHost {
  state(): State;
  /** The profile names the model holds, and those the target holds (as loaded or last saved). */
  names(): readonly string[];
  targetNames(): readonly string[];
  setup(): FakeSaveSetup;
  /** Whether the skipped-items notice was shown since the load. */
  noticeTaken(): boolean;
  takeNotice(): void;
  settleStale(): void;
  /** The first script the toy check refuses, as Save's compile error text; null when every script passes. */
  compileError(): string | null;
  ask: Ask;
  status(text: string): void;
  progress(text: string): void;
  /** The sync started: the model counts as unsaved until a Save ends well (B144). */
  syncStarted(): void;
  /** A Save step started, or the sync ended with these changes. */
  feedback(message: SaveStep | SaveResult): void;
  /** What a sync now would add, change and remove. */
  changes(): SaveResult;
  /** The target now equals the model. */
  saved(): void;
}

export const NOTHING_LOADED_TEXT = 'Nothing to save yet: open a profile folder or connect a duckyPad first.';
/** Save while nothing is editable but profiles are loaded: after a firmware update or a Connect that did not finish. */
export const NOT_SAVABLE_TEXT = 'Save is off until the next Connect: the duckyPad changed since its profiles were loaded ' +
  '(a firmware update, or a Connect that did not finish). Press Connect, or open a profile folder.';
const KEPT_TEXT = 'Nothing was written. Your edits are kept.';
const listed = (names: readonly string[], quote = false) => names.map((name) => `- ${quote ? `"${name}"` : name}`).join('\n');
/** `profile_delete_confirm.listed_names`: at most 12 lines, then one that counts the rest. */
const listedCut = (names: readonly string[]) =>
  listed(names.slice(0, 12)) + (names.length > 12 ? `\n...and ${names.length - 12} more` : '');
const RENAME_NOTE = 'A renamed profile is saved this way: the old name is removed and the new name added. If that is all you did, nothing is lost.';

/** The refusal text before anything is written (B3 to B6), or null. Links are not faked. */
function refusal(state: State, names: readonly string[]): string | null {
  const max = state.max_profiles;
  if (names.length > max) {
    const over = names.length - max;
    return `A duckyPad holds at most ${max} profiles. There are ${names.length} now, and it would not load the rest.\n\n${KEPT_TEXT}\n\n` +
      `Remove ${over} profile${over > 1 ? 's' : ''}, then Save again. To keep a profile, Export it first.`;
  }
  const long = names.filter((name) => new TextEncoder().encode(name).length > 15);
  if (long.length) return 'A duckyPad does not load a profile whose name is longer than 15 characters (an accented letter counts as 2 or more):\n' +
    `${listed(long)}\n\n${KEPT_TEXT}\n\nRename it, then Save again.`;
  const untrimmed = names.filter((name) => /[. ]$/.test(name));
  if (untrimmed.length) return 'A profile name must not end in a dot or a space, because the SD card drops them from the folder name:\n' +
    `${listed(untrimmed, true)}\n\n${KEPT_TEXT}\n\nRename it, then Save again.`;
  return null;
}

/** `confirm_delete_buttons`: the count of profiles Save deletes, or Cancel save. */
function deleteButtons(removed: readonly string[]): NonNullable<Question['buttons']> {
  return { yes: `Delete ${removed.length} profile${removed.length > 1 ? 's' : ''}`, no: 'Cancel save', danger: true };
}

/** `confirm_delete_text`. */
function deleteText(removed: readonly string[], added: readonly string[], target: string): string {
  const head = removed.length > 1 ? `these ${removed.length} profiles` : 'this profile';
  const sections = [`Save will delete ${head} from the ${target}:\n${listedCut(removed)}`];
  if (added.length) sections.push(`and add:\n${listedCut(added)}`, RENAME_NOTE);
  sections.push(`${deleteButtons(removed).yes}: save and delete them.\n` +
    `Cancel save: nothing on the ${target} changes; your edits stay in the app and in the new backup.`);
  return sections.join('\n\n');
}

/** Save's own target: the loaded tree, with the preview while the setting is on; a pad copy has neither. */
export function saveTarget(host: SaveHost): SaveTarget {
  const state = host.state();
  const copy = !!state.pad_copy;
  const target = state.connection === 'local_dir' ? 'folder' : 'duckyPad';
  return {
    connection: state.connection,
    preview: state.settings.save_preview && !copy ? (changes) => previewed(host, target, changes) : null,
    asksDelete: !copy,
  };
}

/** `BridgeDialogs.ask_save_preview` (F21): Save is a danger button when the sync removes a profile; no answer is Cancel. */
async function previewed(host: SaveHost, target: string, { added, changed, removed, other }: SaveResult): Promise<boolean> {
  return (await host.ask({
    kind: 'save_preview', title: 'Save these changes?',
    message: `Save makes the ${target} match the app. Nothing is written until you press Save.`,
    buttons: { yes: 'Save', no: 'Cancel', danger: removed.length > 0 }, preview: { added, changed, removed, other, pad_changed: [] },
  })) === true;
}

/** `save_click` after the flush. */
export async function fakeSave(host: SaveHost, to: SaveTarget = saveTarget(host)): Promise<void> {
  const state = host.state();
  if (!state.editable) {
    await host.ask({ kind: 'showerror', title: 'Error', message: host.names().length ? NOT_SAVABLE_TEXT : NOTHING_LOADED_TEXT });
    return;
  }
  const names = host.names();
  const refused = refusal(state, names);
  if (refused) {
    await host.ask({ kind: 'showerror', title: 'Error', message: refused });
    host.status('Save cancelled');
    return;
  }
  const connection = to.connection;
  const steps = PLANNED_STEPS[connection];
  const step: Step = (name) => host.feedback({ type: 'save_step', step: name, steps });
  if (!(await writeBackup(host, names, step))) return;
  const target = connection === 'local_dir' ? 'folder' : 'duckyPad';
  if (!(await confirmPlan(host, names, target, to.asksDelete)) || (to.preview && !(await to.preview(host.changes())))) {
    host.status('Save cancelled');
    return;
  }
  host.status('Backing up current profiles...');
  const changes = host.changes();
  host.syncStarted();
  step('write');
  for (const name of names) host.progress(`Saving: profile_${name}/config.txt`);
  if (host.setup().failSync) {
    host.status('Save failed');
    await host.ask({ kind: 'showerror', title: 'Save failed', message: '[Errno 28] No space left on device\n\nYour edits are still in this window, ' +
      'and the new backup holds everything this Save would write. Connect replaces your edits.\n\nPress Save again when the cause is fixed.' });
    return;
  }
  host.feedback(changes);
  if (connection === 'usb_drive' && !(await eject(host, step))) return;
  if (connection !== 'local_dir') step('reboot');
  host.saved();
  const shown = host.state().profile?.name;
  if (connection !== 'local_dir' && shown) host.status(`Opening ${shown} on the duckyPad...`); // F13
  host.status('Done!');
}

const EJECT_TIMEOUT_TEXT = 'Your profiles were copied, but the drive is still ejecting after 30 seconds:\nE:\\\n\n' +
  'Do not unplug the duckyPad, and do not press Save or Connect yet: it may still be writing. It was not restarted.';
const EJECT_UNCONFIRMED_TEXT = 'Your profiles were copied, but Windows could not confirm that they are all on the SD card:\nE:\\\n\n' +
  'Do not unplug the duckyPad yet. Then unplug it, plug it in again and press Save again: it writes what is missing.';

/** `_reboot_device` on a Pro and `save_click`'s eject warning (B19, B76): false when the eject did not end. */
async function eject(host: SaveHost, step: Step): Promise<boolean> {
  host.status('Ejecting...');
  step('eject');
  const outcome = host.setup().eject ?? 'ok';
  if (outcome === 'ok') return true;
  if (outcome === 'timeout') host.saved(); // every file was written; only the unconfirmed eject keeps the edits unsaved
  host.status('Saved, but not ejected');
  const message = outcome === 'timeout' ? EJECT_TIMEOUT_TEXT : EJECT_UNCONFIRMED_TEXT;
  await host.ask({ kind: 'showwarning', title: 'Do not unplug yet', message });
  return false;
}

/** The compile and the backup tree (B8, B10); false after the error dialogs. */
async function writeBackup(host: SaveHost, names: readonly string[], step: Step): Promise<boolean> {
  host.status('Compiling...');
  step('compile');
  const error = host.compileError();
  if (error) {
    await host.ask({ kind: 'showerror', title: 'Error', message: error });
    host.status('Save FAILED!');
    await host.ask({ kind: 'showerror', title: 'Error', message: 'Backup save failed' });
    return false;
  }
  host.status('Saving...');
  step('backup');
  for (const name of names) host.status(`Writing profile_${name}/config.txt...`);
  return true;
}

/** The notice and the two questions between the backup and the sync (D11 to D13); false cancels the Save. */
async function confirmPlan(host: SaveHost, names: readonly string[], target: string, asksDelete: boolean): Promise<boolean> {
  const { skipped, staleKeyFiles } = host.setup();
  if (skipped.length && !host.noticeTaken()) {
    const message = `These items were not loaded, and Save keeps them on the ${target}:\n${listed(skipped)}\n\nThe backup holds only what was loaded.`;
    // D17: no answer (the page is gone) cancels the Save, and the notice stays owed.
    if ((await host.ask({ kind: 'showwarning', title: 'Some files were not loaded', message })) === undefined) return false;
    host.takeNotice();
  }
  const kept = host.targetNames();
  const removed = kept.filter((name) => !names.includes(name));
  if (removed.length && asksDelete) {
    const added = names.filter((name) => !kept.includes(name));
    const message = deleteText(removed, added, target);
    if ((await host.ask({ kind: 'askyesno_warning', title: 'Delete profiles?', message, buttons: deleteButtons(removed) })) !== true) return false;
  }
  if (staleKeyFiles.length) {
    const message = `These old key files are still in the ${target}, and the firmware may run them:\n${listed(staleKeyFiles)}\n\n` +
      'Yes: delete them (the device backup keeps a copy).\nNo: keep them; Save does not ask again until the next load.';
    if ((await host.ask({ kind: 'askyesno_warning', title: 'Delete old key files?', message })) === undefined) return false;
    host.settleStale();
  }
  return true;
}
