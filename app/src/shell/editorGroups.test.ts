import { describe, expect, it } from 'vitest';
import {
  activate, activeTab, closeTab, EMPTY_GROUPS, followProfiles, HEADER_TAB, MAX_GROUPS, MAX_TABS, moveTab, openTab, pinTab,
  splitGroup, type EditorTab, type Groups,
} from './editorGroups';

type KeyTab = EditorTab & { kind: 'key' };
const key = (profile: string, slot: number, preview = true): KeyTab => ({ kind: 'key', profile, slot, side: 'press', preview });
const names = (groups: Groups, g = groups.focus) =>
  groups.list[g].tabs.map((t) => (t.kind === 'header' ? 'UH' : `${t.profile}:${t.slot}${t.preview ? '*' : ''}`));

describe('openTab', () => {
  it('replaces the preview tab, as a single click does; a pinned tab stays', () => {
    let groups = openTab(EMPTY_GROUPS, key('A', 0));
    groups = openTab(groups, key('A', 1));
    expect(names(groups)).toEqual(['A:1*']);
    groups = openTab(groups, key('A', 2), true); // takes the preview's place, pinned
    expect(names(groups)).toEqual(['A:2']);
    groups = openTab(groups, key('B', 0));
    expect(names(groups)).toEqual(['A:2', 'B:0*']);
    groups = openTab(groups, key('B', 1));
    expect(names(groups)).toEqual(['A:2', 'B:1*']);
    expect(groups.list[0].active).toBe(1);
  });

  it('shows an open tab of the same key, takes its side and pins it on request', () => {
    let groups = openTab(EMPTY_GROUPS, key('A', 0));
    groups = openTab(groups, key('A', 1), true);
    groups = openTab(groups, key('A', 0));
    expect(names(groups)).toEqual(['A:1', 'A:0*']);
    groups = openTab(activate(groups, 0, 0), { ...key('A', 0), side: 'release' }, true);
    expect(names(groups)).toEqual(['A:1', 'A:0']);
    expect(groups.list[0].active).toBe(1);
    expect(activeTab(groups)).toMatchObject({ profile: 'A', slot: 0, side: 'release', preview: false });
    expect(groups).not.toBe(EMPTY_GROUPS);
    expect(EMPTY_GROUPS.list[0].tabs).toEqual([]); // never changed in place
  });

  it('opens the header once and keeps at most MAX_TABS tabs', () => {
    let groups = openTab(EMPTY_GROUPS, HEADER_TAB, true);
    groups = openTab(groups, HEADER_TAB, true);
    expect(names(groups)).toEqual(['UH']);
    for (let slot = 0; slot < MAX_TABS + 2; slot++) groups = openTab(groups, key('A', slot), true);
    expect(groups.list[0].tabs).toHaveLength(MAX_TABS);
    expect(names(groups).at(-1)).toBe(`A:${MAX_TABS + 1}`);
  });
});

it('pinTab keeps a preview tab', () => {
  const groups = pinTab(openTab(EMPTY_GROUPS, key('A', 0)), 0, 0);
  expect(names(groups)).toEqual(['A:0']);
  expect(pinTab(groups, 0, 0)).toBe(groups);
  expect(names(openTab(groups, key('A', 1)))).toEqual(['A:0', 'A:1*']);
});

describe('closeTab', () => {
  it('shows the tab before the closed one, and leaves the last group empty', () => {
    let groups = openTab(openTab(openTab(EMPTY_GROUPS, key('A', 0), true), key('A', 1), true), key('A', 2), true);
    groups = closeTab(groups, 0, 2);
    expect(names(groups)).toEqual(['A:0', 'A:1']);
    expect(groups.list[0].active).toBe(1);
    groups = closeTab(activate(groups, 0, 0), 0, 0);
    expect(names(groups)).toEqual(['A:1']);
    expect(groups.list[0].active).toBe(0);
    groups = closeTab(groups, 0, 0);
    expect(groups.list).toEqual([{ tabs: [], active: -1 }]);
    expect(closeTab(groups, 0, 0)).toBe(groups);
  });

  it('closes a group whose last tab closes, when another group is left', () => {
    const groups = splitGroup(openTab(EMPTY_GROUPS, key('A', 0)))!;
    const closed = closeTab(groups, 1, 0);
    expect(closed.list).toHaveLength(1);
    expect(closed.focus).toBe(0);
  });
});

