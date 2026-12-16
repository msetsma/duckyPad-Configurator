// F24 B2: the editor's tabs and split groups, as a code editor has them (VS Code: preview tabs, editor groups). Pure
// functions over an immutable value; `useEditorGroups` holds it in the frame. A tab is a key (a profile by name and a
// slot) or the user header. The core edits one key at a time, the selected one (`State.key_editor`), so only the
// focused group's tab is live; the page selects its key when a tab or a group is picked.
import type { ScriptTab } from '../generated/core-protocol';

export const MAX_GROUPS = 3;
export const MAX_TABS = 12;

export type EditorTab =
  | { readonly kind: 'key'; readonly profile: string; readonly slot: number; readonly side: ScriptTab; readonly preview: boolean }
  | { readonly kind: 'header'; readonly preview: false };

export interface Group {
  readonly tabs: readonly EditorTab[];
  /** The shown tab, -1 when the group has none. */
  readonly active: number;
}

/** How the groups sit: side by side (`right`) or one over the other (`down`, owner issue 2). */
export type SplitDirection = 'right' | 'down';

export interface Groups {
  readonly list: readonly Group[];
  readonly focus: number;
  /** The last split's direction, which all the groups follow. */
  readonly direction: SplitDirection;
}

export const EMPTY_GROUPS: Groups = { list: [{ tabs: [], active: -1 }], focus: 0, direction: 'right' };

export const HEADER_TAB: EditorTab = { kind: 'header', preview: false };

export function sameTab(a: EditorTab | null | undefined, b: EditorTab | null | undefined): boolean {
  if (!a || !b) return false;
  if (a.kind === 'header' || b.kind === 'header') return a.kind === b.kind;
  return a.profile === b.profile && a.slot === b.slot;
}

export const activeTab = (groups: Groups, g = groups.focus): EditorTab | null => {
  const group = groups.list[g];
  return group?.tabs[group.active] ?? null;
};

const replaceGroup = (groups: Groups, g: number, group: Group): Groups =>
  ({ ...groups, list: groups.list.map((old, i) => (i === g ? group : old)) });

/**
 * Opens `tab` in the focused group. An open tab of the same key is shown (and keeps or takes `tab`'s side); else the
 * group's preview tab is replaced, as a code editor's single click does. `pin` keeps the tab (an edit, a double-click).
 */
export function openTab(groups: Groups, tab: EditorTab, pin = false): Groups {
  const group = groups.list[groups.focus];
  const at = group.tabs.findIndex((t) => sameTab(t, tab));
  if (at >= 0) {
    const old = group.tabs[at];
    const next: EditorTab = old.kind === 'key' && tab.kind === 'key'
      ? { ...old, side: tab.side, preview: old.preview && !pin } : old;
    return replaceGroup(groups, groups.focus, { tabs: group.tabs.map((t, i) => (i === at ? next : t)), active: at });
  }
  const fresh: EditorTab = tab.kind === 'key' ? { ...tab, preview: !pin } : tab;
  const preview = group.tabs.findIndex((t) => t.preview);
  if (preview >= 0) {
    return replaceGroup(groups, groups.focus, { tabs: group.tabs.map((t, i) => (i === preview ? fresh : t)), active: preview });
  }
  const tabs = [...group.tabs, fresh].slice(-MAX_TABS);
  return replaceGroup(groups, groups.focus, { tabs, active: tabs.length - 1 });
}

/** Keeps a preview tab: it is no longer replaced by the next pick. */
export function pinTab(groups: Groups, g: number, i: number): Groups {
  const group = groups.list[g];
  const tab = group?.tabs[i];
  if (!tab || !tab.preview) return groups;
  return replaceGroup(groups, g, { ...group, tabs: group.tabs.map((t, j) => (j === i ? { ...tab, preview: false } : t)) });
}

/** Shows tab `i` of group `g` and focuses that group. */
export function activate(groups: Groups, g: number, i: number): Groups {
  const group = groups.list[g];
  if (!group || !group.tabs[i]) return groups;
  return { ...replaceGroup(groups, g, { ...group, active: i }), focus: g };
}

export function focusGroup(groups: Groups, g: number): Groups {
  return g >= 0 && g < groups.list.length ? { ...groups, focus: g } : groups;
}

