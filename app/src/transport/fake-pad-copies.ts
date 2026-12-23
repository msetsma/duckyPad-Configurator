// The fake core's pad copies (F8): the pad list, the open copy, Connect's copy questions, Deploy, New and Rename
// pad copy and the library folder. A sketch of `pad_copies.PadCopies`: Connect opens the pad's copy as a local
// folder under the library, Save writes the copy (no preview, no delete question), and Deploy saves unsaved
// edits first, shows its preview and then puts the copy on the pad. No file and no device is reached.
import type { Command, DeployLineView, LibraryCopyView, PadCopyView, ProfileView, Question, SaveResult, State } from '../generated/core-protocol';

type Ask = (question: Omit<Question, 'type' | 'id' | 'choices' | 'devices' | 'buttons' | 'preview' | 'diff'>
  & Partial<Pick<Question, 'choices' | 'buttons' | 'preview' | 'diff'>>) => Promise<unknown>;

/** The library folder the fake core starts with, as `~/.duckypad_config`. */
export const FAKE_LIBRARY = '/home/user/.duckypad_config';

/** `pad_copies.PICK_COPY_TITLE`, `MAKE_NEW_COPY`, `DIFF_TITLE` and `DIFF_ANSWERS`. */
export const PICK_COPY_TITLE = 'Use a pad copy for this duckyPad?';
const MAKE_NEW_COPY = 'Make a new copy from the duckyPad';
export const DIFF_TITLE = 'The duckyPad was changed since your last Deploy';
const DIFF_ANSWERS = ["Use the duckyPad's profiles", 'Keep my copy'];

/** What the fake library holds; tests set it, and so can a browser (`window.__fakeCore.padCopySetup`). */
export interface FakePadCopySetup {
  /** The copies in the library before the first Connect (the pad list). */
  copies: readonly LibraryCopyView[];
  /** Connect finds the pad changed since its last Deploy (F8 §3, case D) when its copy is there already. */
  padChanged: boolean;
  /** The files of the duckyPad's copy do not load: Connect says so and changes nothing. */
  broken: boolean;
}

export const DEFAULT_PAD_COPIES: FakePadCopySetup = { copies: [], padChanged: false, broken: false };

export interface PadCopyHost {
  state(): State;
  setup(): FakePadCopySetup;
  ask: Ask;
  publish(change: Partial<State>): void;
  /** Save the model (the fake's Save); resolves once it ended. */
  save(): Promise<void>;
  /** Load a copy as a local folder: the sample profiles, or none for a new copy. */
  load(root: string, model: 'pro' | '2020', empty: boolean): void;
  /** The copy as last saved (C). */
  saved(): readonly ProfileView[];
  /** C by profile name, in order: each profile with its scripts, as text to compare. */
  snapshot(): ReadonlyMap<string, string>;
  /** Asks "Connect without saving?" when there are unsaved edits; false keeps them. */
  mayReplace(): Promise<boolean>;
  /** Deploy's write: Save's checks and steps on the pad, whose profiles are `last` (L), with `preview` (null: none). */
  deployWrite(last: ReadonlyMap<string, string>, preview: Preview | null): Promise<DeployEnd>;
}

export type Preview = (changes: SaveResult) => Promise<boolean>;
/** How Deploy's write ended (`deploy_flow.PushEnd`). */
export type DeployEnd = 'done' | 'interrupted' | 'not_written';

type PadCopyCommand = Extract<Command, { name: 'deploy' | 'open_pad_copy' | 'new_pad_copy' | 'rename_pad_copy' | 'set_library_root' }>;

const defaultName = (model: 'pro' | '2020') => (model === 'pro' ? 'duckyPad Pro' : 'duckyPad 2020');
/** The profiles of `now` that differ from `before`, and those `before` has that `now` lacks. */
function differing(now: ReadonlyMap<string, string>, before: ReadonlyMap<string, string>): string[] {
  return [...[...now].filter(([name, text]) => before.get(name) !== text).map(([name]) => name),
    ...[...before.keys()].filter((name) => !now.has(name))];
}

/** What Deploy's sync changes on a pad that holds `last` (L): a toy `save_changes` over whole profiles. */
export function deployChanges(saved: ReadonlyMap<string, string>, last: ReadonlyMap<string, string>): SaveResult {
  const names = [...saved.keys()];
  return {
    type: 'save_result',
    added: names.filter((name) => !last.has(name)).sort(),
    changed: names.filter((name) => last.has(name) && last.get(name) !== saved.get(name)).sort(),
    removed: [...last.keys()].filter((name) => !saved.has(name)).sort(),
    other: names.join('\n') !== [...last.keys()].join('\n'),
  };
}

export class FakePadCopies {
  private rows: LibraryCopyView[] | null = null;
  /** L per copy folder: the pad as the last Deploy left it. */
  private readonly deployed = new Map<string, ReadonlyMap<string, string>>();
  /** The copies whose pad changed since the last Deploy and were kept ("Keep my copy"). */
  private readonly padChanged = new Set<string>();

