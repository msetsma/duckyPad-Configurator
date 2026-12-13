import type { ErrorCode, InsertSnippet, RemoveSnippet, RenameSnippet, SaveSnippet, SnippetView } from '../generated/core-protocol';
import type { Clip, FakeKeyClipboard } from './fake-key-clipboard';

type LibraryCommand = SaveSnippet | InsertSnippet | RenameSnippet | RemoveSnippet;
interface Entry { id: string; name: string; clip: Clip }

const folded = (name: string) => name.toUpperCase().toLowerCase();

// In memory for the fake core's lifetime. Insert uses the same paste and undo as the key clipboard.
export class FakeSnippets {
  private readonly entries = new Map<string, Entry>();
  private next = 1;

  constructor(private clipboard: FakeKeyClipboard, private publish: (items: SnippetView[]) => void) {}

  handle(command: LibraryCommand): [ErrorCode, string] | null {
    if (command.name === 'save_snippet') {
      const clip = this.clipboard.snapshot(command.slot);
      if (!clip) return ['invalid', command.slot === null ? 'nothing to paste: copy a key first' : 'Select a key first.'];
      const error = this.keep(command.snippet_name, clip);
      if (error) return ['invalid', error];
    } else {
      const entry = this.entries.get(command.id);
      if (!entry) return ['invalid', `there is no snippet ${command.id}`];
      if (command.name === 'insert_snippet') {
        return this.clipboard.handle({ name: 'paste_key', slot: command.slot }, entry.clip);
      }
      if (command.name === 'remove_snippet') this.entries.delete(entry.id);
      else {
        const error = this.keep(command.snippet_name, entry.clip, entry.id);
        if (error) return ['invalid', error];
      }
    }
    const entries = [...this.entries.values()].sort((a, b) => folded(a.name) < folded(b.name) ? -1 : 1);
    this.publish(entries.map(({ id, name, clip: { key } }) => ({
      id, name, key_name: key.name, key_name_line2: key.name_line2, color: key.color,
    })));
    return null;
  }

  private keep(text: string, clip: Clip, renamed?: string): string | null {
    const name = text.normalize().trim();
    if (!name) return 'a snippet needs a name';
    if ([...name].length > 40) return 'a snippet name has at most 40 characters';
    if (/[\p{Cc}\p{Cf}\p{Cs}\p{Zl}\p{Zp}]/u.test(name)) return 'a snippet name is one line of text';
    for (const entry of this.entries.values()) {
      if (entry.id !== renamed && folded(entry.name) === folded(name)) return `a snippet named "${entry.name}" exists: pick another name`;
    }
    const id = renamed ?? (this.next++).toString(16).padStart(32, '0');
    this.entries.set(id, { id, name, clip });
    return null;
  }
}
