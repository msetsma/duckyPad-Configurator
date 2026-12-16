// The key grid's rules that need no React: screen order, captions and arrow-key moves (slice 4.4).
import type { DeviceModel, KeyView } from './generated/core-protocol';

/** Mechanical switches are slots 0 to 19, 4 columns by 5 rows, row-major. */
export const GRID_COLUMNS = 4;
export const GRID_ROWS = 5;
export const ENCODER_SLOTS = { first: 20, end: 26 } as const;
export const EXPANSION_FIRST = 36;

export function isSwitch(slot: number): boolean {
  return slot < ENCODER_SLOTS.first;
}

export function isEncoder(slot: number): boolean {
  return slot >= ENCODER_SLOTS.first && slot < ENCODER_SLOTS.end;
}

export function isChannel(slot: number): boolean {
  return slot >= EXPANSION_FIRST;
}

/**
 * The switch slots in screen order (row by row). Landscape turns the pad a quarter to the left:
 * portrait column c becomes row 3 - c, portrait row r becomes column r.
 */
export function switchOrder(visible: readonly number[], landscape: boolean): number[] {
  const switches = visible.filter(isSwitch);
  if (!landscape) return switches;
  return [...switches].sort((a, b) => (b % GRID_COLUMNS - a % GRID_COLUMNS) || (a - b));
}

/**
 * A switch's place on the upright pad, 1-based for CSS grid lines. The drawn pad keeps these places and turns
 * as a whole for landscape, so the screen order of `switchOrder` and the drawing agree.
 */
export function portraitCell(slot: number): { row: number; column: number } {
  return { row: Math.floor(slot / GRID_COLUMNS) + 1, column: slot % GRID_COLUMNS + 1 };
}

/** Columns of the switch grid on screen: 5 rotated, else 3 on a 2020 and 4 on a Pro. */
export function switchColumns(model: DeviceModel, landscape: boolean): number {
  if (landscape) return GRID_ROWS;
  return model === 'dp20' ? 3 : GRID_COLUMNS;
}

/** A switch's caption: its file number on the target (KY-24), or the Pro number for a key-less slot. */
export function switchCaption(slot: number, model: DeviceModel, key: KeyView | undefined): string {
  if (key?.number != null) return `Key ${key.number}`;
  const columns = model === 'dp20' ? 3 : GRID_COLUMNS;
  return `Key ${Math.floor(slot / GRID_COLUMNS) * columns + slot % GRID_COLUMNS + 1}`;
}

/** The knob of an encoder slot: 1 is the upper knob (RE1), 2 the lower one. */
export function encoderKnob(slot: number): 1 | 2 {
  return slot - ENCODER_SLOTS.first < 3 ? 1 : 2;
}

/** The rotary encoder captions, in words (owner issue 7): knob 1 is the upper knob; turn right, turn left, push. */
export function encoderCaption(slot: number): string {
  return `Knob ${encoderKnob(slot)} ${['↻ right', '↺ left', '↓ push'][(slot - ENCODER_SLOTS.first) % 3]}`;
}

/** What an encoder slot does, as a knob card's row says it (owner round 2, item 30), with its icon. */
export function encoderAction(slot: number): { verb: string; icon: 'turn_right' | 'turn_left' | 'push' } {
  return ([
    { verb: 'Turn right', icon: 'turn_right' }, { verb: 'Turn left', icon: 'turn_left' }, { verb: 'Push', icon: 'push' },
  ] as const)[(slot - ENCODER_SLOTS.first) % 3];
}

/** The tooltip of an encoder slot: which knob it is on the pad and what the action does. */
export function encoderTitle(slot: number): string {
  const knob = encoderKnob(slot) === 1 ? 'Upper knob' : 'Lower knob';
  return `${knob}: ${['turn it right (clockwise)', 'turn it left (anticlockwise)', 'push it down'][(slot - ENCODER_SLOTS.first) % 3]}`;
}

/** The spoken form of `encoderCaption`. */
export function encoderName(slot: number): string {
  return `Encoder ${encoderKnob(slot)} ${['turn right', 'turn left', 'push'][(slot - ENCODER_SLOTS.first) % 3]}`;
}

/** `CH1` to `CH8` on every module page. */
export function channelCaption(slot: number): string {
  return `CH${(slot - EXPANSION_FIRST) % 8 + 1}`;
}

/** The module page that shows a channel slot (`State.expansion_page`), 0 for module 1. */
export function channelPage(slot: number): number {
  return Math.floor((slot - EXPANSION_FIRST) / 8);
}

/** A slot's spoken name on any module page: a key by its number, a knob action, a channel with its module. */
export function slotName(slot: number, model: DeviceModel, key: KeyView | undefined): string {
  if (isEncoder(slot)) return encoderName(slot);
  if (isChannel(slot)) return `Module ${channelPage(slot) + 1} ${channelCaption(slot)}`;
  return switchCaption(slot, model, key);
}

const STEPS: Readonly<Record<string, readonly [number, number]>> = {
  ArrowLeft: [0, -1], ArrowRight: [0, 1], ArrowUp: [-1, 0], ArrowDown: [1, 0],
};

/**
 * The index an arrow key moves to in a block of `count` cells laid out `columns` wide, or null
 * for another key or a move off the block's edge (the focus then stays, as at a grid's edge).
 */
export function arrowTarget(key: string, index: number, count: number, columns: number): number | null {
  const step = STEPS[key];
  if (!step) return null;
  const row = Math.floor(index / columns) + step[0];
  const column = index % columns + step[1];
  if (column < 0 || column >= columns || row < 0) return null;
  const next = row * columns + column;
  return next < count ? next : null;
}
