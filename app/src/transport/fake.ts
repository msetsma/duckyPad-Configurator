// A stand-in for the shell and the core process, for tests and for work in a plain browser
// (`pnpm dev`). It keeps the rules of docs/f2-new-ui/core-protocol.md that the app needs so far:
// hello first, the state after an accepted hello, queries answered at once, versioned states,
// questions and flush requests that wait for their answer, and the close request.
import {
  PROTOCOL,
  type ClientMessage,
  type CoreMessage,
  type ErrorCode,
  type FlushEdit,
  type Question,
  type State,
} from '../generated/core-protocol';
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
  app_update: null,
  stdlib_fetch: null,
};

type Waiter = (value: unknown) => void;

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
  /** Every message the fake sent to the UI, for tests. */
  readonly emitted: CoreMessage[] = [];
  /** Every text edit the UI sent with `flushed`, for tests. */
  readonly flushed: FlushEdit[] = [];
  private readonly waiters = new Map<number, Waiter>();
  private nextQuestion = 1;

  constructor(options: FakeOptions = {}) {
    this.protocol = options.protocol ?? PROTOCOL;
    this.delay = options.delay ?? 0;
  }

  // --- Transport -------------------------------------------------------------

  async send(msg: ClientMessage): Promise<void> {
    if (this.exited) throw new Error('core not running');
    this.sent.push(msg);
    if (msg.type === 'hello') {
      this.settleAll(); // a new page: the open question gets no answer (client rule 6)
      this.attached = msg.protocol === this.protocol;
      this.emit({ type: 'hello', protocol: this.protocol, accepted: this.attached, pid: 4242, frozen: false });
      if (this.attached) this.emit(this.state);
      return;
    }
    if (msg.type === 'answer') return this.settle(msg.id, msg.value);
    if (msg.type === 'flushed') {
      this.flushed.push(...msg.edits);
      return this.settle(msg.id, msg.edits);
    }
    if (!this.attached) return this.reply(msg.id, 'no_hello', 'send hello first');
    const command = msg.command;
    if (command.name === 'get_state') {
      this.emit(this.state);
      return this.reply(msg.id);
    }
    if (this.state.operation) return this.reply(msg.id, 'refused', `${this.state.operation} is running`);
    switch (command.name) {
      case 'close_request':
        return void this.close(msg.id);
      case 'fetch_stdlib':
        this.publish({ stdlib_fetch: { running: true, result: null } });
        this.reply(msg.id);
        this.later(() => this.publish({ stdlib_fetch: { running: false, result: 'SUCCESS' } }));
        return;
      case 'import_profile':
      case 'export_profiles':
        // As every operation, the pending edits come first; with nothing loaded the core shows its error.
        return void this.operation(msg.id, command.name, async () => {
          if ((await this.requestFlush()) === undefined) return 'cancelled';
          await this.ask({ kind: 'showerror', title: 'Error', message: 'Nothing to import into or export yet.' });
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

  /** A question of the running command; resolves with the UI's answer, or undefined when a hello settled it. */
  ask(question: Omit<Question, 'type' | 'id' | 'choices'> & { choices?: string[] }): Promise<unknown> {
    const id = this.nextQuestion++;
    this.emit({ type: 'question', id, choices: [], ...question });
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
  private async operation(id: number, name: string, body: () => Promise<ErrorCode | null | void>): Promise<void> {
    this.publish({ operation: name });
    const code = await body();
    this.publish({ operation: null });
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