/** Closes a group; the last one stays, empty. */
export function closeGroup(groups: Groups, g: number): Groups {
  if (groups.list.length === 1) return { ...groups, list: [{ tabs: [], active: -1 }], focus: 0 };
  const list = groups.list.filter((_, i) => i !== g);
  return { ...groups, list, focus: Math.min(groups.focus > g ? groups.focus - 1 : groups.focus, list.length - 1) };
}

/** Closes tab `i` of group `g`; an empty group closes unless it is the only one. */
export function closeTab(groups: Groups, g: number, i: number): Groups {
  const group = groups.list[g];
  if (!group?.tabs[i]) return groups;
  const tabs = group.tabs.filter((_, j) => j !== i);
  if (!tabs.length && groups.list.length > 1) return closeGroup(groups, g);
  const active = Math.max(Math.min(group.active >= i ? group.active - 1 : group.active, tabs.length - 1), tabs.length ? 0 : -1);
  return replaceGroup(groups, g, { tabs, active });
}

/**
 * Opens the focused tab again in a new group after it, up to `MAX_GROUPS`; null when full. `right` (Ctrl+\) puts the
 * groups side by side, `down` (Ctrl+Shift+\) one over the other: every group follows the last split's direction.
 */
export function splitGroup(groups: Groups, direction: SplitDirection = 'right'): Groups | null {
  if (groups.list.length >= MAX_GROUPS) return null;
  const tab = activeTab(groups);
  const at = groups.focus + 1;
  const fresh: Group = tab ? { tabs: [tab.kind === 'key' ? { ...tab, preview: false } : tab], active: 0 } : { tabs: [], active: -1 };
  return { list: [...groups.list.slice(0, at), fresh, ...groups.list.slice(at)], focus: at, direction };
}

/** Moves tab `i` of group `from` to the end of group `to`, which shows it and takes the focus (owner issue 1). */
export function moveTab(groups: Groups, from: number, i: number, to: number): Groups {
  const tab = groups.list[from]?.tabs[i];
  if (!tab || from === to || !groups.list[to]) return groups;
  const target = groups.list[to];
  const at = target.tabs.findIndex((t) => sameTab(t, tab));
  const moved = replaceGroup(groups, to, at >= 0 ? { ...target, active: at }
    : { tabs: [...target.tabs, tab.kind === 'key' ? { ...tab, preview: false } : tab], active: target.tabs.length });
  return { ...closeTab({ ...moved, focus: to }, from, i), focus: from < to && moved.list[from].tabs.length === 1 ? to - 1 : to };
}

/** Each key tab mapped by `fn`; a tab it returns null for closes. */
export function mapKeyTabs(groups: Groups, fn: (tab: EditorTab & { kind: 'key' }) => EditorTab | null): Groups {
  let next = groups;
  for (let g = next.list.length - 1; g >= 0; g--) {
    for (let i = next.list[g].tabs.length - 1; i >= 0; i--) {
      const tab = next.list[g].tabs[i];
      if (tab.kind !== 'key') continue;
      const mapped = fn(tab);
      if (mapped === null) next = closeTab(next, g, i);
      else if (mapped !== tab) {
        const group = next.list[g];
        next = replaceGroup(next, g, { ...group, tabs: group.tabs.map((t, j) => (j === i ? mapped : t)) });
      }
    }
  }
  return next;
}

/**
 * The tabs after the profile list changed from `before` to `after`: a renamed profile (same rows, one name changed)
 * keeps its tabs under its new name; a tab of a profile no longer listed closes.
 */
export function followProfiles(groups: Groups, before: readonly string[], after: readonly string[]): Groups {
  const renamed = new Map<string, string>();
  if (before.length === after.length) {
    const changed = before.flatMap((name, i) => (name !== after[i] ? [i] : []));
    if (changed.length === 1) renamed.set(before[changed[0]], after[changed[0]]);
  }
  const names = new Set(after);
  return mapKeyTabs(groups, (tab) => {
    const name = renamed.get(tab.profile) ?? tab.profile;
    if (!names.has(name)) return null;
    return name === tab.profile ? tab : { ...tab, profile: name };
  });
}
