// The fake core's undo of the last key swap, Remove key or paste (checklist K10, F22c), as `core_process.key_undo`
// keeps it. The fake replaces a profile object on every edit, so the profile is known by its name, and a swap
// checks whether its source slot still holds a key or is still empty (the core compares the key objects).
import type { KeyUndo, KeyView, ProfileView } from '../generated/core-protocol';
import type { SavedScripts } from './fake-script-editor';

export type FakeKeyEdit =
  | { kind: 'swap'; profile: string; source: number; destination: number; sourceHeld: boolean }
  | { kind: 'remove'; profile: string; slot: number; key: KeyView; scripts: SavedScripts }
  /** `replaced` and `scripts` were in the slot before; `still` says whether the slot holds the key as pasted. */
  | { kind: 'paste'; profile: string; slot: number; replaced: KeyView | null; scripts: SavedScripts; still: (profile: ProfileView) => boolean };

/** `edit` while it can still be undone in the selected `profile` with `visible` slots, else null. */
export function undoable(edit: FakeKeyEdit | null, profile: ProfileView | null, visible: readonly number[]): FakeKeyEdit | null {
  if (!edit || !profile || profile.name !== edit.profile) return null;
  const holds = (slot: number) => profile.keys.some((key) => key.slot === slot);
  let still: boolean;
  if (edit.kind === 'swap')
    still = visible.includes(edit.source) && visible.includes(edit.destination) && holds(edit.destination) && holds(edit.source) === edit.sourceHeld;
  else if (edit.kind === 'remove') still = visible.includes(edit.slot) && !holds(edit.slot);
  else still = visible.includes(edit.slot) && edit.still(profile);
  return still ? edit : null;
}

/** `State.key_undo` for an undoable `edit`. */
export function undoView(edit: FakeKeyEdit | null): KeyUndo | null {
  if (!edit) return null;
  return { kind: edit.kind, slot: edit.kind === 'swap' ? edit.destination : edit.slot };
}
