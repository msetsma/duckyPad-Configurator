import type { FlushEdit } from './generated/core-protocol';

/** Takes the edit a text box still holds and forgets it, or null when it holds none. */
export type PendingSource = () => FlushEdit | null;

/**
 * The text edits the page holds back while the user types (core-protocol.md, Text).
 *
 * Each text box registers a source. The page takes every held edit before it sends another
 * command, and the core client takes them when the core asks (`flush`), so a held text is
 * always sent before the command that comes after it.
 */
export class PendingEdits {
  private readonly sources = new Set<PendingSource>();

  register(source: PendingSource): () => void {
    this.sources.add(source);
    return () => void this.sources.delete(source);
  }

  take = (): FlushEdit[] => {
    const edits: FlushEdit[] = [];
    for (const source of this.sources) {
      const edit = source();
      if (edit) edits.push(edit);
    }
    return edits;
  };
}
