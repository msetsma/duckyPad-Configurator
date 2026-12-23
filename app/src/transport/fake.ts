// A stand-in for the shell and the core process, for tests and for work in a plain browser
// (`pnpm dev`). It keeps the rules of docs/f2-new-ui/core-protocol.md that the app needs so far:
// hello first, the state after an accepted hello, queries answered at once, versioned states,
// questions and flush requests that wait for their answer, and the close request.
import {
  OTHER_SESSION,
  PROTOCOL,
  type ClientMessage,
  type Command,
  type CoreMessage,
  type KeyNameLimitKind,
  type ErrorCode,
  type FlushEdit,
  type GitView,
  type Question,
  type ProfileView,
  type SaveResult,
  type State,
} from '../generated/core-protocol';
import type { CoreStatus, LogLevel, ShellEvent, Transport, WindowTheme } from './types';
import { profileNamePreview } from '../profileName';
import { FakeProfileSettings } from './fake-profile-settings';
import { runGridCommand } from './fake-key-grid';
import { FakeHistory, HISTORY_LABELS, textSlot, type ModelCopy, type Step, type Where } from './fake-history';
import { FakeSnippets } from './fake-snippets';
import { FakeKeyClipboard } from './fake-key-clipboard';
import { FakeKeySettings } from './fake-key-settings';
import type { KeySettingCommand } from './fake-key-settings';
import { fakeExport, fakeImport } from './fake-transfer';
import { FakeScripts } from './fake-script-editor';
import FAKE_KEYWORDS from './fake-keywords.json';
import { contractTree, fakeTree, type FakeTree } from './fake-tree';
import { fakeGit, NO_REPO } from './fake-git';
import { fakeSave, type FakeSaveSetup, type SaveHost } from './fake-save';
import { DEFAULT_CONNECT, FW_UNKNOWN, fakeConnect, type ConnectHost, type FakeConnectSetup } from './fake-connect';
import { DEFAULT_FLASH, fakeFlash, type FakeFlashSetup, type FlashHost } from './fake-flash';
import {
  DEFAULT_PAD_COPIES, FAKE_LIBRARY, FakePadCopies, deployChanges, type DeployEnd, type FakePadCopySetup, type PadCopyHost,
} from './fake-pad-copies';

export interface FakeOptions {
  /** The protocol the fake core speaks; another value than the app's makes it refuse the hello. */
  protocol?: number;
  /** Delay of each core message in ms (0: next macrotask). */
  delay?: number;
  pickerPath?: string | null;
  /** Start behind the `other_session` gate, as a core whose lock another core holds; `endOperation` opens it. */
  otherSession?: boolean;
}

const IDLE: Omit<State, 'version'> = {
  type: 'state',
  operation: null,
  unsaved: false,
  target_unknown: false,
  root_path: '',
  loads: 0,
  device_model: 'unknown',
  connection: 'none',
  profile_names: [],
  profile_summaries: [],
  // The editor fields as the core sends them before a load.
  editable: false,
  max_profiles: 63,
  selected_profile: null,
  profile: null,
  expansion_page: 0,
  visible_slots: [...Array(26).keys(), 36, 37, 38, 39, 40, 41, 42, 43],
  key_name_limit: null,
  selected_key: null,
  tab: 'press',
  key_editor: null,
  history: { undo: null, redo: null },
  clipboard: null,
  snippets: [],
  user_header: '',
  header_check: null,
  app_update: null,
  stdlib_fetch: null,
  fw_update: FW_UNKNOWN,
  connect_hint: null,
  backups_dir: '/appdata/profile_backups',
  settings: { backup_keep: 20, ui_scale: 1, save_preview: true, deploy_preview: true, library_root: FAKE_LIBRARY },
  git: null,
  pad_copy: null,
  pad_connected: false,
  deploy_line: null,
  marks: { profiles: [], removed: 0, header: false, count: 0 },
  pad_copies: [],
};

type Waiter = (value: unknown) => void;

type KeyCommand = Extract<Command, { name: KeySettingCommand['name'] | 'rename_key' }>;

/** `State.key_name_limit`: the 2020 hint on a 2020, else the Pro hint for the profile's layout. */
function nameLimit(model: State['device_model'], profile: ProfileView | null): KeyNameLimitKind | null {
  if (!profile) return null;
  if (model === 'dp20') return 'dp20';
  return profile.landscape ? 'landscape' : 'portrait';
}

