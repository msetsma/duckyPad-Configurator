// The fake core's script editor and header (slice 4.6): select_key, select_tab, store_script,
// check_script and store_header, with a toy check in place of the compiler. It keeps the rules the
// page depends on: a text typed for another profile, key or tab is `invalid`, the first On Release
// shows the one-time notice, and a release script marks the key (`has_release_script`).
import type {
  CheckScript, EditorCheck, ErrorCode, FlushEdit, KeyEditor, KeyView, ProfileView, Question, ScriptTab, SelectKey, SelectTab,
  State, StoreHeader, StoreScript,
} from '../generated/core-protocol';
import FAKE_KEYWORDS from './fake-keywords.json';

export type ScriptCommand = SelectKey | SelectTab | StoreScript | CheckScript | StoreHeader;

/** A removed key's two scripts as the fake held them (undefined: the sample script). */
export type SavedScripts = Record<ScriptTab, string | undefined>;

/** Every script the fake holds and its unsaved flags, for the undo history (`fake-history.ts`). */
export interface ScriptsCopy {
  readonly scripts: readonly (readonly [string, string])[];
  readonly changed: boolean;
  readonly changedProfiles: readonly string[];
}

export interface ScriptHost {
  state(): State;
  profiles(): ProfileView[];
  setProfile(index: number, profile: ProfileView): void;
  publish(change: Partial<Omit<State, 'type' | 'version'>>): void;
  ask(question: Omit<Question, 'type' | 'id' | 'choices' | 'devices' | 'buttons' | 'preview' | 'diff'>): Promise<unknown>;
  /** The selected slot's editor without its script and check: the name box text and whether a key is there. */
  keyEditor(profile: ProfileView, slot: number): KeyEditor;
}

/** The toy check's words, the compiler's own (`fake-keywords.json`); anything else first on a line is an error. */
const KNOWN = new Set([
  'MK_PLAY', 'USE_UH', 'USE_STDLIB',
  ...[FAKE_KEYWORDS.modifiers, FAKE_KEYWORDS.keys, FAKE_KEYWORDS.media_keys, FAKE_KEYWORDS.mouse_buttons,
    FAKE_KEYWORDS.commands, FAKE_KEYWORDS.functions].flat(),
]);

export const OK_TEXT = 'Code seems OK...';
const RELEASE_NOTICE = 'For advanced users only!\n\nLeave blank if unsure\n\nRead guide for more info';

export function toyCheck(text: string): EditorCheck {
  const lines = text.split('\n');
  for (const [index, line] of lines.entries()) {
    const word = line.trim().split(/\s+/)[0];
    if (word && !KNOWN.has(word)) return { ok: false, text: `Unknown command: ${word}`, line: index + 1 };
  }
  return { ok: true, text: OK_TEXT, line: null };
}

const SAMPLE_SCRIPTS: Record<string, string> = { Copy: 'CONTROL c', Play: 'MK_PLAY' };

export class FakeScripts {
  /** `profile name:slot:tab` to script, as the model holds it (without a last line break). */
  private readonly scripts = new Map<string, string>();
  private releaseShown = false;
  private check: EditorCheck | null = null;
  /** The listing checked last: an unforced check of the same listing is skipped (`script_editor_flow.check_syntax`). */
  private lastListing: string | null = null;
  /** Whether a script or the header changed since the load. */
  changed = false;
  /** The profiles whose scripts changed since the load or the last Save, and whether the header did (Save's preview). */
  readonly changedProfiles = new Set<string>();
  headerChanged = false;

  constructor(private readonly host: ScriptHost) {}

