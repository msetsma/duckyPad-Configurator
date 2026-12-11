// The page's side of docs/f2-new-ui/core-protocol.md: hello first, get_state on every page
// load, versioned states, replies matched by id. It holds no profile data of its own
// (README rule 1): `view.state` is the core's last snapshot.
import { CLOSE_REFUSED, closeRefusedText } from '../closeGuard';
import type { LogLevel, Transport } from '../transport';
import {
  PROTOCOL,
  type Command,
  type CoreMessage,
  type ErrorCode,
  type FlushEdit,
  type HelloReply,
  type Question,
  type Reply,
  type SaveResult,
  type SaveStep,
  type State,
} from '../generated/core-protocol';

export type Phase =
  /** Waiting for the core's hello. */
  | 'starting'
  /** Hello accepted. Controls stay off until `state` arrives (client rule 2). */
  | 'ready'
  /** The core speaks another protocol. */
  | 'refused'
  /** The core process could not start or has ended. */
  | 'stopped';

export interface UiError {
  id: number;
  title: string;
  detail: string;
}

export interface CoreView {
  phase: Phase;
  hello: HelloReply | null;
  state: State | null;
  errors: UiError[];
  /** Why the core stopped (start error, exit code), with the log path when known. */
  stopped: string | null;
  /** The open question of the running command; it waits for `answer` (client rule 6). */
  question: Question | null;
  /** The core's last status line text (`status`), and the last progress line of a long step (`progress`). */
  status: string | null;
  progress: string | null;
  /** Save's running step and the steps it plans (F18 R9), and what its sync changed; null until the core says. */
  saveStep: SaveStep | null;
  saveResult: SaveResult | null;
  /** The operation that ended last: its name, its last status line and `unsaved` when it ended. Null while one runs. */
  finished: FinishedOperation | null;
}

export interface FinishedOperation {
  operation: string;
  status: string | null;
  unsaved: boolean;
  /** What a Save's sync changed; null when it did not finish the sync. */
  result: SaveResult | null;
}

const INITIAL: CoreView = {
  phase: 'starting',
  hello: null,
  state: null,
  errors: [],
  stopped: null,
  question: null,
  status: null,
  progress: null,
  saveStep: null,
  saveResult: null,
  finished: null,
};

/** The text edits the page still holds when the core asks (`flush`): the editors' (`editor/pendingText.ts`). */
export type PendingEdits = () => FlushEdit[];

export class CoreClient {
  private view: CoreView = INITIAL;
  private readonly listeners = new Set<() => void>();
  private readonly waiting = new Map<number, (reply: Reply) => void>();
  /** The error codes a caller handles itself, by command id. */
  private readonly quiet = new Map<number, readonly ErrorCode[]>();
  // Ids start from the clock, so a reply meant for the page before a reload never matches this page's commands.
  private nextId = Date.now() * 1000;
  private nextErrorId = 1;
  private logPath: string | null = null;
  private unsubscribe: (() => void)[] = [];
  private disposed = false;

  constructor(
    private readonly transport: Transport,
    private readonly pendingEdits: PendingEdits = () => [],
  ) {}

  // --- for React (useSyncExternalStore) ----------------------------------------

  subscribe = (fn: () => void): (() => void) => {
    this.listeners.add(fn);
    return () => void this.listeners.delete(fn);
  };

  getView = (): CoreView => this.view;

  // --- lifecycle -----------------------------------------------------------------

  /** Listen, then say hello. Call once per page load. */
  async start(): Promise<void> {
    this.keep(await this.transport.onMessage((msg) => this.receive(msg)));
    this.keep(
      await this.transport.onShell((event) => {
        if (event.kind === 'core-exit') this.stop(`The core process ended (exit code ${event.code ?? 'unknown'}).`);
        else this.addError('Unreadable line from the core', event.line);
      }),
    );
    const status = await this.transport.coreStatus();
    if (this.disposed) return;
    this.logPath = status.logPath;
    if (status.startError) return this.stop(`The core could not start: ${status.startError}`);
    if (status.exited) return this.stop(`The core process ended (exit code ${status.exitCode ?? 'unknown'}).`);
    try {
      await this.transport.send({ type: 'hello', protocol: PROTOCOL });
    } catch (e) {
      this.stop(`The core does not answer: ${String(e)}`);
    }
  }