export class FakeCore implements Transport {
  readonly name = 'fake';
  readonly protocol: number;
  private readonly delay: number;
  private readonly pickerPath: string | null;
  private state: State = { ...IDLE, version: 0 };
  private profiles: ProfileView[] = [];
  /** The profiles the target holds: as loaded, then as last saved. */
  private savedProfiles: ProfileView[] = [];
  /** Whether Save showed the skipped-items notice since the load. */
  private noticeTaken = false;
  /** The target holds no compiled key files yet (`FakeTree.uncompiled`), until a Save ends well. */
  private uncompiled = false;
  /** The profiles that use the user header (`FakeTree.headerUsers`). */
  private headerUsers: readonly string[] = [];
  /** What the fake target holds besides the model, for Save (tests change it). */
  /** The repository of the folder the next Open folder loads (F5). */
  git: GitView = NO_REPO;
  saveSetup: FakeSaveSetup = { skipped: [], staleKeyFiles: [], failSync: false };
  /** What the fake scan finds for Connect (tests change it). */
  connectSetup: FakeConnectSetup = DEFAULT_CONNECT;
  /** How many profiles Open folder and Connect load: the two samples, or generated ones up to this (tests change it). */
  profileCount = 2;
  /** How a fake firmware update ends (tests change it). */
  flashSetup: FakeFlashSetup = DEFAULT_FLASH;
  /** The pad copies in the library and whether Connect finds the pad changed (F8; `fake-pad-copies.ts`). */
  padCopySetup: FakePadCopySetup = DEFAULT_PAD_COPIES;
  private attached = false;
  private exitCode: number | null = null;
  private exited = false;
  private readonly messageFns = new Set<(msg: unknown) => void>();
  private readonly shellFns = new Set<(event: ShellEvent) => void>();
  /** Every message the UI sent, for tests. */
  readonly sent: ClientMessage[] = [];
  /** Every message the fake sent to the UI, for tests. */
  readonly emitted: CoreMessage[] = [];
  /** Every text edit the UI sent with `flushed`, for tests. */
  readonly flushed: FlushEdit[] = [];
  /** Every link (`open_link`) and app-data folder (`open_app_folder`) the core was asked to open, for tests. */
  readonly opened: string[] = [];
  /** Every line the page logged (`log`), for tests. */
  readonly logged: { level: LogLevel; message: string }[] = [];
  /** Every zip a fake Export wrote, for tests. */
  readonly exported: string[] = [];
  /** The folder each picker the page opened started in (null: the OS's choice), for tests. */
  readonly pickedIn: (string | null)[] = [];
  /** Every release the page asked to install, for tests. */
  readonly installed: string[] = [];
  /** Why a fake update install fails, or null when it succeeds (tests change it). */
  updateError: string | null = null;
  private readonly waiters = new Map<number, Waiter>();
  private nextQuestion = 1;
  /** The undo and redo of the model edits (`State.history`). */
  private readonly history = new FakeHistory();
  /** The model before each edit still waiting for its reply, by command id: the reply records the step. */
  private readonly before = new Map<number, { label: string; copy: ModelCopy; fingerprint: string; textSlot: string | null }>();
  private readonly settings = new FakeProfileSettings();
  private readonly keySettings = new FakeKeySettings(this.settings);
  private readonly scripts = new FakeScripts({
    state: () => this.state,
    profiles: () => this.profiles,
    setProfile: (index, profile) => void (this.profiles[index] = profile),
    publish: (change) => this.publish(change),
    ask: (question) => this.ask(question),
    // The key settings fake builds the name box text, so the panel and the script box share one editor.
    keyEditor: (profile, slot) => this.keySettings.editor(profile, slot, this.state.device_model),
  });
  private readonly clipboard = new FakeKeyClipboard({
    state: () => this.state,
    profiles: () => this.profiles,
    setProfile: (index, profile) => void (this.profiles[index] = profile),
    publish: (change) => this.publish(change),
    unsaved: () => this.unsaved(),
    scripts: this.scripts,
    keySettings: this.keySettings,
  });

  private readonly library = new FakeSnippets(this.clipboard, (snippets) => this.publish({ snippets }));
  private readonly padCopies = new FakePadCopies(this.padCopyHost());

  constructor(options: FakeOptions = {}) {
    this.protocol = options.protocol ?? PROTOCOL;
    this.delay = options.delay ?? 0;
    this.pickerPath = options.pickerPath === undefined ? '/example/profiles' : options.pickerPath;
    if (options.otherSession) this.state = { ...this.state, operation: OTHER_SESSION };
  }

  // --- Transport -------------------------------------------------------------

