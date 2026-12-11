// The text edits the page holds and has not handed to the core yet (core-protocol.md, "Text"):
// the script box, the header editor and, from slice 4.5, the key name box. The page sends them
// once per pause in typing and before every other command; the core's `flush` request takes the
// rest before an operation, so a Save or a close never misses text the page still holds (PR-22).
import type { FlushEdit, Reply } from '../generated/core-protocol';

/** One pending text per box: a newer text for the same box replaces the older one. */
export function textTarget(edit: FlushEdit): string {
  switch (edit.name) {
    case 'store_script':
      return `script:${edit.profile}:${edit.slot}:${edit.tab}`;
    case 'rename_key':
      return `name:${edit.profile}:${edit.slot}`;
    case 'store_header':
      return 'header';
  }
}

export function isTextEdit(command: { name: string }): command is FlushEdit {
  return command.name === 'store_script' || command.name === 'rename_key' || command.name === 'store_header';
}

interface InFlight {
  edit: FlushEdit;
  /** A flush request handed it to the core already, so a refusal must not queue it again. */
  delivered: boolean;
}

export class PendingText {
  private pending = new Map<string, FlushEdit>();
  private readonly inFlight = new Set<InFlight>();
  private batches = 0;
  private readonly listeners = new Set<() => void>();

  // --- for React (useSyncExternalStore) ----------------------------------------

  subscribe = (fn: () => void): (() => void) => {
    this.listeners.add(fn);
    return () => void this.listeners.delete(fn);
  };

  /** No text waits and none is on its way: the last check shown is the check of the text shown. */
  idle = (): boolean => this.pending.size === 0 && this.inFlight.size === 0 && this.batches === 0;

  /** Some text waits to be sent. */
  hasPending(): boolean {
    return this.pending.size > 0;
  }

  /** The text waiting for `target` (see `textTarget`), without taking it; a box that remounts shows it. */
  peek(target: string): FlushEdit | undefined {
    return this.pending.get(target);
  }

  /** The newest text for `target` the core may not have stored yet: the waiting one, else the newest on its way. */
  latest(target: string): FlushEdit | undefined {
    const sent = [...this.inFlight].filter((entry) => textTarget(entry.edit) === target);
    return this.pending.get(target) ?? sent.at(-1)?.edit;
  }

  // --- the boxes ---------------------------------------------------------------

  /** The box's text changed. */
  put(edit: FlushEdit): void {
    const target = textTarget(edit);
    this.pending.delete(target); // keep the order typed: the newest text goes last
    this.pending.set(target, edit);
    this.changed();
  }

  /** The text edits to send now as commands, in the order typed. Each stays in flight until `settle`. */
  take(): FlushEdit[] {
    const edits = [...this.pending.values()];
    this.pending = new Map();
    edits.forEach((edit) => this.inFlight.add({ edit, delivered: false }));
    if (edits.length) this.changed();
    return edits;
  }

  /**
   * The answer to the core's `flush`: the texts on their way (their command may still be refused,
   * as when the shell's close request came first) and every pending one. Sending a text twice is
   * harmless; the core stores the same text again, or drops it when the selection changed.
   */
  forFlush(): FlushEdit[] {
    const sent = [...this.inFlight].map((entry) => {
      entry.delivered = true;
      return entry.edit;
    });
    const edits = [...sent, ...this.pending.values()];
    this.pending = new Map();
    this.changed();
    return edits;
  }

  /** The reply to a text command. A refused text that no flush took goes back, unless a newer one waits. */
  settle(edit: FlushEdit, reply: Reply): void {
    const entry = [...this.inFlight].find((e) => e.edit === edit);
    if (!entry) return;
    this.inFlight.delete(entry);
    const target = textTarget(edit);
    if (reply.error?.code === 'refused' && !entry.delivered && !this.pending.has(target)) this.pending.set(target, edit);
    this.changed();
  }

  /** A batch of commands with text runs: the page shows the last check as out of date until it ends. */
  begin(): void {
    this.batches += 1;
    this.changed();
  }

  end(): void {
    this.batches -= 1;
    this.changed();
  }

  private changed(): void {
    this.listeners.forEach((fn) => fn());
  }
}