  /** Stop listening. A `start` still on its way stops too, before it says hello. */
  dispose(): void {
    this.disposed = true;
    this.unsubscribe.forEach((off) => off());
    this.unsubscribe = [];
  }

  private keep(off: () => void): void {
    if (this.disposed) off();
    else this.unsubscribe.push(off);
  }

  /** Send one command; resolves with its reply. A failed reply is also shown as an error, unless its code is in `quiet`. */
  command(command: Command, quiet: readonly ErrorCode[] = []): Promise<Reply> {
    const id = this.nextId++;
    if (quiet.length) this.quiet.set(id, quiet);
    return new Promise((resolve) => {
      this.waiting.set(id, resolve);
      this.transport.send({ type: 'cmd', id, command }).catch((e) => {
        this.waiting.delete(id);
        const reply: Reply = { type: 'reply', id, ok: false, error: { code: 'internal', message: String(e) } };
        this.receive(reply);
        resolve(reply);
      });
    });
  }

  /** Answer the open question `id` (client rule 6). */
  answer(id: number, value: boolean | number | string | null): void {
    if (this.view.question?.id === id) this.set({ question: null });
    this.transport.send({ type: 'answer', id, value }).catch((e) => this.addError('Answer not sent', String(e)));
  }

  /** A native picker the page opens itself (Export's folder, I6), in `directory`; null for Cancel or a failed picker. */
  async choosePath(kind: 'askdirectory' | 'askopenfilename', title: string | null, directory?: string): Promise<string | null> {
    try {
      return (await this.transport.pickPath(kind, title, directory)) || null;
    } catch (error) {
      this.addError('Could not open the picker', String(error));
      return null;
    }
  }

  dismissError(id: number): void {
    this.set({ errors: this.view.errors.filter((e) => e.id !== id) });
  }

  // --- messages --------------------------------------------------------------------

