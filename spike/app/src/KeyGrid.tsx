// The 68 key slots (check S2). Drag uses pointer events only, never HTML5 drag and drop (broken in WebKitGTK).
import { useRef, useState, type PointerEvent } from 'react';

export type Key = { slot: number; name: string | null; script: string; color: number[] | null };

type Props = {
  keys: Map<number, Key>;
  visible: Set<number>;
  selected: number | null;
  onSelect: (slot: number) => void;
  onSwap: (from: number, to: number) => void;
};

const RE_LABELS = ['RE1 CW', 'RE1 CCW', 'RE1 push', 'RE2 CW', 'RE2 CCW', 'RE2 push'];

const range = (start: number, count: number) => Array.from({ length: count }, (_, i) => start + i);

export const SECTIONS: { title: string; slots: number[]; cols: number }[] = [
  { title: 'Onboard keys (0-19)', slots: range(0, 20), cols: 4 },
  { title: 'Encoders (20-25)', slots: range(20, 6), cols: 3 },
  { title: 'Spare pads (26-35, never shown by the app)', slots: range(26, 10), cols: 5 },
  ...range(0, 4).map((m) => ({ title: `Expansion module ${m + 1} (${36 + m * 8}-${43 + m * 8})`, slots: range(36 + m * 8, 8), cols: 8 })),
];

export function slotKind(slot: number): 'onboard' | 'encoder' | 'spare' | 'expansion' {
  if (slot < 20) return 'onboard';
  if (slot < 26) return 'encoder';
  if (slot < 36) return 'spare';
  return 'expansion';
}

function slotAt(x: number, y: number): number | null {
  const el = document.elementFromPoint(x, y)?.closest<HTMLElement>('[data-slot]');
  return el ? Number(el.dataset.slot) : null;
}

export function KeyGrid({ keys, visible, selected, onSelect, onSwap }: Props) {
  const [drag, setDrag] = useState<{ from: number; over: number | null; moved: boolean } | null>(null);
  const start = useRef<{ x: number; y: number } | null>(null);

  const down = (e: PointerEvent<HTMLDivElement>) => {
    const slot = slotAt(e.clientX, e.clientY);
    if (slot === null || !visible.has(slot) || e.button !== 0) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    start.current = { x: e.clientX, y: e.clientY };
    setDrag({ from: slot, over: slot, moved: false });
  };

  const move = (e: PointerEvent<HTMLDivElement>) => {
    if (!drag || !start.current) return;
    const moved = drag.moved || Math.hypot(e.clientX - start.current.x, e.clientY - start.current.y) > 4;
    const over = slotAt(e.clientX, e.clientY);
    if (moved !== drag.moved || over !== drag.over) setDrag({ ...drag, over, moved });
  };

  const up = () => {
    if (!drag) return;
    const { from, over, moved } = drag;
    setDrag(null);
    start.current = null;
    if (!moved) onSelect(from);
    else if (over !== null && over !== from && visible.has(over)) onSwap(from, over);
  };

  return (
    <div className="grid-root" onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={() => setDrag(null)}>
      {SECTIONS.map((section) => (
        <section key={section.title}>
          <h3>{section.title}</h3>
          <div className="slots" style={{ gridTemplateColumns: `repeat(${section.cols}, 1fr)` }}>
            {section.slots.map((slot) => {
              const key = keys.get(slot);
              const classes = ['slot', slotKind(slot)];
              if (!visible.has(slot)) classes.push('hidden');
              if (key) classes.push('filled');
              if (slot === selected) classes.push('selected');
              if (drag?.moved && slot === drag.from) classes.push('dragging');
              if (drag?.moved && slot === drag.over && slot !== drag.from) classes.push(visible.has(slot) ? 'target' : 'blocked');
              const label = slot >= 20 && slot < 26 ? RE_LABELS[slot - 20] : `#${slot}`;
              return (
                <div key={slot} data-slot={slot} className={classes.join(' ')}>
                  <span className="slot-no">{label}</span>
                  <span className="slot-name">{key ? key.name || '(no name)' : ''}</span>
                </div>
              );
            })}
          </div>
        </section>
      ))}
    </div>
  );
}
