import { useEffect, useRef, useState, type CSSProperties, type KeyboardEvent, type PointerEvent } from 'react';
import type { Command } from './generated/core-protocol';

/** Pixels the pointer must travel before a press on a tab becomes a drag. */
const DRAG_THRESHOLD = 5;

/** Alt with these keys moves the focused profile tab (edge case PR-17); the tabs ignore Alt keys. */
const KEY_STEPS: Record<string, -1 | 1 | 'first' | 'last'> = {
  ArrowUp: -1,
  ArrowDown: 1,
  Home: 'first',
  End: 'last',
};

/** A profile tab's row in `State.profile_names`. The search hides rows, so a tab's place in the list is not its row. */
function rowOf(element: Element | null): number | null {
  const tab = element?.closest<HTMLElement>('[role=tab][data-row]');
  return tab ? Number(tab.dataset.row) : null;
}

interface Drag {
  source: number;
  x: number;
  y: number;
  moved: boolean;
}

interface ReorderOptions {
  count: number;
  /** The selected profile row, which the core selects again after a move. */
  selected: number | null;
  /** True while a move would be refused (an operation, a pending reply, nothing editable). */
  disabled: boolean;
  /** The profile names in order: a dropped tab stays where it was dropped until they change. */
  order?: string;
  send: (command: Command) => void;
}

/** The row the dragged tab is over after moving `dy` pixels: counted over the tabs shown, as the search hides some. */
function travelTarget(list: HTMLElement | null, source: number, dy: number, height: number): number {
  const rows = [...(list?.querySelectorAll<HTMLElement>('[role=tab][data-row]') ?? [])].map((tab) => Number(tab.dataset.row));
  const at = rows.indexOf(source);
  if (at < 0) return source;
  return rows[Math.max(0, Math.min(rows.length - 1, at + Math.round(dy / height)))];
}

/** How long a dropped tab waits for the core's new order before it goes back (a refused move). */
const SETTLE_MS = 800;

interface Dragging {
  source: number;
  target: number | null;
  /** How far the pointer moved down since the press, and the height of a tab. */
  dy: number;
  height: number;
  /** Dropped and sent: the tabs keep their new places until the new order comes. */
  dropped: boolean;
}

/**
 * Owner round 2, items 21 and 50: the tab under the pointer follows it and the tabs it passes slide out of its way, so
 * the list shows the new order while the drag goes on; on drop the tab slides into its place.
 */
function shift(dragging: Dragging | null, index: number): CSSProperties | undefined {
  if (!dragging || dragging.target === null) return undefined;
  const { source, target, dy, height, dropped } = dragging;
  if (index === source) return { transform: `translateY(${dropped ? (target - source) * height : dy}px)` };
  if (target > source && index > source && index <= target) return { transform: `translateY(${-height}px)` };
  if (target < source && index >= target && index < source) return { transform: `translateY(${height}px)` };
  return undefined;
}