  private receive(raw: unknown): void {
    const msg = raw as CoreMessage;
    switch (typeof raw === 'object' && raw !== null ? msg.type : undefined) {
      case 'hello':
        return this.onHello(msg as HelloReply);
      case 'state': {
        const state = msg as State;
        // Drop a state older than the one shown (core-protocol.md, Messages).
        if (this.view.state && state.version < this.view.state.version) return;
        const running = this.view.state?.operation;
        // A new operation starts with no status or progress line of its own yet.
        if (state.operation && state.operation !== running)
          return this.set({ state, status: null, progress: null, saveStep: null, saveResult: null, finished: null });
        // The status line keeps the last text of an operation that ended (Save's "Done!").
        // A close refused during it may be tried again now, so its card goes.
        if (!state.operation && running)
          return this.set({
            state,
            finished: { operation: running, status: this.view.status, unsaved: state.unsaved, result: this.view.saveResult },
            errors: this.view.errors.filter((e) => e.title !== CLOSE_REFUSED),
          });
        return this.set({ state });
      }
      case 'reply': {
        const reply = msg as Reply;
        // A negative id is the shell's own `close_request` (the window's close button): `ok` closes the app
        // and `cancelled` was the user's own answer, so only the other errors are news.
        if (reply.id < 0) {
          // One card per kind: a user who presses close again sees the newest one, not a stack.
          if (reply.error?.code === 'refused')
            this.replaceError(CLOSE_REFUSED, closeRefusedText(this.view.state?.operation ?? null, reply.error.message));
          else if (reply.error && reply.error.code !== 'cancelled')
            this.replaceError('Close failed', `${reply.error.code}: ${reply.error.message}`);
          return;
        }
        const quiet = this.quiet.get(reply.id) ?? [];
        this.quiet.delete(reply.id);
        if (!reply.ok && reply.error?.code !== 'cancelled' && !quiet.includes(reply.error?.code as ErrorCode))
          this.addError(`Command failed (${reply.error?.code ?? 'unknown'})`, reply.error?.message ?? '');
        const done = this.waiting.get(reply.id);
        this.waiting.delete(reply.id);
        return done?.(reply);
      }
      case 'question': {
        const question = msg as Question;
        this.set({ question });
        if (question.kind === 'askdirectory' || question.kind === 'askopenfilename')
          void this.pickPath(question.id, question.kind, question.title);
        return;
      }
      case 'flush': {
        const { id } = msg as Extract<CoreMessage, { type: 'flush' }>;
        // The core waits for this answer (no timeout): a throw must still send one, with no edits.
        let edits: FlushEdit[] = [];
        try {
          edits = this.pendingEdits();
        } catch (e) {
          this.addError('Pending edits not read', String(e));
        }
        this.transport
          .send({ type: 'flushed', id, edits })
          .catch((e) => this.addError('Pending edits not sent', String(e)));
        return;
      }
      case 'status':
        return this.set({ status: (msg as Extract<CoreMessage, { type: 'status' }>).text, progress: null });
      case 'progress':
        return this.set({ progress: (msg as Extract<CoreMessage, { type: 'progress' }>).text });
      case 'save_step':
        return this.set({ saveStep: msg as SaveStep });
      case 'save_result':
        return this.set({ saveResult: msg as SaveResult });
      case 'error': {
        const { error } = msg as Extract<CoreMessage, { type: 'error' }>;
        return this.addError(`Core error (${error.code})`, error.message);
      }
      default:
        this.addError('Unknown message from the core', JSON.stringify(raw));
    }
  }

  private onHello(hello: HelloReply): void {
    if (this.view.phase === 'stopped') return; // a late line from a core that has ended
    if (!hello.accepted) {
      this.set({ phase: 'refused', hello, state: null, question: null });
      return;
    }
    // A hello answers the open question No (client rule 6): it is not this page's any more.
    this.set({ phase: 'ready', hello, question: null });
    // Client rule 2: ask for the state on every page load. The core also sends it after hello.
    void this.command({ name: 'get_state' });
  }

  private async pickPath(id: number, kind: 'askdirectory' | 'askopenfilename', title: string | null): Promise<void> {
    let path: string | null = null;
    try {
      path = await this.transport.pickPath(kind, title);
    } catch (error) {
      this.addError('Could not open the picker', String(error));
    }
    if (!this.disposed && this.view.question?.id === id) this.answer(id, path ?? '');
  }

  // --- view changes ------------------------------------------------------------------

  private stop(reason: string): void {
    this.log('error', reason);
    const where = this.logPath ? ` Log: ${this.logPath}` : '';
    this.set({ phase: 'stopped', stopped: reason + where, question: null });
  }

  private replaceError(title: string, detail: string): void {
    this.log('warning', title);
    const others = this.view.errors.filter((e) => e.title !== title);
    this.set({ errors: [...others, { id: this.nextErrorId++, title, detail }] });
  }

  private addError(title: string, detail: string): void {
    this.log('warning', title);
    this.set({ errors: [...this.view.errors, { id: this.nextErrorId++, title, detail }] });
  }

  /**
   * A card's title or a stop reason into the shell's log (F16). Never the card's detail: a core message
   * may quote a script line, and docs/logging.md §6 keeps script and typed text out of every log.
   */
  private log(level: LogLevel, text: string): void {
    this.transport.log(level, text).catch(() => {});
  }

  private set(change: Partial<CoreView>): void {
    this.view = { ...this.view, ...change };
    this.listeners.forEach((fn) => fn());
  }
}