  async send(msg: ClientMessage): Promise<void> {
    if (this.exited) throw new Error('core not running');
    this.sent.push(msg);
    if (msg.type === 'hello') {
      this.settleAll(); // a new page: the open question gets no answer (client rule 6)
      this.attached = msg.protocol === this.protocol;
      this.emit({ type: 'hello', protocol: this.protocol, accepted: this.attached, pid: 4242, frozen: false, keywords: FAKE_KEYWORDS });
      if (this.attached) this.emit(this.state);
      return;
    }
    if (msg.type === 'answer') return this.settle(msg.id, msg.value);
    if (msg.type === 'flushed') {
      this.flushed.push(...msg.edits);
      for (const edit of msg.edits) {
        if (edit.name === 'rename_key') this.keyEdit(edit);
        else await this.scripts.applyFlushed(edit);
      }
      return this.settle(msg.id, msg.edits);
    }
    if (!this.attached) return this.reply(msg.id, 'no_hello', 'send hello first');
    const command = msg.command;
    if (command.name === 'get_state') {
      this.emit(this.state);
      return this.reply(msg.id);
    }
    // Behind the other_session gate nothing was loaded or edited: the window may close at once.
    if (this.state.operation === OTHER_SESSION && command.name === 'close_request') return this.reply(msg.id);
    if (this.state.operation) return this.reply(msg.id, 'refused', `${this.state.operation} is running`);
    this.beforeEdit(msg.id, command);
    switch (command.name) {
      case 'open_folder':
      case 'connect':
        return void this.operation(msg.id, command.name, async () => {
          if ((await this.requestFlush()) === undefined) return 'cancelled';
          // F8: with a pad copy open, Connect asks only when it opens another copy (`fake-pad-copies.ts`).
          if ((command.name !== 'connect' || !this.state.pad_copy) && !(await this.mayReplace())) return;
          if (command.name === 'connect') return fakeConnect(this.connectHost());
          return this.openFolder(command.path ?? null);
        });
      case 'new_profile':
      case 'duplicate_profile':
      case 'rename_profile': {
        const index = this.state.selected_profile;
        const source = index === null ? null : this.profiles[index];
        const rename = command.name === 'rename_profile';
        const { name, clash } = profileNamePreview(command.new_name, this.state.profile_names, rename ? index : null);
        if (!name || clash >= 0 || (!rename && this.profiles.length >= this.state.max_profiles)) return this.reply(msg.id);
        if (rename && index !== null && source) {
          this.scripts.renameProfile(source.name, name);
          this.profiles[index] = { ...source, name };
          this.select(index);
        } else if (command.name === 'new_profile' || (command.name === 'duplicate_profile' && source)) {
          const row = index === null ? this.profiles.length : index + 1;
          const profile = command.name === 'duplicate_profile' && source ? { ...source, name } : {
            name, bg_color: '#5416b4', kd_color: null, dim_unused: true, landscape: false,
            upper_halfstep: false, lower_halfstep: false, keys: [],
          };
          if (command.name === 'duplicate_profile' && source) this.scripts.copyProfile(source.name, name);
          this.profiles.splice(row, 0, profile);
          this.select(row);
        }
        return this.reply(msg.id);
      }
      case 'move_profile': {
        const index = this.state.selected_profile;
        if (index === null) return this.reply(msg.id);
        const next = index + (command.direction === 'up' ? -1 : 1);
        if (this.profiles[next]) {
          [this.profiles[index], this.profiles[next]] = [this.profiles[next], this.profiles[index]];
          this.select(next);
        }
        return this.reply(msg.id);
      }
      case 'move_profile_to': {
        const { source, target } = command;
        if (!this.profiles[source] || !this.profiles[target]) return this.reply(msg.id, 'invalid', 'Unknown profile');
        this.profiles.splice(target, 0, ...this.profiles.splice(source, 1));
        this.select(target);
        return this.reply(msg.id);
      }
      case 'remove_profile': {
        const index = this.state.selected_profile;
        if (index === null) return this.reply(msg.id);
        const name = this.profiles[index].name;
        return void this.operation(msg.id, command.name, async () => {
          const yes = await this.ask({ kind: 'askyesno_warning', title: 'Remove profile', message: 'Remove profile "' + name + '" and all its keys?\n\nUndo (Ctrl+Z) brings it back.',
            buttons: { yes: 'Remove profile', no: 'Cancel', danger: true } });
          if (yes === true) {
            this.profiles.splice(index, 1);
            this.scripts.forgetProfile(name);
            // The core selects the new last row after removing the last one (PR-7).
            this.select(this.profiles.length ? Math.min(index, this.profiles.length - 1) : null);
          }
        });
      }
      case 'select_profile': {
        if (!this.profiles[command.index]) return this.reply(msg.id, 'invalid', 'Unknown profile');
        this.select(command.index, this.state.unsaved);
        return this.reply(msg.id);
      }
      case 'turn_page': {
        const page = (this.state.expansion_page + (command.direction === 'next' ? 1 : 3)) % 4;
        const channels = Array.from({ length: 8 }, (_, i) => 36 + page * 8 + i);
        // A page change hides the script panel and clears the key selection (G20).
        this.publish({ expansion_page: page, visible_slots: [...this.state.visible_slots.filter((n) => n < 36), ...channels],
          selected_key: null, key_editor: null });
        return this.reply(msg.id);
      }
      case 'set_profile_color':
      case 'set_keydown_color':
      case 'set_keydown_color_enabled':
      case 'set_dim_unused':
      case 'set_halfstep': {
        const index = this.state.selected_profile;
        if (index === null) return this.reply(msg.id, 'invalid', 'Select a profile first.');
        const profile = this.settings.edit(this.profiles[index], command);
        // Every profile setting but the half-step boxes redraws the profile, which clears the key
        // selection (`key_grid_flow.refresh_profile`); a key-down colour while that box is off does nothing.
        const refresh = command.name !== 'set_halfstep' && (command.name !== 'set_keydown_color' || this.profiles[index].kd_color !== null);
        this.profiles[index] = profile;
        this.publish({ profile, unsaved: this.unsaved(), ...(refresh ? { selected_key: null, key_editor: null } : {}) });
        return this.reply(msg.id);
      }
      case 'move_key':
      case 'set_landscape': {
        const index = this.state.selected_profile;
        if (!this.state.editable || index === null) return this.reply(msg.id, 'invalid', 'Select a profile first.');
        const before = this.profiles[index];
        const change = runGridCommand(command, before, this.state.visible_slots, this.state.device_model, this.state.selected_key);
        if (!change) return this.reply(msg.id, 'invalid', 'That slot is not shown.');
        if (command.name === 'move_key' && change.profile !== before) this.scripts.swap(before.name, command.source, command.destination);
        this.profiles[index] = change.profile;
        if (change.selected_key !== null) this.keySettings.select(change.profile, change.selected_key);
        // A swap shows the dragged key's new slot on the On Press tab, as `click_key` does.
        const { key_editor: _editor, ...rest } = change;
        this.publish({ ...rest, tab: command.name === 'move_key' ? 'press' : this.state.tab, unsaved: this.unsaved() });
        this.scripts.refresh(command.name === 'move_key' ? 'unforced' : 'none');
        return this.reply(msg.id);
      }
      case 'select_key': {
        const index = this.state.selected_profile;
        if (index !== null && this.state.visible_slots.includes(command.slot)) this.keySettings.select(this.profiles[index], command.slot);
        const error = await this.scripts.handle(command);
        return error ? this.reply(msg.id, ...error) : this.reply(msg.id);
      }
      case 'undo':
      case 'redo':
        return this.undoRedo(msg.id, command.name);
      case 'save_snippet':
      case 'insert_snippet':
      case 'rename_snippet':
      case 'remove_snippet':
        return this.keyCommandResult(msg.id, this.library.handle(command));
      case 'duplicate_key':
        return this.keyCommandResult(msg.id, this.clipboard.duplicate(command.slot));
      case 'copy_key':
      case 'paste_key':
        return this.keyCommandResult(msg.id, this.clipboard.handle(command));
      case 'rename_key':
      case 'remove_key':
      case 'set_key_color':
      case 'set_key_custom_color':
      case 'set_allow_abort':
      case 'set_dont_repeat':
        return this.keyCommand(msg.id, command);
      case 'select_tab':
      case 'store_script':
      case 'check_script':
      case 'store_header': {
        const error = await this.scripts.handle(command);
        return error ? this.reply(msg.id, ...error) : this.reply(msg.id);
      }
      case 'set_library_root':
        // The fake has no last-open copy to reopen, so it settles the page's start-up command at once: no flush,
        // no busy frame, and no question id taken (the core runs it as an operation, F8 §8).
        await this.padCopies.run(command);
        return this.reply(msg.id);
      case 'set_deploy_preview':
        if (typeof command.on !== 'boolean') return this.reply(msg.id, 'bad_message', 'on: true or false');
        this.publish({ settings: { ...this.state.settings, deploy_preview: command.on } });
        return this.reply(msg.id);
      case 'deploy':
      case 'open_pad_copy':
      case 'new_pad_copy':
      case 'rename_pad_copy':
        return void this.operation(msg.id, command.name, async () => {
          if ((await this.requestFlush()) === undefined) return 'cancelled';
          return this.padCopies.run(command);
        });
      case 'git_init':
      case 'git_refresh':
      case 'git_commit':
      case 'git_push':
      case 'git_pull':
        return void this.operation(msg.id, command.name, async () => {
          if ((await this.requestFlush()) === undefined) return 'cancelled';
          const { behind } = this.git;
          this.git = await fakeGit(command, this.git, this.saveHost());
          // A pull loads the folder again (`reload_folder`), here with another user header.
          if (this.git.behind < behind) {
            this.loadTree(this.state.root_path, this.state.device_model === 'pro' ? 'pro' : 'dp20', 'local_dir', FW_UNKNOWN);
            this.publish({ user_header: 'REM pulled' });
          }
          this.publish({ git: this.git });
        });
      case 'save':
        return void this.operation(msg.id, command.name, async () => {
          if ((await this.requestFlush()) === undefined) return 'cancelled';
          await fakeSave(this.saveHost());
        });
      case 'close_request':
        return void this.close(msg.id);
      case 'flash_firmware':
        // F17: the flush first, so the unsaved question sees every edit.
        return void this.operation(msg.id, command.name, async () => {
          if ((await this.requestFlush()) === undefined) return 'cancelled';
          await fakeFlash(this.flashHost(), command);
        });
      case 'fetch_stdlib':
        this.publish({ stdlib_fetch: { running: true, result: null } });
        this.reply(msg.id);
        this.later(() => this.publish({ stdlib_fetch: { running: false, result: 'SUCCESS' } }));
        return;
      case 'open_link':
        // The firmware label's click opens a page only while the label offers an update (D8).
        if (command.link !== 'firmware_update' || this.state.fw_update.update_available) this.opened.push(`link:${command.link}`);
        return this.reply(msg.id);
      case 'set_backup_keep':
        if (!Number.isInteger(command.keep) || command.keep < 1) return this.reply(msg.id, 'bad_message', 'keep: a whole number >= 1');
        this.publish({ settings: { ...this.state.settings, backup_keep: command.keep } });
        return this.reply(msg.id);
      case 'set_save_preview':
        if (typeof command.on !== 'boolean') return this.reply(msg.id, 'bad_message', 'on: true or false');
        this.publish({ settings: { ...this.state.settings, save_preview: command.on } });
        return this.reply(msg.id);
      case 'open_app_folder':
        return void this.operation(msg.id, command.name, async () => {
          if (command.folder === 'backups')
            await this.ask({ kind: 'showinfo', title: 'Backups', message: 'All your backups are here!\n\nCopy back to SD card to restore' });
          this.opened.push(`folder:${command.folder}`);
        }, false);
      case 'import_profile':
      case 'export_profiles':
        // As every operation, the pending edits come first; with nothing loaded the core shows its error.
        return void this.operation(msg.id, command.name, async () => {
          if ((await this.requestFlush()) === undefined) return 'cancelled';
          if (!this.state.editable)
            return void await this.ask({ kind: 'showerror', title: 'Error', message: 'Nothing to import into or export yet.' });
          this.beforeEdit(msg.id, command); // again: Import's step starts after the flushed text
          const names = this.state.profile_names;
          if (command.name === 'export_profiles') {
            if (command.profiles.some((row) => !names[row])) return 'invalid';
            this.exported.push(...(await fakeExport((q) => this.ask(q), names, command.profiles, command.folder ?? null) ?? []));
            return;
          }
          const profile = await fakeImport((q) => this.ask(q), names, this.state.max_profiles);
          if (profile) {
            this.profiles.push(profile);
            this.select(this.state.selected_profile);
          }
        });
    }
    this.reply(msg.id, 'bad_message', `unknown command ${JSON.stringify(command)}`);
  }

