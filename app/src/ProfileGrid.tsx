import { Button } from '@ui-sdk/react/button';
import { useRef, useState, type CSSProperties, type KeyboardEvent } from 'react';
import type { KeyView, MoveKey, ProfileView, SelectKey, SetLandscape, State, TurnPage } from './generated/core-protocol';
import {
  arrowTarget, channelCaption, encoderCaption, encoderName, isChannel, isEncoder, switchCaption, switchColumns, switchOrder,
} from './keyGrid';
import { useKeyDrag } from './useKeyDrag';

export type KeyGridCommand = SelectKey | MoveKey | TurnPage | SetLandscape;

interface GridProps {
  state: State;
  profile: ProfileView;
  /** No command may go out now (an operation runs, or the last command has no reply yet). */
  disabled: boolean;
  send: (command: KeyGridCommand) => void;
}

/** A block of slots that arrow keys move through: the switches, the encoders, the shown module's channels. */
interface Block {
  label: string;
  className: string;
  slots: number[];
  columns: number;
  style?: CSSProperties;
}

/** The last swap, which Undo swaps back (KY-17). */
interface Swap {
  source: number;
  destination: number;
}

export function ProfileGrid({ state, profile, disabled, send }: GridProps) {
  const model = state.device_model;
  const visible = state.visible_slots;
  const keys = new Map(profile.keys.map((key) => [key.slot, key]));
  const editable = state.editable && !disabled;
  const grid = useRef<HTMLDivElement>(null);
  const buttons = useRef(new Map<number, HTMLButtonElement>());
  const [focusSlot, setFocusSlot] = useState<number | null>(null);
  const [carrySource, setCarry] = useState<number | null>(null);
  const [lastSwap, setLastSwap] = useState<Swap | null>(null);
  // Carry and undo belong to one profile: a removed or renamed profile ends them.
  const scope = `${state.selected_profile}
${profile.name}`;
  const [shownScope, setShownScope] = useState(scope);
  if (shownScope !== scope) {
    setShownScope(scope);
    setCarry(null);
    setLastSwap(null);
  }
  // A carry or an undo whose slots the grid no longer shows (another module page) ends for good (B82).
  const carry = carrySource !== null && visible.includes(carrySource) && keys.has(carrySource) ? carrySource : null;
  if (carrySource !== null && carry === null) setCarry(null);
  const swapShown = lastSwap !== null && visible.includes(lastSwap.source) && visible.includes(lastSwap.destination);
  if (lastSwap !== null && !swapShown) setLastSwap(null);
  // Until the core's state shows the moved key in its new slot, there is nothing to swap back.
  const undo = swapShown && keys.has(lastSwap.destination) ? lastSwap : null;

  function move(source: number, destination: number) {
    if (!editable || source === destination || !keys.has(source)) return;
    send({ name: 'move_key', source, destination });
    setLastSwap({ source, destination });
    setCarry(null);
  }

  function select(slot: number) {
    if (editable) send({ name: 'select_key', slot });
  }

  const { drag, start, takeClick } = useKeyDrag(grid, (slot) => editable && keys.has(slot), (source, destination) => {
    // Tk: a drop on a slot swaps and selects it; a drop off every slot selects the dragged key again.
    if (destination === null) select(source);
    else move(source, destination);
  });

  function caption(slot: number): string {
    if (isEncoder(slot)) return encoderCaption(slot);
    if (isChannel(slot)) return channelCaption(slot);
    return switchCaption(slot, model, keys.get(slot));
  }

  function spoken(slot: number): string {
    if (isEncoder(slot)) return encoderName(slot);
    if (isChannel(slot)) return `Module ${state.expansion_page + 1} ${channelCaption(slot)}`;
    return caption(slot);
  }

  const switches = switchOrder(visible, profile.landscape);
  const blocks: Block[] = [{
    label: 'Keys', className: 'pad-keys', slots: switches, columns: switchColumns(model, profile.landscape),
  }];
  const encoders = visible.filter(isEncoder);
  const channels = visible.filter(isChannel);
  if (encoders.length) blocks.push({ label: 'Encoders', className: 'encoder-keys', slots: encoders, columns: 3 });
  if (channels.length) blocks.push({ label: 'Expansion channels', className: 'module-keys', slots: channels, columns: 4 });
  blocks[0].style = { gridTemplateColumns: `repeat(${blocks[0].columns}, 1fr)` };

  function onKeyDown(event: KeyboardEvent<HTMLButtonElement>, block: Block, slot: number) {
    const plain = !event.ctrlKey && !event.metaKey && !event.altKey;
    const target = plain ? arrowTarget(event.key, block.slots.indexOf(slot), block.slots.length, block.columns) : null;
    if (target !== null) {
      event.preventDefault();
      const next = block.slots[target];
      setFocusSlot(next);
      buttons.current.get(next)?.focus();
    } else if (plain && event.key.toLowerCase() === 'm' && !event.shiftKey) {
      event.preventDefault();
      if (!editable) return;
      setCarry(carry === slot || !keys.has(slot) ? null : slot);
    } else if (event.key === 'Escape' && carry !== null) {
      event.preventDefault();
      event.stopPropagation();
      setCarry(null);
    } else if ((event.ctrlKey || event.metaKey) && !event.altKey && event.key.toLowerCase() === 'z' && undo) {
      event.preventDefault();
      undoSwap();
    }
  }

  function undoSwap() {
    if (!undo || !editable) return;
    send({ name: 'move_key', source: undo.destination, destination: undo.source });
    setLastSwap(null);
  }

  function onClick(slot: number) {
    if (takeClick()) return;
    // Enter, Space and a click drop a carried key on this slot (G18); on its own slot they put it down.
    if (carry !== null) {
      if (carry === slot) {
        setCarry(null);
        select(slot);
      } else {
        move(carry, slot);
      }
      return;
    }
    select(slot);
  }

  function face(block: Block, slot: number, tabbable: boolean) {
    const key: KeyView | undefined = keys.get(slot);
    const nameless = !key?.name?.trim();
    const dim = profile.dim_unused && nameless;
    const background = dim ? undefined : key?.background ?? profile.bg_color;
    const selected = state.selected_key === slot;
    const narrow = block.className !== 'pad-keys';
    const target = drag?.destination === slot || (carry !== null && carry !== slot && focusSlot === slot);
    const description = key ? (nameless ? 'no name' : key.label.replace(/\n/g, ' ')) : 'empty';
    const classes = ['key-face', selected && 'selected', (drag?.source === slot || carry === slot) && 'dragged', target && 'drop-target']
      .filter(Boolean).join(' ');
    return (
      <li key={slot} className={classes} data-slot={slot}
        style={{ backgroundColor: background, color: dim ? undefined : key?.foreground }}>
        <button type="button" className="key-hit" aria-label={`${spoken(slot)}, ${description}`} aria-pressed={selected}
          aria-disabled={!editable || undefined} tabIndex={tabbable ? 0 : -1}
          ref={(element) => { if (element) buttons.current.set(slot, element); else buttons.current.delete(slot); }}
          onFocus={() => setFocusSlot(slot)}
          onPointerDown={(event) => start(slot, event)}
          onClick={() => onClick(slot)}
          onKeyDown={(event) => onKeyDown(event, block, slot)}>
          <span className="key-number">{caption(slot)}</span>
          {key ? <span className="key-label">{nameless ? '(no name)' : key.label}
            {nameless && !isEncoder(slot) && key.name_line2 && <small>{key.name_line2}</small>}
          </span> : <span className="empty-key" aria-hidden="true">+</span>}
          {target && <span className="move-mark" aria-hidden="true">{narrow ? 'move' : 'move\nhere'}</span>}
        </button>
      </li>
    );
  }

  /** The block's one Tab stop: the focused slot, else the selected key, else its first slot. */
  function tabStop(block: Block): number | undefined {
    for (const slot of [focusSlot, state.selected_key])
      if (slot !== null && block.slots.includes(slot)) return slot;
    return block.slots[0];
  }

  function list(block: Block) {
    const stop = tabStop(block);
    return (
      <ol className={block.className} aria-label={block.label} style={block.style}>
        {block.slots.map((slot) => face(block, slot, slot === stop))}
      </ol>
    );
  }

  const carried = carry !== null ? spoken(carry) : null;
  return (
    <div className="profile-grid" ref={grid}>
      <section>
        <div className="grid-heading">
          <h2>{profile.name}</h2>
          {/* Two states only: upright and a quarter turn left, the two config.txt can store (KY-16). */}
          <Button className="btn rotate" focusableWhenDisabled disabled={!editable} aria-pressed={profile.landscape}
            title="Turn the pad a quarter to the left" onClick={() => send({ name: 'set_landscape', value: !profile.landscape })}>
            <span aria-hidden="true">⟲</span> Rotate
          </Button>
        </div>
        <p className="grid-hint" aria-live="polite">
          {carried ? `Moving ${carried}: pick a slot and press Enter to swap, Esc to cancel.`
            : drag ? 'Drop on a slot to swap the two keys.'
            : state.selected_key === null ? 'Select a key. Click to edit, drag to rearrange (keyboard: arrows, Enter, M to move).'
            : 'Click to edit, drag to rearrange (keyboard: arrows, Enter, M to move).'}
          {undo && !carried && !drag && (
            <button type="button" className="btn ghost undo" disabled={!editable} onClick={undoSwap}>Undo swap</button>
          )}
        </p>
        {list(blocks[0])}
      </section>
      {blocks.length > 1 && (
        <div className="aux-keys">
          {encoders.length > 0 && (
            <section>
              <h3>Encoders</h3>
              {list(blocks[1])}
            </section>
          )}
          {channels.length > 0 && (
            <section>
              <div className="module-heading">
                <h3>Expansion module {state.expansion_page + 1}</h3>
                <Button className="btn" focusableWhenDisabled disabled={!editable} aria-label="Previous module"
                  onClick={() => send({ name: 'turn_page', direction: 'previous' })}>‹</Button>
                <Button className="btn" focusableWhenDisabled disabled={!editable} aria-label="Next module"
                  onClick={() => send({ name: 'turn_page', direction: 'next' })}>›</Button>
              </div>
              {list(blocks[blocks.length - 1])}
            </section>
          )}
        </div>
      )}
    </div>
  );
}
