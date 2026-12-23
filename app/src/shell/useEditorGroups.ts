// F24 B2: the editor's tabs and groups as page state, kept in step with the core's selection. A key the core selects
// (from the pad, the palette, Problems, a paste) opens as a preview tab in the focused group; a renamed profile keeps
// its tabs; a removed one closes them; a load (another folder or pad, a Git pull) starts over.
import { useEffect, useRef, useState } from 'react';
import type { Command, ScriptTab, State } from '../generated/core-protocol';
import { showKey } from '../CommandPalette';
import {
  activate, activeTab, closeGroup, closeTab, EMPTY_GROUPS, focusGroup, followProfiles, HEADER_TAB, openTab, pinTab,
  moveTab, moveTabToSplit, splitGroup, type EditorTab, type Groups, type SplitDirection,
} from './editorGroups';
import { resizeSplit, type SplitSide } from './editorLayout';

/** The commands that make `tab` the edited key, on its side; none when it is already. */
export function selectCommands(state: State, tab: EditorTab): Command[] {
  if (tab.kind !== 'key' || !state.profile_names.includes(tab.profile)) return [];
  const selected = state.profile?.name === tab.profile && state.selected_key === tab.slot;
  const commands = selected ? [] : showKey(state, tab.profile, tab.slot);
  if (commands.length || tab.side !== state.tab) commands.push({ name: 'select_tab', tab: tab.side }, { name: 'check_script' });
  return commands;
}

export interface EditorGroups {
  readonly groups: Groups;
  /**
   * Shows tab `tab` of group `group`, focuses that group and selects its key, on side `side` when given; `then` runs
   * on the key after the selection (owner issue 4: a toggle pressed in a group that was not focused).
   */
  readonly activate: (group: number, tab: number, then?: readonly Command[], side?: ScriptTab) => void;
  readonly pin: (group: number, tab: number) => void;
  readonly close: (group: number, tab: number) => void;
  readonly closeActive: () => void;
  /** Splits the focused group to the right (the default) or down (owner issue 2). */
  readonly split: (direction?: SplitDirection) => void;
  /** Moves tab `tab` of group `from` into group `to`, which shows it, takes the focus and selects its key (owner issue 1). */
  readonly move: (from: number, tab: number, to: number) => void;
  /**
   * Moves tab `tab` of group `from` into a new group beside group `target` (a tab dropped on an edge, owner round 2,
   * item 42), which shows it, takes the focus and selects its key.
   */
  readonly moveToSplit: (from: number, tab: number, target: number, direction: SplitDirection, side: SplitSide) => void;
  /** Sets the shares of the split at `path` (a sash dragged). */
  readonly resize: (path: readonly number[], sizes: readonly number[]) => void;
  /** Moves the focused tab into the next group (the first after the last); the palette's way to drag a tab. */
  readonly moveActive: () => void;
  readonly closeGroup: (group: number) => void;
  /** Opens the user header in the focused group (J16). */
  readonly openHeader: () => void;
  /**
   * Shows slot `slot` of the shown profile in the focused group: a pick on the pad. The core's selection opens its tab
   * by itself, but a pick of the key already selected changes no selection, so the header or another tab stays shown.
   */
  readonly reveal: (slot: number) => void;
}

export function useEditorGroups(state: State | null, send: (commands: readonly Command[]) => void): EditorGroups {
  const [groups, setGroups] = useState<Groups>(EMPTY_GROUPS);
  const root = `${state?.loads ?? 0}\u0000${state?.root_path ?? ''}\u0000${state?.pad_copy?.folder ?? ''}`;
  const [shownRoot, setShownRoot] = useState(root);
  if (shownRoot !== root) {
    setShownRoot(root);
    setGroups(EMPTY_GROUPS);
  }

  // A rename keeps the profile's tabs; a removed profile closes them.
  const names = state?.profile_names ?? [];
  const lastNames = useRef<readonly string[]>(names);
  useEffect(() => {
    if (lastNames.current !== names && lastNames.current.join('\u0000') !== names.join('\u0000'))
      setGroups((old) => followProfiles(old, lastNames.current, names));
    lastNames.current = names;
  }, [names]);

  // The core's selection opens in the focused group, on the side the core shows.
  const profile = state?.profile?.name ?? null;
  const slot = state?.selected_key ?? null;
  const side: ScriptTab = state?.tab ?? 'press';
  useEffect(() => {
    if (profile === null || slot === null) return;
    setGroups((old) => openTab(old, { kind: 'key', profile, slot, side, preview: true }));
  }, [profile, slot, side]);

  const show = (tab: EditorTab | null, then: readonly Command[] = []) => {
    if (state && tab) {
      const commands = [...selectCommands(state, tab), ...then];
      if (commands.length) send(commands);
    }
  };

  return {
    groups,
    activate: (group, tab, then, side) => {
      setGroups((old) => activate(old, group, tab));
      const shown = groups.list[group]?.tabs[tab] ?? null;
      show(shown?.kind === 'key' && side ? { ...shown, side } : shown, then);
    },
    pin: (group, tab) => setGroups((old) => pinTab(old, group, tab)),
    close: (group, tab) => setGroups((old) => closeTab(old, group, tab)),
    closeActive: () => setGroups((old) => closeTab(old, old.focus, old.list[old.focus].active)),
    split: (direction = 'right') => setGroups((old) => splitGroup(old, direction) ?? old),
    move: (from, tab, to) => {
      const next = moveTab(groups, from, tab, to);
      if (next === groups) return;
      setGroups(next);
      show(activeTab(next));
    },
    moveToSplit: (from, tab, target, direction, side) => {
      const next = moveTabToSplit(groups, from, tab, target, direction, side);
      if (!next) return;
      setGroups(next);
      show(activeTab(next));
    },
    resize: (path, sizes) => setGroups((old) => ({ ...old, layout: resizeSplit(old.layout, path, sizes) })),
    moveActive: () => {
      const { list, focus } = groups;
      const from = list[focus];
      if (list.length < 2 || !from?.tabs[from.active]) return;
      const next = moveTab(groups, focus, from.active, (focus + 1) % list.length);
      setGroups(next);
      show(activeTab(next));
    },
    closeGroup: (group) => {
      const next = closeGroup(groups, group);
      setGroups(next);
      show(activeTab(next));
    },
    openHeader: () => setGroups((old) => openTab(focusGroup(old, old.focus), HEADER_TAB, true)),
    reveal: (picked) => {
      if (profile !== null) setGroups((old) => openTab(old, { kind: 'key', profile, slot: picked, side, preview: true }));
    },
  };
}
