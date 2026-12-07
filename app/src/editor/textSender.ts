// Sends the page's commands one at a time (client rule 3) with the pending text first, and sends
// the text by itself once per pause in typing, followed by the live check (core-protocol.md, "Text"
// and "check_script is an edit"). The core's own flush request reads the same store (`App`).
import type { Command, ErrorCode, FlushEdit, Reply } from '../generated/core-protocol';
import { isTextEdit, PendingText } from './pendingText';

/** The pause in typing after which the text goes to the core and is checked (Tk: 0.75 s for the script, 0.5 s for the header). */
export const TEXT_PAUSE_MS = 500;

const QUIET_TEXT: readonly ErrorCode[] = ['refused'];

export interface CommandSink {
  /** `quiet`: error codes the caller handles itself, so no error card shows for them. */
  command(command: Command, quiet?: readonly ErrorCode[]): Promise<Reply>;
}

export class TextSender {
  readonly pending = new PendingText();
  /** An operation runs: the core's flush request takes the text, and an edit would be refused. */
  busy = false;
  private queue: Promise<void> = Promise.resolve();
  private timer: ReturnType<typeof setTimeout> | null = null;
  private disposed = false;

  constructor(
    private readonly client: CommandSink,
    private readonly pauseMs = TEXT_PAUSE_MS,
  ) {}

  /** A box's text changed; it goes out after a pause in typing, or before the next command. */
  put = (edit: FlushEdit): void => {
    this.pending.put(edit);
    this.schedule();
  };

  /** Send `commands` after the pending text, in order, each after the reply to the one before; resolves to the last reply. */
  run = (commands: readonly Command[]): Promise<Reply | null> => {
    this.clearPause();
    return this.enqueue(() => [...this.pending.take(), ...commands]);
  };

  dispose(): void {
    this.disposed = true;
    this.clearPause();
  }

  private flushPause = (): void => {
    this.timer = null;
    if (this.busy || this.disposed) return;
    void this.enqueue(() => {
      const edits = this.pending.take();
      return edits.some((edit) => edit.name === 'store_script') ? [...edits, { name: 'check_script' }] : edits;
    });
  };

  // `build` runs when the batch's turn comes, so it takes the text typed until then.
  private enqueue(build: () => Command[]): Promise<Reply | null> {
    const batch = this.queue.then(async () => {
      const commands = build();
      let last: Reply | null = null;
      const withText = commands.some(isTextEdit);
      if (withText) this.pending.begin();
      try {
        for (const command of commands) {
          // A text refused because an operation just started is sent again (`PendingText.settle`), so it shows no error.
          const reply = await this.client.command(command, isTextEdit(command) ? QUIET_TEXT : []);
          if (isTextEdit(command)) this.pending.settle(command, reply);
          last = reply;
        }
      } finally {
        if (withText) this.pending.end();
        if (this.pending.hasPending()) this.schedule(); // a refused text came back
      }
      return last;
    });
    this.queue = batch.then(() => {}, () => {});
    return batch;
  }

  private schedule(): void {
    this.clearPause();
    if (!this.disposed) this.timer = setTimeout(this.flushPause, this.pauseMs);
  }

  private clearPause(): void {
    if (this.timer !== null) clearTimeout(this.timer);
    this.timer = null;
  }
}
