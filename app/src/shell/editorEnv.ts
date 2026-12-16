// F24 B2: what the editor area's parts share, handed down as one value, and the cursor a pick asks for.
import { EditorSelection } from '@codemirror/state';
import type { EditorView } from '@codemirror/view';
import type { RefObject } from 'react';
import type { PageCommand } from '../commands';
import type { TextSender } from '../editor/textSender';
import type { Command, Keywords, Reply, ScriptTab, State } from '../generated/core-protocol';
import type { KeyIndex } from '../keyIndex';
import { dialogOpen } from '../pageDialog';

/** Where the cursor goes once the picked script shows: its end (J1) or the start of a line (a problem). */
export type CursorRequest = ({ readonly at: 'end' } | { readonly at: 'line'; readonly line: number }) & {
  /** The script generation when the pick was made: the cursor waits for a later one, the box the pick's reply mounts. */
  readonly after?: number;
};

export interface EditorEnv {
  readonly state: State;
  /** The compiler's names (`HelloReply.keywords`), null before the hello. */
  readonly keywords: Keywords | null;
  /** An operation runs (`State.operation`). */
  readonly busy: boolean;
  /** The page waits for a command's reply. */
  readonly pending: boolean;
  /** The editors hold text the core has not stored yet. */
  readonly stale: boolean;
  /** Grows after each command that may replace the script box's text (`mayReplaceScript`). */
  readonly generation: number;
  readonly text: TextSender;
  readonly send: (command: Command | readonly Command[]) => Promise<Reply | null>;
  /** Sends after the pending text; never dropped, unlike `send` while a reply is due. */
  readonly run: (commands: readonly Command[]) => Promise<Reply | null>;
  /** The page's commands (`commands.ts`), for the controls that run one. */
  readonly commands: readonly PageCommand[];
  /** The keys of every profile shown since the last load (`keyIndex.ts`). */
  readonly keys: KeyIndex;
  /** The last script the page saw for a key's side, for a group that is not the focused one. */
  readonly cached: (profile: string, slot: number, side: ScriptTab) => string | undefined;
  /** The focused group's script box, for the action builder and the cursor. */
  readonly scriptBox: RefObject<EditorView | null>;
  /** The cursor the next shown script takes, set by a pick. */
  readonly cursor: RefObject<CursorRequest | null>;
  readonly openBuilder: () => void;
  readonly openSnippets: () => void;
}

/**
 * Puts the cursor where `request` says and focuses the box, unless a dialog of the page is open: a palette opened by a
 * Ctrl+K pressed while the pick's reply was due keeps the focus. A text field the user went to meanwhile (the key name
 * box) keeps it too, so the letters typed there and the Enter after them stay in it.
 */
export function placeCursor(view: EditorView, request: CursorRequest): void {
  const { doc } = view.state;
  const line = request.at === 'end' ? null : doc.line(Math.min(Math.max(1, request.line), doc.lines));
  const selection = line ? EditorSelection.range(line.from, line.to) : EditorSelection.cursor(doc.length);
  view.dispatch({ selection, scrollIntoView: true });
  if (!dialogOpen() && !typingElsewhere(view)) view.focus();
}

/** The focus is in a text field other than `view`'s box. */
function typingElsewhere(view: EditorView): boolean {
  const active = document.activeElement;
  if (!(active instanceof HTMLElement) || view.dom.contains(active)) return false;
  return active instanceof HTMLInputElement || active instanceof HTMLTextAreaElement || active.isContentEditable;
}
