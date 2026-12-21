import type { CoreView } from './core/client';
import { OTHER_SESSION, PROTOCOL, type DeployLineView, type PadCopyView, type State } from './generated/core-protocol';

export type Tone = 'idle' | 'ok' | 'warn' | 'err';

export interface StatusLine {
  tone: Tone;
  title: string;
  sub: string;
  /** How the last Save ended, in the core's words ("Done!", "Save cancelled"); empty when there is nothing to say. */
  note: string;
}

const OPERATION_TEXT: Record<string, string> = {
  connect: 'Connecting...',
  save: 'Saving...',
  open_folder: 'Opening the folder...',
  import_profile: 'Importing...',
  export_profiles: 'Exporting...',
  close_request: 'Closing...',
  flash_firmware: 'Updating the firmware...',
  deploy: 'Deploying...',
  git_init: 'Initializing Git repository...',
  git_refresh: 'Reading Git status...',
  git_commit: 'Committing changes...',
  git_pull: 'Pulling changes...',
  git_push: 'Pushing commits...',
  git_sync: 'Syncing Git repository...',
  open_pad_copy: 'Opening the pad copy...',
  new_pad_copy: 'Making a pad copy...',
  rename_pad_copy: 'Renaming the pad copy...',
  set_library_root: 'Opening the profile library...',
  // Another core holds the one-core lock (phase 6.1): a second window, or a core left by a shell that crashed during a Save.
  [OTHER_SESSION]: 'Another window of this app is running',
};

/** The line under an operation's title until the core sends a status or progress line of its own. */
const OPERATION_SUB: Record<string, string> = {
  [OTHER_SESSION]: 'Editing starts here when it closes or finishes its Save.',
};

/** Whether the open pad copy's duckyPad is connected: Connect is off then (owner issue 15). */
export function padConnected(state: State | null): boolean {
  return !!state?.pad_connected && !!state.pad_copy;
}

const MODEL_TEXT = { pro: 'duckyPad Pro', dp20: 'duckyPad 2020', unknown: 'unknown model' } as const;

/** The status line under the pad (feature A6) for what the core last said. */
export function statusLine(view: CoreView): StatusLine {
  if (view.phase === 'stopped') return { tone: 'err', title: 'The core stopped', sub: view.stopped ?? '', note: '' };
  if (view.phase === 'refused')
    return {
      tone: 'err',
      title: 'Core version mismatch',
      sub: `The core speaks protocol ${view.hello?.protocol}, this app ${PROTOCOL}. Reinstall the app.`,
      note: '',
    };
  const state = view.state;
  if (view.phase === 'starting' || !state) return { tone: 'idle', title: 'Starting the core...', sub: '', note: '' };
  if (state.operation)
    return {
      tone: 'warn',
      title: OPERATION_TEXT[state.operation] ?? `${state.operation}...`,
      sub: view.progress || view.status || OPERATION_SUB[state.operation] || 'Input is locked until it ends.',
      note: '',
    };
  // A sync that started and failed (B144, DV-29, DV-31): the core's dialog said why, this line says what to do.
  if (state.target_unknown) {
    if (!state.editable) {
      return {
        tone: 'err',
        title: 'Folder could not be reloaded',
        sub: state.root_path,
        note: 'Editing and Save are off. Fix the files and reopen the folder before saving.',
      };
    }
    const where = state.connection === 'local_dir' ? 'The folder' : 'The duckyPad';
    return { tone: 'err', title: 'Save did not finish', sub: state.root_path, note: `${where} may hold old and new files. Save again.` };
  }
  const line = connectionLine(state);
  const finished = view.finished;
  if (finished?.operation.startsWith('git_') && finished.status && state.unsaved === finished.unsaved)
    return { ...line, note: finished.status };
  const note = saveNote(view);
  // A Save that ended in another line than "Done!" ("Saved, but not ejected", B19; "Save cancelled") keeps an amber dot.
  if (note) return { ...line, tone: note === DONE ? line.tone : 'warn', note };
  // A Connect that failed after its reset keeps the old profiles but not their target (DV-15): editing stays off.
  if (!state.editable && state.connection !== 'none' && state.profile_names.length)
    return { ...line, tone: 'warn', note: 'Editing is off until a load: press Connect or Open folder.' };
  return { ...line, note: '' };
}