  constructor(private readonly host: PadCopyHost) {}

  /** The pad list, `State.pad_copies`. */
  list(): readonly LibraryCopyView[] {
    this.rows ??= [...this.host.setup().copies];
    return this.rows;
  }

  /** The Deploy line of the open copy (`pad_compare.deploy_line`), null without one. */
  line(copy: PadCopyView | null = this.host.state().pad_copy): DeployLineView | null {
    if (!copy) return null;
    const last = this.deployed.get(copy.folder);
    if (!copy.serial || !last) return { state: 'never_deployed', profiles: 0 };
    if (this.padChanged.has(copy.folder)) return { state: 'pad_changed', profiles: 0 };
    const profiles = differing(this.host.snapshot(), last).length;
    return { state: profiles ? 'not_deployed' : 'on_pad', profiles };
  }

  /** Connect found the duckyPad: open its copy (made from the pad, or an unlinked one linked to it). */
  async connected(model: 'pro' | 'dp20', serial: string): Promise<void> {
    const copyModel = model === 'pro' ? 'pro' : '2020';
    const folder = `${copyModel}-${serial}`;
    let row = this.list().find((r) => r.folder === folder);
    if (row && this.host.setup().broken) {
      await this.host.ask({ kind: 'showerror', title: 'Pad copy', message:
        'The pad copy on this computer did not load, so Connect stopped. No profiles were changed.\n\n' +
        `${this.root(folder)}/pad.json is missing or unreadable.\n\n` +
        'Fix the files, then Connect again. Or, to start over from the duckyPad, move this folder somewhere else, ' +
        `then Connect to make a new copy:\n\n${this.root(folder)}` });
      return;
    }
    let opened = this.host.state().editable && this.host.state().pad_copy?.folder === folder;
    if (!row) {
      const unlinked = this.list().filter((r) => r.model === copyModel && r.serial === null && r.pad_name !== null);
      let picked = unlinked.length;
      if (unlinked.length) {
        const answer = await this.host.ask({ kind: 'pick_device', title: PICK_COPY_TITLE, message: null,
          choices: [...unlinked.map((r) => r.pad_name ?? r.folder), MAKE_NEW_COPY] });
        if (typeof answer !== 'number' || answer < 0) return;
        picked = answer;
      }
      if (!(await this.replacing(folder))) return;
      const chosen = unlinked[picked];
      row = { folder, pad_name: chosen?.pad_name ?? defaultName(copyModel), model: copyModel, serial, last_deploy: null };
      this.rows = [...this.list().filter((r) => r !== chosen), row].sort((a, b) => a.folder.localeCompare(b.folder));
      opened = !!chosen && this.host.state().pad_copy?.folder === chosen.folder; // the open copy is linked: kept
    } else if (this.host.setup().padChanged && !this.padChanged.has(folder)) {
      if (!(await this.diff(folder, row))) return;
    } else if (!(await this.replacing(folder))) {
      return;
    }
    if (!opened) this.host.load(this.root(folder), copyModel, false);
    if (!this.deployed.has(folder)) this.deployed.set(folder, this.host.snapshot()); // a copy made from the pad
    this.open(row, true);
  }

  /** Run one pad copy command; resolves with an error code, or undefined when it ended well. */
  async run(command: PadCopyCommand): Promise<'invalid' | undefined> {
    const state = this.host.state();
    switch (command.name) {
      case 'set_library_root': {
        const root = command.path ?? FAKE_LIBRARY;
        if (root !== state.settings.library_root) this.host.publish({ settings: { ...state.settings, library_root: root } });
        this.host.publish({ pad_copies: this.list() });
        return;
      }
      case 'new_pad_copy': {
        if (!(await this.host.mayReplace())) return;
        const taken = new Set(this.list().map((r) => r.folder));
        let n = 1;
        while (taken.has(`new-${n}`)) n += 1;
        const row: LibraryCopyView = {
          folder: `new-${n}`, pad_name: command.pad_name ?? defaultName(command.model), model: command.model, serial: null, last_deploy: null,
        };
        this.rows = [...this.list(), row];
        this.host.load(this.root(row.folder), command.model, true);
        this.open(row, false);
        return;
      }
      case 'rename_pad_copy': {
        const copy = state.pad_copy;
        if (!copy) return void await this.host.ask({ kind: 'showerror', title: 'Pad copy', message: 'Open a pad copy to rename it.' });
        this.rows = this.list().map((r) => (r.folder === copy.folder ? { ...r, pad_name: command.pad_name } : r));
        this.host.publish({ pad_copy: { ...copy, pad_name: command.pad_name }, pad_copies: this.list() });
        return;
      }
      case 'open_pad_copy': {
        const row = this.list().find((r) => r.folder === command.folder);
        if (!row?.model) {
          await this.host.ask({ kind: 'showerror', title: 'Pad copy', message: `There is no pad copy '${command.folder}'.` });
          return;
        }
        if (state.pad_copy?.folder === row.folder || !(await this.host.mayReplace())) return;
        this.host.load(this.root(row.folder), row.model, false);
        if (row.serial && !this.deployed.has(row.folder)) this.deployed.set(row.folder, this.host.snapshot());
        this.open(row, false);
        return;
      }
      case 'deploy':
        return this.deploy();
    }
  }

