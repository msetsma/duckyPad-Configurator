// Drag to swap with pointer events (G8, G19). WebKitGTK has no HTML5 drag and drop, so the grid
// follows the pointer itself: a press on a key that moves past DRAG_START_PX starts a drag, the slot
// under the pointer is the target, and the release drops there (or nowhere, off every slot).
import { useEffect, useLayoutEffect, useRef, useState, type PointerEvent as ReactPointerEvent, type RefObject } from 'react';

/** Movement that turns a press into a drag; less stays a click. */
export const DRAG_START_PX = 4;

export interface Drag {
  source: number;
  /** The slot under the pointer, or null off every slot and over the source itself. */
  destination: number | null;
}

interface Pending {
  source: number;
  x: number;
  y: number;
  active: boolean;
}

interface DragHandlers {
  /** The running drag, for the feedback; null while none runs. */
  drag: Drag | null;
  /** A key slot's `onPointerDown`. */
  start: (slot: number, event: ReactPointerEvent) => void;
  /** True once for the click a browser sends after a drag ended on its own slot; that click is the drop. */
  takeClick: () => boolean;
}

/** The slot of the `[data-slot]` cell under the pointer inside `grid`, or null. */
function slotAt(grid: HTMLElement | null, event: PointerEvent): number | null {
  // Touch input captures the pointer to the pressed element, so its target is not the cell under it.
  const hit = document.elementFromPoint(event.clientX, event.clientY) ?? (event.target instanceof Element ? event.target : null);
  const cell = hit?.closest<HTMLElement>('[data-slot]');
  return cell && grid?.contains(cell) ? Number(cell.dataset.slot) : null;
}

/**
 * Drag state for the grid in `grid`. `canDrag(slot)` says whether a press on the slot may become a drag now (the
 * caller allows only a slot with a key, while commands may go out). It is asked as the pointer moves, not at the
 * press: a press made before the last command's reply drags once the reply is in (dpc-3ws).
 * `onDrop(source, destination)` gets null as destination for a drop off every slot.
 * A drag belongs to one `scope` (the shown profile and module page): a new scope ends it without a drop (B192).
 */
export function useKeyDrag(
  grid: RefObject<HTMLElement | null>,
  scope: string,
  canDrag: (slot: number) => boolean,
  onDrop: (source: number, destination: number | null) => void,
): DragHandlers {
  const [drag, setDrag] = useState<Drag | null>(null);
  const pending = useRef<Pending | null>(null);
  const swallowClick = useRef(false);
  const latest = useRef({ canDrag, onDrop });
  latest.current = { canDrag, onDrop };
  const [listening, setListening] = useState(false);

  /** End the press without a drop while its button is still down. */
  function abandon() {
    const press = pending.current;
    pending.current = null;
    setListening(false);
    setDrag(null);
    if (!press?.active) return;
    // The button is still down: the click its release may send is part of the cancelled drag.
    swallowClick.current = true;
    const release = () => setTimeout(() => { swallowClick.current = false; }, 0);
    window.addEventListener('pointerup', release, { once: true, capture: true });
    window.addEventListener('pointercancel', release, { once: true, capture: true });
  }

  // A layout effect, so no release can drop on the new scope before the drag ends.
  const shownScope = useRef(scope);
  useLayoutEffect(() => {
    if (shownScope.current === scope) return;
    shownScope.current = scope;
    abandon();
  }, [scope]);

  useEffect(() => {
    if (!listening) return;
    const move = (event: PointerEvent) => {
      const press = pending.current;
      if (!press) return;
      // No button held: the release went missing (focus or capture lost), so the press ends without a drop.
      if ((event.buttons & 1) === 0) return end(event, false);
      if (!press.active) {
        if (Math.hypot(event.clientX - press.x, event.clientY - press.y) < DRAG_START_PX) return;
        if (!latest.current.canDrag(press.source)) return;
        press.active = true;
      }
      const under = slotAt(grid.current, event);
      setDrag({ source: press.source, destination: under === press.source ? null : under });
    };
    function end(event: PointerEvent, drop: boolean) {
      const press = pending.current;
      pending.current = null;
      setListening(false);
      setDrag(null);
      if (!press?.active) return;
      swallowClick.current = true;
      // The click, if the browser sends one, comes in this task; a drop elsewhere sends none.
      setTimeout(() => { swallowClick.current = false; }, 0);
      if (!drop) return;
      const under = slotAt(grid.current, event);
      latest.current.onDrop(press.source, under === press.source ? null : under);
    }
    const up = (event: PointerEvent) => end(event, true);
    const cancel = (event: PointerEvent) => end(event, false);
    const escape = (event: KeyboardEvent) => {
      if (event.key !== 'Escape' || !pending.current?.active) return;
      event.preventDefault();
      abandon();
    };
    window.addEventListener('pointermove', move);
    window.addEventListener('pointerup', up);
    window.addEventListener('pointercancel', cancel);
    window.addEventListener('keydown', escape, true);
    return () => {
      window.removeEventListener('pointermove', move);
      window.removeEventListener('pointerup', up);
      window.removeEventListener('pointercancel', cancel);
      window.removeEventListener('keydown', escape, true);
    };
  }, [listening, grid]);

  return {
    drag,
    start(slot, event) {
      if (event.button !== 0) return;
      pending.current = { source: slot, x: event.clientX, y: event.clientY, active: false };
      setListening(true);
    },
    takeClick() {
      const swallow = swallowClick.current;
      swallowClick.current = false;
      return swallow;
    },
  };
}
