// F22c: Copy key and Paste key on the selected slot. The core holds the copied key (`State.clipboard`), in the app only
// (owner decision 5), and a paste over a key replaces it until Undo paste (decision 4). The inspector's buttons, the
// palette and Ctrl+C / Ctrl+V (`shortcuts.ts`) all send the command these functions give.
import type { CopyKey, PasteKey, State } from './generated/core-protocol';

/** Copy key for the selected slot, or null when nothing can be edited or the slot holds no key. */
export function copyCommand(state: State): CopyKey | null {
  const slot = state.selected_key;
  if (!state.editable || !state.profile || slot === null || !state.profile.keys.some((key) => key.slot === slot)) return null;
  return { name: 'copy_key', slot };
}

/** Paste key into the selected slot, or null when nothing can be edited or nothing was copied. */
export function pasteCommand(state: State): PasteKey | null {
  const slot = state.selected_key;
  if (!state.editable || !state.profile || slot === null || !state.clipboard) return null;
  return { name: 'paste_key', slot };
}

export function oneLine(name: string | null, line2: string | null): string {
  return [name, line2].filter((line) => line?.trim()).join(' ') || '(no name)';
}

/** What Paste key would do in the selected slot, for its tooltip: the copied key's name, and the key it replaces. */
export function pasteHint(state: State): string {
  const clip = state.clipboard;
  if (!clip) return 'Copy a key first';
  const copied = oneLine(clip.name, clip.name_line2);
  const shown = state.profile?.keys.find((key) => key.slot === state.selected_key);
  return shown ? `Replace ${oneLine(shown.name, shown.name_line2)} with ${copied} (Undo paste brings it back)` : `Paste ${copied} here`;
}