  async onMessage(fn: (msg: unknown) => void) {
    this.messageFns.add(fn);
    return () => void this.messageFns.delete(fn);
  }

  async onShell(fn: (event: ShellEvent) => void) {
    this.shellFns.add(fn);
    return () => void this.shellFns.delete(fn);
  }

  async coreStatus(): Promise<CoreStatus> {
    return { startError: null, exited: this.exited, exitCode: this.exitCode, logPath: null };
  }

  async pickPath(_kind: 'askdirectory' | 'askopenfilename', _title: string | null, directory?: string): Promise<string | null> {
    this.pickedIn.push(directory ?? null);
    return this.pickerPath;
  }

  async setWindowTheme(_theme: WindowTheme): Promise<void> {}

  async setWindowTitle(title: string): Promise<void> {
    document.title = title;
  }

  /** The last webview zoom the page set; in a plain browser the page is zoomed with CSS instead. */
  zoom = 1;

  async setZoom(factor: number): Promise<void> {
    this.zoom = factor;
    document.documentElement.style.setProperty('zoom', String(factor));
  }

  async log(level: LogLevel, message: string): Promise<void> {
    this.logged.push({ level, message });
  }

  async installAppUpdate(tag: string): Promise<void> {
    await new Promise<void>((resolve) => this.later(resolve));
    if (this.updateError !== null) throw this.updateError;
    this.installed.push(tag);
  }

