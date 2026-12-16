// F24 B2: a splitter between two panes. Drag it, or focus it and press the arrow keys; a double-click resets it.
import { useRef, type KeyboardEvent, type PointerEvent } from 'react';

interface SplitterProps {
  /** `v` sits between columns and drags sideways; `h` sits between rows and drags up and down. */
  orientation: 'v' | 'h';
  label: string;
  /** The size it sets, px. */
  value: number;
  min: number;
  max: number;
  /** 1 when dragging right or down grows the size, -1 when it shrinks it (a pane after the splitter). */
  direction?: 1 | -1;
  onResize: (value: number) => void;
  onReset: () => void;
}

const STEP = 16;

export function Splitter({ orientation, label, value, min, max, direction = 1, onResize, onReset }: SplitterProps) {
  const drag = useRef<{ start: number; value: number } | null>(null);
  const along = (event: PointerEvent) => (orientation === 'v' ? event.clientX : event.clientY);

  function onPointerDown(event: PointerEvent<HTMLDivElement>) {
    if (event.button !== 0) return;
    event.preventDefault();
    event.currentTarget.setPointerCapture(event.pointerId);
    drag.current = { start: along(event), value };
    document.body.classList.add(orientation === 'v' ? 'resizing-x' : 'resizing-y');
    event.currentTarget.dataset.dragging = '';
  }

  function onPointerMove(event: PointerEvent<HTMLDivElement>) {
    if (drag.current) onResize(drag.current.value + direction * (along(event) - drag.current.start));
  }

  function end(event: PointerEvent<HTMLDivElement>) {
    if (!drag.current) return;
    drag.current = null;
    document.body.classList.remove('resizing-x', 'resizing-y');
    delete event.currentTarget.dataset.dragging;
  }

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    const back = orientation === 'v' ? 'ArrowLeft' : 'ArrowUp';
    const forth = orientation === 'v' ? 'ArrowRight' : 'ArrowDown';
    const steps: Partial<Record<string, number>> = { [back]: -STEP * direction, [forth]: STEP * direction };
    if (event.key === 'Home') onResize(min);
    else if (event.key === 'End') onResize(max);
    else if (steps[event.key] !== undefined) onResize(value + steps[event.key]!);
    else return;
    event.preventDefault();
  }

  return (
    <div className={`split ${orientation}`} role="separator" tabIndex={0} aria-label={label}
      aria-orientation={orientation === 'v' ? 'vertical' : 'horizontal'} aria-valuenow={value} aria-valuemin={min} aria-valuemax={max}
      title={`${label}: drag to resize, double-click to reset`}
      onPointerDown={onPointerDown} onPointerMove={onPointerMove} onPointerUp={end} onPointerCancel={end}
      onDoubleClick={onReset} onKeyDown={onKeyDown} />
  );
}