  /** A command's result: null for ok, or an error code with its message. */
  async handle(command: ScriptCommand): Promise<[ErrorCode, string] | null> {
    const state = this.host.state();
    if (!state.editable) return ['invalid', 'Nothing to edit yet: open a profile folder or connect a duckyPad first.'];
    switch (command.name) {
      case 'select_key':
        if (!state.visible_slots.includes(command.slot)) return ['invalid', 'slot not shown'];
        this.show({ selected_key: command.slot, tab: 'press' }, 'unforced');
        return null;
      case 'select_tab':
        if (state.selected_key === null) return null; // S3: the tabs do nothing without a key
        if (command.tab === 'release' && !this.releaseShown) {
          this.releaseShown = true;
          await this.host.ask({ kind: 'showinfo', title: 'howdy!', message: RELEASE_NOTICE });
        }
        this.show({ tab: command.tab }, 'none');
        return null;
      case 'store_script':
        if (command.profile !== state.selected_profile || command.slot !== state.selected_key || command.tab !== state.tab)
          return ['invalid', 'the text was typed for another profile, key or tab; send it before changing the selection'];
        this.store(command);
        return null;
      case 'check_script':
        this.show({}, command.force ? 'forced' : 'unforced');
        return null;
      case 'store_header':
        this.changed ||= command.text !== state.user_header;
        this.headerChanged ||= command.text !== state.user_header;
        this.host.publish({ user_header: command.text, header_check: toyCheck(command.text), unsaved: this.changed || state.unsaved });
        return null;
    }
  }

  /** A text the page handed over with `flushed`: stored, or dropped when its selection changed. */
  async applyFlushed(edit: FlushEdit): Promise<void> {
    if (edit.name === 'store_script' || edit.name === 'store_header') await this.handle(edit);
  }

  /** Another profile is selected: the check line clears, but the last listing checked stays (as the core's `refresh_profile`). */
  forget(): void {
    this.check = null;
  }

  /** Publish the selected key's editor again after another command changed the profile or the selection. */
  refresh(recheck: 'none' | 'unforced'): void {
    this.show({}, recheck);
  }

  /** `move_key` swapped the keys in `a` and `b` of the profile `profile`: their scripts move with them. */
  swap(profile: string, a: number, b: number): void {
    for (const tab of ['press', 'release'] as const) {
      const keyA = `${profile}:${a}:${tab}`;
      const keyB = `${profile}:${b}:${tab}`;
      const [scriptA, scriptB] = [this.scripts.get(keyA), this.scripts.get(keyB)];
      this.scripts.delete(keyA);
      this.scripts.delete(keyB);
      if (scriptA !== undefined) this.scripts.set(keyB, scriptA);
      if (scriptB !== undefined) this.scripts.set(keyA, scriptB);
    }
  }

  /** The key's two scripts as the model holds them (a sample script included), for a copy. */
  texts(profile: string, key: KeyView): Record<ScriptTab, string> {
    return { press: this.script(profile, key, 'press'), release: this.script(profile, key, 'release') };
  }

  /** `remove_key` emptied `slot`: a key named there later starts without scripts. Returns them for the undo. */
  take(profile: string, slot: number): SavedScripts {
    const saved: SavedScripts = { press: undefined, release: undefined };
    for (const tab of ['press', 'release'] as const) {
      saved[tab] = this.scripts.get(`${profile}:${slot}:${tab}`);
      // An empty string, not a delete, so the sample script of the old label does not come back.
      this.scripts.set(`${profile}:${slot}:${tab}`, '');
    }
    return saved;
  }

  /** The undo of `remove_key`: the key's scripts come back as `take` returned them. */
  put(profile: string, slot: number, saved: SavedScripts): void {
    for (const tab of ['press', 'release'] as const) {
      const key = `${profile}:${slot}:${tab}`;
      const script = saved[tab];
      if (script === undefined) this.scripts.delete(key);
      else this.scripts.set(key, script);
    }
  }

  /** `rename_profile`: the profile's scripts follow its new name, as the core's profile keeps them. */
  renameProfile(from: string, to: string): void {
    for (const [key, script] of this.entriesOf(from)) {
      this.scripts.delete(key);
      this.scripts.set(to + key.slice(from.length), script);
    }
  }

  /** `duplicate_profile`: the copy starts with the source's edited scripts. */
  copyProfile(from: string, to: string): void {
    for (const [key, script] of this.entriesOf(from)) this.scripts.set(to + key.slice(from.length), script);
  }

  /** `remove_profile`: a later profile of the same name starts without these scripts. */
  forgetProfile(name: string): void {
    for (const [key] of this.entriesOf(name)) this.scripts.delete(key);
  }

  /** The scripts of `profile`, as text to compare (the fake pad copies' snapshots). */
  profileScripts(profile: string): string {
    return JSON.stringify(this.entriesOf(profile).sort());
  }