  // --- test controls -----------------------------------------------------------

  /** An operation starts, as when the core accepts Connect or Save. */
  startOperation(name: string): void {
    this.publish({ operation: name });
  }

  endOperation(): void {
    this.publish({ operation: null });
  }

  publish(change: Partial<Omit<State, 'type' | 'version' | 'profile_summaries'>>): void {
    const next = { ...this.state, ...change, ...this.marked('profile' in change ? change.profile ?? null : this.state.profile) };
    this.state = { ...next, history: this.history.view(), version: this.state.version + 1 };
    if (this.attached) this.emit(this.state);
  }

  /** A question of the running command; resolves with the UI's answer, or undefined when a hello settled it. */
  ask(question: Omit<Question, 'type' | 'id' | 'choices' | 'devices' | 'buttons' | 'preview' | 'diff'>
    & Partial<Pick<Question, 'choices' | 'devices' | 'buttons' | 'preview' | 'diff'>>): Promise<unknown> {
    const id = this.nextQuestion++;
    this.emit({ type: 'question', id, choices: [], devices: [], buttons: null, preview: null, diff: null, ...question });
    return new Promise((resolve) => this.waiters.set(id, resolve));
  }

  /** The core's flush request; resolves with the UI's pending edits, or undefined when a hello settled it. */
  requestFlush(): Promise<unknown> {
    const id = this.nextQuestion++;
    this.emit({ type: 'flush', id });
    return new Promise((resolve) => this.waiters.set(id, resolve));
  }

  status(text: string): void {
    this.emit({ type: 'status', text });
  }

  progress(text: string): void {
    this.emit({ type: 'progress', text });
  }

  /** The shell's close request (the window's close button), with its negative id. */
  requestClose(id = -1): void {
    void this.send({ type: 'cmd', id, command: { name: 'close_request' } });
  }

  /** A line the core could not tie to a command. */
  error(code: ErrorCode, message: string): void {
    this.emit({ type: 'error', error: { code, message } });
  }

  /** A stdout line that is not JSON. */
  garbage(line: string): void {
    this.later(() => this.shellFns.forEach((fn) => fn({ kind: 'core-garbage', line })));
  }

  /** The core process ends. */
  exit(code: number | null): void {
    this.exited = true;
    this.exitCode = code;
    this.later(() => this.shellFns.forEach((fn) => fn({ kind: 'core-exit', code })));
  }

  // --- internals ---------------------------------------------------------------

  /** `profile` with each key's script marks, and a summary per profile row, as the core builds them from the model. */
  private marked(profile: ProfileView | null): Pick<State, 'profile' | 'profile_summaries' | 'marks'> {
    const keys = (p: ProfileView) => p.keys.map((key) => ({ ...key, ...this.scripts.marks(p.name, key) }));
    return {
      marks: this.unsavedMarks(),
      profile: profile && { ...profile, keys: keys(profile) },
      profile_summaries: this.profiles.map((p) => ({
        bg_color: p.bg_color, keys: p.keys.length, problems: keys(p).reduce((sum, key) => sum + key.problems, 0),
      })),
    };
  }

