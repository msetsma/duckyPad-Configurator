// Owner round 2, items 38 and 39: the editor groups as VS Code lays them out. Each split is a flex row or column; a
// 1 px divider sits between its children, with a wider invisible sash to drag (the accent shows on hover and while
// dragged). Arrow keys move a focused sash, a double-click shares the two neighbours evenly.
import { Fragment, useRef, type KeyboardEvent, type PointerEvent, type ReactNode } from 'react';
import { moveSash, type Layout } from './editorLayout';

interface SashProps {
  direction: 'right' | 'down';
  sizes: readonly number[];
  at: number;
  onResize: (sizes: readonly number[]) => void;
}

const KEY_STEP = 0.03;

function Sash({ direction, sizes, at, onResize }: SashProps) {
  const drag = useRef<{ start: number; whole: number; sizes: readonly number[] } | null>(null);
  const along = (event: PointerEvent) => (direction === 'right' ? event.clientX : event.clientY);

  function onPointerDown(event: PointerEvent<HTMLDivElement>) {
    if (event.button !== 0) return;
    const box = event.currentTarget.parentElement?.getBoundingClientRect();
    if (!box) return;
    event.preventDefault();
    event.currentTarget.setPointerCapture(event.pointerId);
    drag.current = { start: along(event), whole: direction === 'right' ? box.width : box.height, sizes };
    event.currentTarget.dataset.dragging = '';
    document.body.classList.add(direction === 'right' ? 'resizing-x' : 'resizing-y');
  }
  function onPointerMove(event: PointerEvent<HTMLDivElement>) {
    const start = drag.current;
    if (start && start.whole > 0) onResize(moveSash(start.sizes, at, (along(event) - start.start) / start.whole));
  }
  function end(event: PointerEvent<HTMLDivElement>) {
    if (!drag.current) return;
    drag.current = null;
    delete event.currentTarget.dataset.dragging;
    document.body.classList.remove('resizing-x', 'resizing-y');
  }
  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    const back = direction === 'right' ? 'ArrowLeft' : 'ArrowUp';
    const forth = direction === 'right' ? 'ArrowRight' : 'ArrowDown';
    if (event.key !== back && event.key !== forth) return;
    event.preventDefault();
    onResize(moveSash(sizes, at, event.key === forth ? KEY_STEP : -KEY_STEP));
  }
  const even = () => {
    const pair = (sizes[at] + sizes[at + 1]) / 2;
    onResize(sizes.map((size, i) => (i === at || i === at + 1 ? pair : size)));
  };
  return (
    <div className="sash" data-direction={direction} role="separator" tabIndex={0} aria-label="Editor group size"
      aria-orientation={direction === 'right' ? 'vertical' : 'horizontal'} aria-valuenow={Math.round(sizes[at] * 100)}
      title="Drag to resize, double-click to share evenly"
      onPointerDown={onPointerDown} onPointerMove={onPointerMove} onPointerUp={end} onPointerCancel={end}
      onDoubleClick={even} onKeyDown={onKeyDown} />
  );
}

interface LayoutViewProps {
  layout: Layout;
  /** Child indices from the root to this node. */
  path?: readonly number[];
  group: (index: number) => ReactNode;
  onResize: (path: readonly number[], sizes: readonly number[]) => void;
}

export function EditorLayoutView({ layout, path = [], group, onResize }: LayoutViewProps) {
  if (layout.kind === 'group') return <>{group(layout.group)}</>;
  return (
    <div className="split-view" data-direction={layout.direction}>
      {layout.children.map((child, i) => (
        <Fragment key={child.kind === 'group' ? `g${child.group}` : `s${i}`}>
          {i > 0 && <Sash direction={layout.direction} sizes={layout.sizes} at={i - 1}
            onResize={(sizes) => onResize(path, sizes)} />}
          <div className="split-pane" style={{ flexGrow: layout.sizes[i], flexBasis: 0 }}>
            <EditorLayoutView layout={child} path={[...path, i]} group={group} onResize={onResize} />
          </div>
        </Fragment>
      ))}
    </div>
  );
}
