// F20: the keys the command palette finds. The core sends only the shown profile's keys (`State.profile`), so the page
// keeps the keys of each profile it showed since the last load, by profile name, which is unique in a folder.
import { useRef } from 'react';
import type { KeyView, State } from './generated/core-protocol';

export type KeyIndex = ReadonlyMap<string, readonly KeyView[]>;

const EMPTY: KeyIndex = new Map();

/** The operations that load a tree: the keys seen before belong to the old one. */
const LOADS: ReadonlySet<string> = new Set(['connect', 'open_folder']);

/** `index` after `state`: the shown profile's keys taken in, the profiles no longer in the list dropped. */
export function nextKeyIndex(index: KeyIndex, state: State): KeyIndex {
  if (!state.editable || (state.operation !== null && LOADS.has(state.operation))) return EMPTY;
  const names = new Set(state.profile_names);
  const next = new Map([...index].filter(([name]) => names.has(name)));
  if (state.profile) next.set(state.profile.name, state.profile.keys);
  return next;
}

/** The keys of every profile shown since the last load, the shown one up to date. */
export function useKeyIndex(state: State | null): KeyIndex {
  const last = useRef<{ state: State | null; index: KeyIndex }>({ state: null, index: EMPTY });
  if (state !== last.current.state) {
    const kept = state && state.loads !== last.current.state?.loads ? EMPTY : last.current.index;
    last.current = { state, index: state ? nextKeyIndex(kept, state) : kept };
  }
  return last.current.index;
}