  /** `State.marks` (F8): a row per profile that differs from the saved one of its name, by slot. */
  private unsavedMarks(): State['marks'] {
    const saved = new Map(this.savedProfiles.map((p, index) => [p.name, { p, index }]));
    const rows = this.profiles.map((p, index) => {
      const twin = saved.get(p.name);
      const slotsOf = (q: ProfileView | undefined) => new Map((q?.keys ?? []).map((key) => [key.slot, JSON.stringify(key)]));
      const now = slotsOf(p);
      const before = slotsOf(twin?.p);
      const slots = [...new Set([...now.keys(), ...before.keys()])].sort((a, b) => a - b)
        .filter((slot) => now.get(slot) !== before.get(slot));
      return { changed: !twin || twin.index !== index || JSON.stringify(twin.p) !== JSON.stringify(p), slots };
    });
    const names = new Set(this.profiles.map((p) => p.name));
    const removed = this.savedProfiles.filter((p) => !names.has(p.name)).length;
    return { profiles: rows, removed, header: false, count: rows.filter((row) => row.changed).length + removed };
  }

  private padCopyHost(): PadCopyHost {
    return {
      state: () => this.state,
      setup: () => this.padCopySetup,
      ask: (question) => this.ask(question),
      publish: (change) => this.publish(change),
      save: () => fakeSave(this.saveHost()),
      load: (root, model, empty) => this.loadTree(root, model === 'pro' ? 'pro' : 'dp20', 'local_dir', this.state.fw_update, empty),
      saved: () => this.savedProfiles,
      snapshot: () => this.copySnapshot(),
      mayReplace: () => this.mayReplace(),
      deployWrite: async (last, preview) => {
        // Deploy is Save on the pad (F8 §4): Save's checks and steps, against the pad's profiles (L), not the copy.
        let end: DeployEnd = 'not_written';
        const host: SaveHost = {
          ...this.saveHost(),
          targetNames: () => [...last.keys()],
          changes: () => deployChanges(this.copySnapshot(), last),
          syncStarted: () => void (end = 'interrupted'),
          saved: () => void (end = 'done'),
        };
        const connection = this.state.pad_copy?.model === 'pro' ? 'usb_drive' : 'hid';
        await fakeSave(host, { connection, preview, asksDelete: true });
        return end;
      },
    };
  }

  /** The saved profiles with their scripts, by name, for the pad copies' compares (`fake-pad-copies.ts`). */
  private copySnapshot(): ReadonlyMap<string, string> {
    return new Map(this.savedProfiles.map((p) => [p.name, JSON.stringify([p, this.scripts.profileScripts(p.name)])]));
  }

  /** The unsaved question before a load replaces the model (B142); true when there is nothing to lose or Yes. */
  private async mayReplace(): Promise<boolean> {
    return !this.state.unsaved || await this.ask({ kind: 'askyesno_warning', title: 'Unsaved changes',
      message: 'Some changes are not saved. Connecting replaces them.\n\nConnect without saving?' }) === true;
  }

  private profilesChanged(): boolean {
    return JSON.stringify(this.profiles) !== JSON.stringify(this.savedProfiles);
  }

  /** Whether the profiles, a script or the header differ from the load or the last Save, or a sync did not end well. */
  private unsaved(): boolean {
    return this.profilesChanged() || this.scripts.changed || this.state.target_unknown;
  }

  /** Open folder after its unsaved question: the folder, the source and target models, then the load. */
  private async openFolder(given: string | null): Promise<ErrorCode | void> {
    const path = given ?? await this.ask({ kind: 'askdirectory', title: null, message: null });
    if (typeof path !== 'string' || !path) return;
    const source = await this.ask({
      kind: 'askyesno', title: null, message: 'Which duckyPad model was this backup made from?',
      buttons: { yes: 'Open as Pro', no: 'Open as 2020', danger: false },
    });
    if (typeof source !== 'boolean') return 'cancelled';
    const pro = await this.ask({
      kind: 'askyesno', title: null, message: 'Which duckyPad are you planning to use this backup on?',
      buttons: { yes: 'Use on Pro', no: 'Use on 2020', danger: false },
    });
    if (typeof pro !== 'boolean') return 'cancelled';
    this.loadTree(path, pro ? 'pro' : 'dp20', 'local_dir', FW_UNKNOWN);
  }

  /** The sample profiles as the loaded tree of `root`, the first one selected (`select_root_folder`). */
  private loadTree(root: string, model: 'pro' | 'dp20', connection: State['connection'], fw: State['fw_update'], empty = false): void {
    const pro = model === 'pro';
    const tree: FakeTree = empty ? { profiles: [], scripts: new Map() } : contractTree(root) ?? fakeTree(this.profileCount);
    this.profiles = [...tree.profiles];
    this.savedProfiles = [...tree.profiles];
    this.noticeTaken = false;
    this.uncompiled = !!tree.uncompiled;
    this.headerUsers = tree.headerUsers ?? [];
    this.scripts.reset(tree.scripts);
    this.history.clear();
    this.publish({
      target_unknown: false, fw_update: fw, git: connection === 'local_dir' ? this.git : null,
      root_path: root, loads: this.state.loads + 1, device_model: model, connection,
      profile_names: this.profiles.map((profile) => profile.name), editable: true, max_profiles: pro ? 63 : 31, unsaved: false,
      selected_profile: tree.profiles.length ? 0 : null, profile: tree.profiles[0] ?? null, expansion_page: 0,
      selected_key: null, key_editor: null, tab: 'press', user_header: '', header_check: null,
      key_name_limit: nameLimit(model, tree.profiles[0]),
      visible_slots: pro ? IDLE.visible_slots : IDLE.visible_slots.filter((slot) => slot < 20 && slot % 4 !== 3),
    });
  }

