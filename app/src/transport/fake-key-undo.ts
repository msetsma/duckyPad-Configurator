// The fake core's undo of the last key swap or Remove key (checklist K10), as `core_process.key_undo`
// keeps it. The fake replaces a profile object on every edit, so the profile is known by its name, and a swap
// checks whether its source slot still holds a key or is still empty (the core compares the key objects).
import type { KeyUndo, KeyView, ProfileView } from '../generated/core-protocol';
import type { SavedScripts } from './fake-script-editor';

export type FakeKeyEdit =
  | { kind: 'swap'; profile: string; source: number; destination: number; sourceHeld: boolean }
  | { kind: 'remove'; profile: string; slot: number; key: KeyView; scripts: SavedScripts };

/** `edit` while it can still be undone in the selected `profile` with `visible` slots, else null. */
export function undoable(edit: FakeKeyEdit | null, profile: ProfileView | null, visible: readonly number[]): FakeKeyEdit | null {
  if (!edit || !profile || profile.name !== edit.profile) return null;
  const holds = (slot: number) => profile.keys.some((key) => key.slot === slot);
  const still = edit.kind === 'swap'
    ? visible.includes(edit.source) && visible.includes(edit.destination) && holds(edit.destination) && holds(edit.source) === edit.sourceHeld
    : visible.includes(edit.slot) && !holds(edit.slot);
  return still ? edit : null;
}

/** `State.key_undo` for an undoable `edit`. */
export function undoView(edit: FakeKeyEdit | null): KeyUndo | null {
  if (!edit) return null;
  return { kind: edit.kind, slot: edit.kind === 'swap' ? edit.destination : edit.slot };
}