  private entriesOf(profile: string): [string, string][] {
    return [...this.scripts].filter(([key]) => key.startsWith(`${profile}:`) && /^\d+:(press|release)$/.test(key.slice(profile.length + 1)));
  }

  /** The first edited script the toy check refuses, as Save's compile error names it (B8); null when all pass. */
  compileError(): string | null {
    for (const [key, script] of this.scripts) {
      const check = toyCheck(script);
      if (check.ok) continue;
      const [profile, slot, tab] = key.match(/^(.*):(\d+):(press|release)$/)!.slice(1);
      const line = script.split('\n')[(check.line ?? 1) - 1].trim();
      return `Profile "${profile}", key ${Number(slot) + 1}${tab === 'release' ? ' (on release)' : ''}:\nLine ${check.line}: ${line}\n${check.text}`;
    }
    return null;
  }

  /** A Save ended well: the scripts and the header as they are now count as saved. */
  markSaved(): void {
    this.changed = false;
    this.changedProfiles.clear();
    this.headerChanged = false;
  }

  /** A key's script marks as the core sends them: a press script that is not blank, and the scripts the toy check refuses. */
  marks(profile: string, key: KeyView): Pick<KeyView, 'has_press_script' | 'problems'> {
    const press = this.script(profile, key, 'press');
    const release = this.script(profile, key, 'release');
    const scripts = release.trim() ? [press, release] : [press];
    return { has_press_script: press.trim() !== '', problems: scripts.filter((script) => !toyCheck(script).ok).length };
  }

  /** Every script and the unsaved flags, for an undo step. */
  copy(): ScriptsCopy {
    return { scripts: [...this.scripts], changed: this.changed, changedProfiles: [...this.changedProfiles] };
  }

  /** An undo or redo: the scripts and flags of `copy`. */
  restore(copy: ScriptsCopy): void {
    this.scripts.clear();
    for (const [key, script] of copy.scripts) this.scripts.set(key, script);
    this.changed = copy.changed;
    this.changedProfiles.clear();
    for (const name of copy.changedProfiles) this.changedProfiles.add(name);
  }

  /** A new load: the scripts as loaded, and the header. */
  reset(loaded: ReadonlyMap<string, string> = new Map()): void {
    this.scripts.clear();
    loaded.forEach((script, key) => this.scripts.set(key, script));
    this.changed = false;
    this.changedProfiles.clear();
    this.headerChanged = false;
    this.check = null;
    this.lastListing = null;
  }

  private store(command: StoreScript): void {
    const profile = this.host.profiles()[command.profile];
    const shown = profile.keys.find((k) => k.slot === command.slot);
    if (!shown || this.script(profile.name, shown, command.tab) === command.text) return;
    this.scripts.set(`${profile.name}:${command.slot}:${command.tab}`, command.text);
    this.changed = true;
    this.changedProfiles.add(profile.name);
    const keys = profile.keys.map((k) => k.slot === command.slot && command.tab === 'release'
      ? { ...k, has_release_script: command.text.trim() !== '' } : k);
    this.host.setProfile(command.profile, { ...profile, keys });
    this.show({ unsaved: true }, 'none');
  }

  private script(profile: string, key: KeyView, tab: ScriptTab): string {
    return this.scripts.get(`${profile}:${key.slot}:${tab}`) ?? (tab === 'press' ? SAMPLE_SCRIPTS[key.label] ?? '' : '');
  }

  /** Publish the change with the selected key's editor, after the toy check of the shown script when asked. */
  private show(change: Partial<State>, recheck: 'none' | 'unforced' | 'forced'): void {
    const state = { ...this.host.state(), ...change };
    const index = state.selected_profile;
    const profile = index === null ? null : this.host.profiles()[index];
    let editor: KeyEditor | null = null;
    if (profile && state.selected_key !== null) {
      const key = profile.keys.find((k) => k.slot === state.selected_key);
      const script = key ? this.script(profile.name, key, state.tab) : '';
      if (key && (recheck === 'forced' || (recheck === 'unforced' && script !== this.lastListing))) {
        this.lastListing = script;
        this.check = toyCheck(script);
      }
      const base = this.host.keyEditor(profile, state.selected_key);
      editor = key ? { ...base, script, check: this.check } : base;
    }
    this.host.publish({ ...change, profile, key_editor: editor });
  }
}