  private root(folder: string): string {
    return `${this.host.state().settings.library_root}/pads/${folder}`;
  }

  private open(row: LibraryCopyView, padConnected: boolean): void {
    const model = row.model ?? 'pro';
    const copy: PadCopyView = { folder: row.folder, pad_name: row.pad_name ?? defaultName(model), model, serial: row.serial, last_deploy: row.last_deploy };
    this.host.publish({ pad_copy: copy, pad_connected: padConnected, deploy_line: this.line(copy), pad_copies: this.list() });
  }

  /** Another copy than the open one replaces the model: ask about unsaved edits first (B142). */
  private async replacing(folder: string): Promise<boolean> {
    return this.host.state().pad_copy?.folder === folder || this.host.mayReplace();
  }

  /** Case D: "Use the duckyPad's profiles" (0), "Keep my copy" (1), or Cancel. */
  private async diff(folder: string, row: LibraryCopyView): Promise<boolean> {
    const name = row.pad_name ?? folder;
    const answer = await this.host.ask({
      kind: 'connect_diff', title: DIFF_TITLE, choices: DIFF_ANSWERS,
      message: `The profiles on ${name} differ from what your last Deploy left there, and from your copy.\n\n` +
        "Use the duckyPad's profiles: your copy gets them (its old state goes to the backups first).\n" +
        'Keep my copy: the next Deploy replaces the duckyPad profiles.',
      diff: { changed_on_pad: [this.host.saved()[0]?.name ?? 'Profile 1'], only_on_pad: [], only_in_copy: [], changed_in_copy: [] },
    });
    if (answer === 1) {
      if (!(await this.replacing(folder))) return false;
      this.padChanged.add(folder);
      return true;
    }
    if (answer !== 0 || !(await this.host.mayReplace())) return false;
    this.host.load(this.root(folder), row.model ?? 'pro', false); // the pad's profiles, saved into the copy
    this.deployed.set(folder, this.host.snapshot());
    this.padChanged.delete(folder);
    return true;
  }

  private async deploy(): Promise<undefined> {
    const copy = this.host.state().pad_copy;
    if (!copy || !copy.serial) {
      await this.host.ask({ kind: 'showerror', title: 'Deploy', message: copy
        ? 'This copy is not linked to a duckyPad yet. Connect its duckyPad once to link it, then Deploy.'
        : 'Deploy writes a pad copy to its duckyPad. Open a pad copy, or Connect a duckyPad, first.' });
      return;
    }
    if (this.host.state().unsaved) await this.host.save();
    if (this.host.state().unsaved) return;
    if (!this.host.state().pad_connected) {
      await this.host.ask({ kind: 'showerror', title: 'Connect failed', message: `Connect ${copy.pad_name} to deploy.\n\nNothing was written.` });
      return;
    }
    const changedOnPad = this.padChanged.has(copy.folder);
    const preview: Preview | null = this.host.state().settings.deploy_preview || changedOnPad
      ? (changes) => this.previewed(changes, changedOnPad) : null;
    const end = await this.host.deployWrite(this.deployed.get(copy.folder) ?? new Map<string, string>(), preview);
    if (end === 'interrupted') this.padChanged.add(copy.folder); // L unknown: the next Connect asks (F8 §4, step 8)
    if (end !== 'done') {
      this.host.publish({ deploy_line: this.line() });
      return;
    }
    const at = new Date().toISOString();
    this.deployed.set(copy.folder, this.host.snapshot());
    this.padChanged.delete(copy.folder);
    this.rows = this.list().map((r) => (r.folder === copy.folder ? { ...r, last_deploy: at } : r));
    const deployed = { ...copy, last_deploy: at };
    this.host.publish({ pad_copy: deployed, deploy_line: this.line(deployed), pad_copies: this.list() });
  }

  /** Deploy's preview (`BridgeDialogs.ask_save_preview` at Deploy): what the sync changes, the pad's changes first. */
  private async previewed({ added, changed, removed, other }: SaveResult, changedOnPad: boolean): Promise<boolean> {
    return (await this.host.ask({
      kind: 'save_preview', title: 'Deploy these changes?',
      message: 'Deploy makes the duckyPad match your pad copy. Nothing is written until you press Deploy.',
      buttons: { yes: 'Deploy', no: 'Cancel', danger: removed.length > 0 },
      preview: { added, changed, removed, other, pad_changed: changedOnPad ? [this.host.saved()[0]?.name ?? 'Profile 1'] : [] },
    })) === true;
  }
}
