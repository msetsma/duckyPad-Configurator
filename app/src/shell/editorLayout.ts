// Owner round 2, items 38 to 42: how the editor groups sit, as VS Code nests them. A layout is a group, or a split of
// two or more layouts side by side (`right`) or one over the other (`down`) with each child's share of the space.
// "Split down" splits only the focused group: a group in a row splits into a column in its place. Pure functions over
// immutable values; a group is known by its index in `Groups.list`.

/** Side by side (`right`) or one over the other (`down`). */
export type SplitDirection = 'right' | 'down';

export type Layout =
  | { readonly kind: 'group'; readonly group: number }
  | { readonly kind: 'split'; readonly direction: SplitDirection; readonly children: readonly Layout[]; readonly sizes: readonly number[] };

/** Where a split puts the new group: after the group (right or below) or before it (left or above). */
export type SplitSide = 'after' | 'before';

/** The smallest share a child keeps while its sash is dragged. */
export const MIN_SHARE = 0.12;

export const leaf = (group: number): Layout => ({ kind: 'group', group });

/** The groups in screen order: left to right, top to bottom. */
export function groupOrder(layout: Layout): number[] {
  return layout.kind === 'group' ? [layout.group] : layout.children.flatMap(groupOrder);
}

/**
 * `layout` with group `target` split: `fresh` goes beside it in `direction`, on `side`. When the target already sits in
 * a split of that direction the new group joins it (the target gives up half its share); otherwise the target becomes
 * a split of its own.
 */
export function splitLayout(layout: Layout, target: number, direction: SplitDirection, fresh: number, side: SplitSide = 'after'): Layout {
  if (layout.kind === 'group') {
    if (layout.group !== target) return layout;
    const pair = side === 'after' ? [leaf(target), leaf(fresh)] : [leaf(fresh), leaf(target)];
    return { kind: 'split', direction, children: pair, sizes: [0.5, 0.5] };
  }
  const at = layout.children.findIndex((child) => child.kind === 'group' && child.group === target);
  if (at >= 0 && layout.direction === direction) {
    const half = layout.sizes[at] / 2;
    const place = side === 'after' ? at + 1 : at;
    const sizes = layout.sizes.map((size, i) => (i === at ? half : size));
    return {
      ...layout,
      children: [...layout.children.slice(0, place), leaf(fresh), ...layout.children.slice(place)],
      sizes: [...sizes.slice(0, place), half, ...sizes.slice(place)],
    };
  }
  return { ...layout, children: layout.children.map((child) => splitLayout(child, target, direction, fresh, side)) };
}

/** `layout` without group `gone`; its share goes to its neighbours and the groups after it move down one index. */
export function removeGroup(layout: Layout, gone: number): Layout | null {
  if (layout.kind === 'group') {
    if (layout.group === gone) return null;
    return layout.group > gone ? leaf(layout.group - 1) : layout;
  }
  const kept: Layout[] = [];
  const sizes: number[] = [];
  layout.children.forEach((child, i) => {
    const next = removeGroup(child, gone);
    if (next) {
      kept.push(next);
      sizes.push(layout.sizes[i]);
    }
  });
  if (kept.length === 1) return kept[0];
  const total = sizes.reduce((sum, size) => sum + size, 0) || 1;
  // A child left as a split of the same direction merges into this one, so the tree stays as VS Code shows it.
  const children: Layout[] = [];
  const shares: number[] = [];
  kept.forEach((child, i) => {
    const share = sizes[i] / total;
    if (child.kind === 'split' && child.direction === layout.direction) {
      children.push(...child.children);
      shares.push(...child.sizes.map((size) => size * share));
    } else {
      children.push(child);
      shares.push(share);
    }
  });
  return { ...layout, children, sizes: shares };
}

/** The split at `path` (child indices from the root), or null. */
export function splitAt(layout: Layout, path: readonly number[]): Layout | null {
  let node: Layout | undefined = layout;
  for (const i of path) node = node?.kind === 'split' ? node.children[i] : undefined;
  return node?.kind === 'split' ? node : null;
}

/** `layout` with the split at `path` given `sizes` (each at least `MIN_SHARE`, together 1). */
export function resizeSplit(layout: Layout, path: readonly number[], sizes: readonly number[]): Layout {
  if (layout.kind !== 'split') return layout;
  if (!path.length) return { ...layout, sizes: [...sizes] };
  const [head, ...rest] = path;
  return { ...layout, children: layout.children.map((child, i) => (i === head ? resizeSplit(child, rest, sizes) : child)) };
}

/** The shares after the sash between child `at` and `at + 1` moved by `delta` (a share of the whole split). */
export function moveSash(sizes: readonly number[], at: number, delta: number): number[] {
  const pair = sizes[at] + sizes[at + 1];
  const first = Math.min(Math.max(sizes[at] + delta, MIN_SHARE), pair - MIN_SHARE);
  return sizes.map((size, i) => (i === at ? first : i === at + 1 ? pair - first : size));
}