  /** Connect's view of the fake: the scan setup, the folder fallback and the device load (`fake-connect.ts`). */
  private connectHost(): ConnectHost {
    return {
      setup: () => this.connectSetup,
      ask: (question) => this.ask(question),
      status: (text) => this.status(text),
      progress: (text) => this.progress(text),
      openFolder: async () => void await this.openFolder(null),
      // F8: the pad loads into a scratch session; the editor gets the pad's copy, a local folder in the library.
      load: async (device, root, label) => {
        if (device.model === 'unknown') return;
        this.publish({ fw_update: label });
        await this.padCopies.connected(device.model, device.serial);
      },
      opened: (link) => void this.opened.push(`link:${link}`),
      hint: (hint) => this.publish({ connect_hint: hint }),
    };
  }

  /** Save's view of the fake: the model, the target and the status lines (`fake-save.ts`). */
  private flashHost(): FlashHost {
    const connected = () => this.state.connection === 'usb_drive' || this.state.connection === 'hid';
    return {
      setup: () => this.flashSetup,
      ask: (question) => this.ask(question),
      progress: (text) => this.progress(text),
      connected,
      unsaved: () => this.state.unsaved,
      copyOpen: () => this.state.pad_copy !== null,
      // As a failed Connect leaves it: the model stays loaded, every edit, Save, Import and Export are off.
      changed: () => this.publish(connected() ? { fw_update: FW_UNKNOWN, editable: false, selected_key: null, key_editor: null }
        : { fw_update: FW_UNKNOWN }),
    };
  }

  private saveHost(): SaveHost {
    return {
      state: () => this.state,
      names: () => this.profiles.map((profile) => profile.name),
      targetNames: () => this.savedProfiles.map((profile) => profile.name),
      setup: () => this.saveSetup,
      noticeTaken: () => this.noticeTaken,
      takeNotice: () => void (this.noticeTaken = true),
      settleStale: () => void (this.saveSetup = { ...this.saveSetup, staleKeyFiles: [] }),
      compileError: () => this.scripts.compileError(),
      ask: (question) => this.ask(question),
      status: (text) => this.status(text),
      progress: (text) => this.progress(text),
      syncStarted: () => this.publish({ target_unknown: true, unsaved: true }),
      feedback: (message) => this.emit(message),
      changes: () => this.saveChanges(),
      saved: () => {
        this.savedProfiles = [...this.profiles];
        this.uncompiled = false;
        this.scripts.markSaved();
        this.publish({ target_unknown: false, unsaved: false });
        if (this.state.pad_copy) this.publish({ deploy_line: this.padCopies.line() });
      },
    };
  }

  /**
   * The profiles a Save would add, change and remove, as `save_changes` reads the plan. A toy: an edited script counts
   * as a change of its profile; the header, a new profile list or a new order as a change outside the profiles (the
   * header and profile list files), and the header also as a change of the profiles that use it; every kept profile
   * of an uncompiled target as changed.
   */
  private saveChanges(): SaveResult {
    const before = new Map(this.savedProfiles.map((profile) => [profile.name, JSON.stringify(profile)]));
    const names = this.profiles.map((profile) => profile.name);
    const changed = this.profiles.filter((profile) => before.has(profile.name) && (this.uncompiled
      || before.get(profile.name) !== JSON.stringify(profile) || this.scripts.changedProfiles.has(profile.name)
      || (this.scripts.headerChanged && this.headerUsers.includes(profile.name))));
    return {
      type: 'save_result',
      added: names.filter((name) => !before.has(name)).sort(),
      changed: changed.map((profile) => profile.name).sort(),
      removed: [...before.keys()].filter((name) => !names.includes(name)).sort(),
      other: this.scripts.headerChanged || names.join('\n') !== [...before.keys()].join('\n'),
    };
  }

  private keyCommand(id: number, command: KeyCommand): void {
    return this.keyCommandResult(id, this.keyEdit(command));
  }

  private keyCommandResult(id: number, error: [ErrorCode, string] | null): void {
    return error ? this.reply(id, ...error) : this.reply(id);
  }

  /** The key commands of slice 4.5 on the selected profile and key, as the core's editor runs them; null for ok. */
  private keyEdit(command: KeyCommand): [ErrorCode, string] | null {
    const index = this.state.selected_profile;
    if (index === null) return ['invalid', 'Select a profile first.'];
    const slot = this.state.selected_key;
    if (slot === null) return null;
    const model = this.state.device_model;
    let profile = this.profiles[index];
    if (command.name === 'rename_key') {
      if (command.profile !== index || command.slot !== slot)
        return ['invalid', 'the text was typed for another profile, key or tab; send it before changing the selection'];
      profile = this.keySettings.rename(profile, command, model);
    } else {
      if (command.name === 'remove_key') {
        const key = profile.keys.find((k) => k.slot === slot);
        if (key) this.scripts.take(profile.name, slot);
      }
      profile = this.keySettings.edit(profile, slot, command);
    }
    this.profiles[index] = profile;
    this.publish({ unsaved: this.unsaved() });
    this.scripts.refresh('none');
    return null;
  }