/** The row a key press in the profile list moves `from` to, or null when it is not a move key. */
export function keyTarget(event: { key: string; altKey: boolean; ctrlKey: boolean; metaKey: boolean; shiftKey: boolean },
  from: number, count: number): number | null {
  if (!event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return null;
  const step = KEY_STEPS[event.key];
  if (step === undefined) return null;
  const to = step === 'first' ? 0 : step === 'last' ? count - 1 : from + step;
  return Math.max(0, Math.min(count - 1, to));
}

/**
 * Drag reorder and the keyboard move of the profile tabs. Both send `move_profile_to`, which
 * selects the moved profile; the core does the swaps (shift_up, shift_down) and keeps the order rules.
 * The drag uses pointer events, not HTML drag and drop, which the Tauri webview takes for file drops.
 */
export function useProfileReorder({ count, selected, disabled, order = '', send }: ReorderOptions) {
  const drag = useRef<Drag | null>(null);
  const list = useRef<HTMLElement | null>(null);
  /** The row a keyboard move goes to; its tab takes the focus once the reply is in. */
  const focusAfterMove = useRef<number | null>(null);
  // `target` stays null until the pointer has moved past the threshold onto a tab.
  const [dragging, setDragging] = useState<Dragging | null>(null);

  // A dropped tab keeps its place until the new order comes in, then the tabs show it without a jump.
  useEffect(() => {
    if (!dragging?.dropped) return;
    const timer = setTimeout(() => setDragging(null), SETTLE_MS);
    return () => clearTimeout(timer);
  }, [dragging?.dropped]);
  useEffect(() => { setDragging((current) => (current?.dropped ? null : current)); }, [order]);

  // A keyboard move keeps the focus on the moved tab, at its target row. The tabs wait while the
  // reply is due, so the focus moves when they are enabled again; this also covers a move that
  // leaves `selected` and `count` as they were (a tab that was not selected moved onto the selected row).
  useEffect(() => {
    const row = focusAfterMove.current;
    if (row === null || disabled) return;
    focusAfterMove.current = null;
    list.current?.querySelector<HTMLElement>(`[role=tab][data-row="${row}"]`)?.focus();
  }, [selected, count, disabled]);

  useEffect(() => {
    if (!dragging || dragging.dropped) return;
    const move = (event: globalThis.PointerEvent) => {
      const current = drag.current;
      if (!current) return;
      if (!current.moved && Math.hypot(event.clientX - current.x, event.clientY - current.y) < DRAG_THRESHOLD) return;
      current.moved = true;
      // The row the dragged tab's middle is over: the tabs it passed have slid out of its way, so the pointer's travel
      // counts, not the tab under it.
      // With no layout (a test page) the tab under the pointer is the target, as before.
      const dy = event.clientY - current.y;
      const target = dragging.height > 0 ? travelTarget(list.current, current.source, dy, dragging.height)
        : event.target instanceof Element ? rowOf(event.target) : null;
      setDragging({ ...dragging, source: current.source, target, dy });
    };
    const finish = () => {
      drag.current = null;
      setDragging(null);
    };
    const drop = () => {
      const current = drag.current;
      if (current?.moved && dragging.target !== null && dragging.target !== current.source && !disabled) {
        send({ name: 'move_profile_to', source: current.source, target: dragging.target });
        drag.current = null;
        setDragging({ ...dragging, dropped: true });
        return;
      }
      finish();
    };
    const cancel = (event: globalThis.KeyboardEvent) => {
      if (event.key === 'Escape') finish();
    };
    window.addEventListener('pointermove', move);
    window.addEventListener('pointerup', drop);
    window.addEventListener('pointercancel', finish);
    window.addEventListener('keydown', cancel);
    return () => {
      window.removeEventListener('pointermove', move);
      window.removeEventListener('pointerup', drop);
      window.removeEventListener('pointercancel', finish);
      window.removeEventListener('keydown', cancel);
    };
  }, [dragging, disabled, send]);

  /** Handles Alt+Up, Alt+Down, Alt+Home and Alt+End on a focused tab; returns true when it took the key. */
  function onListKeyDown(event: KeyboardEvent<HTMLElement>): boolean {
    const target = event.target as Element;
    const from = target.matches('[role=tab]') ? rowOf(target) : null;
    if (from === null) return false;
    const to = keyTarget(event, from, count);
    if (to === null && event.altKey && (event.key === 'ArrowLeft' || event.key === 'ArrowRight')) {
      event.preventDefault(); // keeps Alt+Left from going back in the webview
      return true;
    }
    if (to === null) return false;
    event.preventDefault();
    if (to === from || disabled) return true;
    list.current = event.currentTarget;
    focusAfterMove.current = to;
    send({ name: 'move_profile_to', source: from, target: to });
    return true;
  }

  function tabProps(index: number) {
    const target = dragging?.target === index && dragging.source !== index;
    return {
      'aria-keyshortcuts': 'Alt+ArrowUp Alt+ArrowDown Alt+Home Alt+End',
      'data-row': index,
      'data-dragging': dragging?.source === index && dragging.target !== null ? '' : undefined,
      'data-drop': target ? (index < dragging.source ? 'before' : 'after') : undefined,
      style: shift(dragging, index),
      onPointerDown: (event: PointerEvent<HTMLElement>) => {
        if (disabled || event.button !== 0 || dragging?.dropped) return;
        list.current = event.currentTarget.closest<HTMLElement>('[role=tablist]');
        drag.current = { source: index, x: event.clientX, y: event.clientY, moved: false };
        setDragging({ source: index, target: null, dy: 0, height: event.currentTarget.offsetHeight, dropped: false });
      },
    };
  }

  /** On the tab list: marks a drag in progress, which turns the tabs' slide on. */
  const listProps = { 'data-reordering': dragging && dragging.target !== null ? (dragging.dropped ? 'dropped' : 'dragging') : undefined };

  return { onListKeyDown, tabProps, listProps };
}