describe('splitGroup', () => {
  it('opens the focused tab again, pinned, in a new group to the right, up to MAX_GROUPS', () => {
    let groups: Groups | null = openTab(EMPTY_GROUPS, key('A', 0));
    for (let n = 2; n <= MAX_GROUPS; n++) {
      groups = splitGroup(groups!);
      expect(groups!.list).toHaveLength(n);
      expect(groups!.focus).toBe(n - 1);
      expect(names(groups!)).toEqual(['A:0']);
    }
    expect(MAX_GROUPS).toBe(3);
    expect(splitGroup(groups!)).toBeNull();
  });

  it('splits an empty group into an empty one', () => {
    expect(splitGroup(EMPTY_GROUPS)!.list).toEqual([{ tabs: [], active: -1 }, { tabs: [], active: -1 }]);
  });
});

describe('moveTab', () => {
  it('moves a tab to the end of another group, which shows it and takes the focus', () => {
    let groups = openTab(openTab(EMPTY_GROUPS, key('A', 0), true), key('A', 1), true);
    groups = splitGroup(groups)!; // group 1 holds A:1
    groups = activate(groups, 0, 0);
    const moved = moveTab(groups, 0, 0, 1);
    expect(names(moved, 0)).toEqual(['A:1']);
    expect(names(moved, 1)).toEqual(['A:1', 'A:0']);
    expect(moved.focus).toBe(1);
    expect(moved.list[1].active).toBe(1);
  });

  it('shows the open tab of the same key instead of a second one, and closes a group left empty', () => {
    const groups = splitGroup(openTab(EMPTY_GROUPS, key('A', 0)))!;
    const moved = moveTab(groups, 0, 0, 1);
    expect(moved.list).toHaveLength(1);
    expect(names(moved, 0)).toEqual(['A:0']);
    expect(moved.focus).toBe(0);
    expect(moveTab(groups, 0, 0, 0)).toBe(groups);
    expect(moveTab(groups, 0, 5, 1)).toBe(groups);
  });
});

describe('followProfiles', () => {
  const groups = splitGroup(openTab(openTab(EMPTY_GROUPS, key('A', 0), true), key('B', 1), true))!;

  it('keeps the tabs of a renamed profile under its new name', () => {
    const next = followProfiles(groups, ['A', 'B'], ['A', 'Bee']);
    expect(names(next, 0)).toEqual(['A:0', 'Bee:1']);
    expect(names(next, 1)).toEqual(['Bee:1']);
  });

  it('closes the tabs of a removed profile, and a group left empty', () => {
    const next = followProfiles(groups, ['A', 'B'], ['A']);
    expect(next.list).toHaveLength(1);
    expect(names(next, 0)).toEqual(['A:0']);
  });

  it('keeps the header tab and changes nothing when the names stay', () => {
    const withHeader = openTab(groups, HEADER_TAB, true);
    expect(followProfiles(withHeader, ['A', 'B'], ['A', 'B'])).toBe(withHeader);
    const none = followProfiles(withHeader, ['A', 'B'], []);
    expect(none.list).toHaveLength(1);
    expect(names(none, 0)).toEqual(['UH']);
  });
});

describe('split direction (owner issue 2)', () => {
  it('puts the groups one over the other after a split down, and side by side after a split right', () => {
    const down = splitGroup(openTab(EMPTY_GROUPS, key('A', 0)), 'down')!;
    expect(down.direction).toBe('down');
    expect(down.list).toHaveLength(2);
    expect(splitGroup(down)!.direction).toBe('right');
    expect(closeTab(down, 1, 0).direction).toBe('down');
  });
});