  private where(): Where {
    return { row: this.state.selected_profile, slot: this.state.selected_key, tab: this.state.tab };
  }

  private fingerprint(): string {
    // As the core's `take_snapshot`: the keys and their scripts as the editor shows them (a sample script included).
    return JSON.stringify(this.profiles.map((profile) => [profile, profile.keys.map((key) => this.scripts.texts(profile.name, key))]));
  }

  /** Before an edit that may change the model: its copy, kept until the reply (`core_process.history`). */
  private beforeEdit(id: number, command: Command): void {
    const label = HISTORY_LABELS[command.name];
    if (!label || !this.state.editable) return;
    const slot = textSlot(command);
    const where = command.name === 'move_key' ? { ...this.where(), slot: command.source } : this.where();
    const made = (command.name === 'rename_key' || command.name === 'store_script')
      && !this.profiles[command.profile]?.keys.some((key) => key.slot === command.slot);
    this.before.set(id, {
      label: made ? 'new key' : label, textSlot: slot, fingerprint: this.fingerprint(),
      copy: { profiles: [...this.profiles], scripts: this.scripts.copy(), where },
    });
  }

  /** At an edit's reply: a step when it ended well and changed the model; the state shows it before the reply. */
  private afterEdit(id: number, code?: ErrorCode): void {
    const before = this.before.get(id);
    if (!before) return;
    this.before.delete(id);
    if (code) return;
    const step: Step = { label: before.label, before: before.copy, after: this.where(), textSlot: before.textSlot };
    const shown = this.history.view();
    this.history.record(step, before.fingerprint !== this.fingerprint());
    const now = this.history.view();
    if (now.undo !== shown.undo || now.redo !== shown.redo) this.publish({});
  }

  /** `undo` and `redo`: the model of the step back, then where it was selected. */
  private undoRedo(id: number, name: 'undo' | 'redo'): void {
    const step = name === 'undo' ? this.history.popUndo() : this.history.popRedo();
    if (!this.state.editable || !step) return this.reply(id, 'invalid', `nothing to ${name}`);
    const now: ModelCopy = { profiles: [...this.profiles], scripts: this.scripts.copy(), where: step.after };
    const back: Step = { label: step.label, before: now, after: step.before.where, textSlot: null };
    if (name === 'undo') this.history.pushRedo(back);
    else this.history.pushUndo(back);
    let where = step.before.where;
    if (name === 'undo' && where.slot === null && where.row === step.after.row) where = { ...where, slot: step.after.slot };
    this.profiles = [...step.before.profiles];
    this.scripts.restore(step.before.scripts);
    const row = where.row !== null && where.row < this.profiles.length ? where.row : this.profiles.length ? 0 : null;
    this.select(row, this.unsaved());
    if (row !== null && where.slot !== null && this.state.visible_slots.includes(where.slot)) {
      const profile = this.profiles[row];
      this.keySettings.select(profile, where.slot);
      this.publish({ profile, selected_key: where.slot, tab: 'press', unsaved: this.unsaved() });
      this.scripts.refresh('unforced');
    }
    this.reply(id);
  }

  private select(index: number | null, unsaved = this.unsaved()): void {
    this.scripts.forget();
    const profile = index === null ? null : this.profiles[index];
    this.publish({
      profile_names: this.profiles.map((p) => p.name), selected_profile: index,
      profile, selected_key: null, key_editor: null, tab: 'press', expansion_page: 0,
      key_name_limit: nameLimit(this.state.device_model, profile),
      visible_slots: this.state.device_model === 'dp20' ? this.state.visible_slots : IDLE.visible_slots, unsaved,
    });
  }

  /** As the core's `close_request`: flush, then with unsaved changes the close question; ok closes. */
  private close(id: number): Promise<void> {
    return this.operation(id, 'close_request', async () => {
      if ((await this.requestFlush()) === undefined) return 'cancelled';
      if (!this.state.unsaved) return null;
      const yes = await this.ask({
        kind: 'askyesno_warning',
        title: 'Unsaved changes',
        message: 'Some changes are not saved.\n\nClose without saving?',
      });
      return yes === true ? null : 'cancelled';
    });
  }

  /** Run `body` as an operation: the state shows it, then the state without it and the reply. */
  private async operation(id: number, name: string, body: () => Promise<ErrorCode | null | void>, exclusive = true): Promise<void> {
    if (exclusive) this.publish({ operation: name });
    const code = await body();
    if (exclusive) this.publish({ operation: null });
    this.reply(id, code ?? undefined, code ? 'the window stays open' : '');
  }

  private settle(id: number, value: unknown): void {
    const waiter = this.waiters.get(id);
    this.waiters.delete(id);
    waiter?.(value);
  }

  private settleAll(): void {
    const open = [...this.waiters.values()];
    this.waiters.clear();
    open.forEach((waiter) => waiter(undefined));
  }

  private reply(id: number, code?: ErrorCode, message = ''): void {
    this.afterEdit(id, code);
    this.emit(code ? { type: 'reply', id, ok: false, error: { code, message } } : { type: 'reply', id, ok: true, error: null });
  }

  private emit(msg: CoreMessage): void {
    const copy = structuredClone(msg);
    this.emitted.push(copy);
    this.later(() => this.messageFns.forEach((fn) => fn(copy)));
  }

  private later(fn: () => void): void {
    setTimeout(fn, this.delay);
  }
}