const DONE = 'Done!';

/** The open pad copy (F8 §7): its name, and whether its duckyPad is connected. */
function copyLine(copy: PadCopyView, connected: boolean): Omit<StatusLine, 'note'> {
  const pad = copy.model === 'pro' ? 'duckyPad Pro' : 'duckyPad 2020';
  const sub = !copy.serial ? `Not linked to a ${pad} yet: Connect it once to link it.`
    : connected ? `${pad} connected` : `${pad} not connected`;
  return { tone: 'ok', title: copy.pad_name, sub };
}

export function connectionLine(state: State): Omit<StatusLine, 'note'> {
  if (state.pad_copy) return copyLine(state.pad_copy, state.pad_connected);
  const model = MODEL_TEXT[state.device_model];
  switch (state.connection) {
    case 'local_dir':
      return { tone: 'ok', title: `Local folder (${model})`, sub: state.root_path };
    case 'usb_drive':
      return { tone: 'ok', title: `${model} drive`, sub: state.root_path };
    case 'hid':
      return { tone: 'ok', title: `${model} over USB`, sub: state.root_path };
    default:
      return { tone: 'idle', title: 'Not connected', sub: '' };
  }
}

const LISTED = 3;

/** "A", "A and B", "A, B and C", "A, B, C and 2 more". */
function listed(names: readonly string[]): string {
  const shown = names.slice(0, LISTED);
  const rest = names.length - shown.length;
  if (rest) return `${shown.join(', ')} and ${rest} more`;
  return shown.length > 1 ? `${shown.slice(0, -1).join(', ')} and ${shown.at(-1)}` : (shown[0] ?? '');
}

/**
 * What the last Save's sync changed on its target (F18 R9, `SaveResult`), shown beside its status note and as long
 * as it: empty when that Save did not finish its sync.
 */
export function saveResultText(view: CoreView): string {
  const result = view.finished?.result;
  // A target that may hold old and new files (B144) gets "Save again", not a list of what it holds.
  if (!result || view.state?.target_unknown || !saveNote(view)) return '';
  const parts = [
    result.added.length ? `Added ${listed(result.added)}.` : '',
    result.changed.length ? `Changed ${listed(result.changed)}.` : '',
    result.removed.length ? `Removed ${listed(result.removed)}.` : '',
  ].filter(Boolean);
  if (parts.length) return parts.join(' ');
  if (result.other) return 'Updated the files outside the profiles.';
  const pad = view.finished?.operation === 'deploy' || view.state?.connection !== 'local_dir';
  return `Nothing to change: the ${pad ? 'duckyPad' : view.state?.pad_copy ? 'copy' : 'folder'} already matched.`;
}

/** The operations that send Save's steps and result: Save, and Deploy, which is Save on the pad (F8). */
export const SAVING = new Set(['save', 'deploy']);

/** The last Save's or Deploy's final status line (B17 "Done!", "Save cancelled", "Save FAILED!"), until `unsaved` changes after it. */
function saveNote({ finished, state }: CoreView): string {
  if (!SAVING.has(finished?.operation ?? '') || !finished?.status || state?.unsaved !== finished.unsaved) return '';
  // A line ending in "..." names a step, not an outcome: a Save stopped by B25's info box leaves one (DV-31).
  return finished.status.endsWith('...') ? '' : finished.status;
}

const plural = (count: number, one: string) => `${count} ${one}${count === 1 ? '' : 's'}`;

/** The status bar's Deploy line (F8 §7); empty without a pad copy. */
export function deployLineText(line: DeployLineView | null): string {
  switch (line?.state) {
    case 'on_pad':
      return 'On the pad';
    case 'not_deployed':
      return `Not deployed (${plural(line.profiles, 'profile')})`;
    case 'pad_changed':
      return 'Pad changed since last Deploy';
    case 'never_deployed':
      return 'Not deployed yet';
    default:
      return '';
  }
}
