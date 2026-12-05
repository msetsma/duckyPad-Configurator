// A stand-in for the shell and the core process, for tests and for work in a plain browser
// (`pnpm dev`). It keeps the rules of docs/f2-new-ui/core-protocol.md that slice 4.1 needs:
// hello first, the state after an accepted hello, queries answered at once, versioned states.
import { PROTOCOL, type ClientMessage, type CoreMessage, type ErrorCode, type State } from '../generated/core-protocol';
import type { CoreStatus, ShellEvent, Transport, WindowTheme } from './types';

export interface FakeOptions {
  /** The protocol the fake core speaks; another value than the app's makes it refuse the hello. */
  protocol?: number;
  /** Delay of each core message in ms (0: next macrotask). */
  delay?: number;
}

const IDLE: Omit<State, 'version'> = {
  type: 'state',
  operation: null,
  unsaved: false,
  root_path: '',
  device_model: 'unknown',
  connection: 'none',
  profile_names: [],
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
  user_header: '',
  header_check: null,
};

export class FakeCore implements Transport {
  readonly name = 'fake';
  readonly protocol: number;
  private readonly delay: number;
  private state: State = { ...IDLE, version: 0 };
  private attached = false;
  private exitCode: number | null = null;
  private exited = false;
  private readonly messageFns = new Set<(msg: unknown) => void>();
  private readonly shellFns = new Set<(event: ShellEvent) => void>();
  /** Every message the UI sent, for tests. */
  readonly sent: ClientMessage[] = [];

  constructor(options: FakeOptions = {}) {
    this.protocol = options.protocol ?? PROTOCOL;
    this.delay = options.delay ?? 0;
  }

  // --- Transport -------------------------------------------------------------

  async send(msg: ClientMessage): Promise<void> {
    if (this.exited) throw new Error('core not running');
    this.sent.push(msg);
    if (msg.type === 'hello') {
      this.attached = msg.protocol === this.protocol;
      this.emit({ type: 'hello', protocol: this.protocol, accepted: this.attached, pid: 4242, frozen: false });
      if (this.attached) this.emit(this.state);
      return;
    }
    // The fake asks no questions, so an answer has nothing to settle.
    if (msg.type === 'answer') return;
    if (!this.attached) return this.reply(msg.id, 'no_hello', 'send hello first');
    if (msg.command.name === 'get_state') {
      this.emit(this.state);
      return this.reply(msg.id);
    }
    this.reply(msg.id, 'bad_message', `unknown command ${JSON.stringify(msg.command)}`);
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

  async setWindowTheme(_theme: WindowTheme): Promise<void> {}

  async setWindowTitle(title: string): Promise<void> {
    document.title = title;
  }

  // --- test controls -----------------------------------------------------------

  /** An operation starts, as when the core accepts Connect or Save. */
  startOperation(name: string): void {
    this.publish({ operation: name });
  }

  endOperation(): void {
    this.publish({ operation: null });
  }

  publish(change: Partial<Omit<State, 'type' | 'version'>>): void {
    this.state = { ...this.state, ...change, version: this.state.version + 1 };
    if (this.attached) this.emit(this.state);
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

  private reply(id: number, code?: ErrorCode, message = ''): void {
    this.emit(code ? { type: 'reply', id, ok: false, error: { code, message } } : { type: 'reply', id, ok: true, error: null });
  }

  private emit(msg: CoreMessage): void {
    const copy = structuredClone(msg);
    this.later(() => this.messageFns.forEach((fn) => fn(copy)));
  }

  private later(fn: () => void): void {
    setTimeout(fn, this.delay);
  }
}
