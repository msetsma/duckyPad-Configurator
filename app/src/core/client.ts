// The page's side of docs/f2-new-ui/core-protocol.md: hello first, get_state on every page
// load, versioned states, replies matched by id. It holds no profile data of its own
// (README rule 1): `view.state` is the core's last snapshot.
import type { Transport } from '../transport';
import { PROTOCOL, type Command, type CoreMessage, type HelloReply, type Reply, type State } from '../generated/core-protocol';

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
}

const INITIAL: CoreView = { phase: 'starting', hello: null, state: null, errors: [], stopped: null };

export class CoreClient {
  private view: CoreView = INITIAL;
  private readonly listeners = new Set<() => void>();
  private readonly waiting = new Map<number, (reply: Reply) => void>();
  // Ids start from the clock, so a reply meant for the page before a reload never matches this page's commands.
  private nextId = Date.now() * 1000;
  private nextErrorId = 1;
  private logPath: string | null = null;
  private unsubscribe: (() => void)[] = [];
  private disposed = false;

  constructor(private readonly transport: Transport) {}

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

  /** Send one command; resolves with its reply. A failed reply is also shown as an error. */
  command(command: Command): Promise<Reply> {
    const id = this.nextId++;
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
        return this.set({ state });
      }
      case 'reply': {
        const reply = msg as Reply;
        if (!reply.ok) this.addError(`Command failed (${reply.error?.code ?? 'unknown'})`, reply.error?.message ?? '');
        const done = this.waiting.get(reply.id);
        this.waiting.delete(reply.id);
        return done?.(reply);
      }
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
      this.set({ phase: 'refused', hello, state: null });
      return;
    }
    this.set({ phase: 'ready', hello });
    // Client rule 2: ask for the state on every page load. The core also sends it after hello.
    void this.command({ name: 'get_state' });
  }

  // --- view changes ------------------------------------------------------------------

  private stop(reason: string): void {
    const where = this.logPath ? ` Log: ${this.logPath}` : '';
    this.set({ phase: 'stopped', stopped: reason + where });
  }

  private addError(title: string, detail: string): void {
    this.set({ errors: [...this.view.errors, { id: this.nextErrorId++, title, detail }] });
  }

  private set(change: Partial<CoreView>): void {
    this.view = { ...this.view, ...change };
    this.listeners.forEach((fn) => fn());
  }
}
