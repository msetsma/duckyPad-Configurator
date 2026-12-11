// F19: the action builder's forms as data. Each action is a value the form edits; `writeAction` turns it into the
// duckyScript lines it stands for, and `readAction` turns a script back into an action only when writing that action
// gives the same script again, so any other script stays raw text. The core's check (`check_script`) judges every
// line the builder writes, and the names come from the compiler (`HelloReply.keywords`), never from a list here.
import type { Keywords } from '../generated/core-protocol';

export type ActionKind = 'shortcut' | 'text' | 'media' | 'mouse' | 'delay' | 'profile' | 'oled';

export type MouseAction =
  | { do: 'click'; button: string }
  | { do: 'move'; x: number; y: number }
  | { do: 'scroll'; lines: number };

export type ProfileTarget = { go: 'next' } | { go: 'prev' } | { go: 'to'; name: string };

export type Action =
  | { kind: 'shortcut'; mods: readonly string[]; key: string | null }
  | { kind: 'text'; text: string; enter: boolean }
  | { kind: 'media'; key: string }
  | { kind: 'mouse'; mouse: MouseAction }
  | { kind: 'delay'; ms: number }
  | { kind: 'profile'; to: ProfileTarget }
  | { kind: 'oled'; text: string };

/** The modifiers the shortcut form offers, in the order it writes them. */
export const MODIFIERS = [
  { name: 'CTRL', label: 'Ctrl' },
  { name: 'SHIFT', label: 'Shift' },
  { name: 'ALT', label: 'Alt' },
  { name: 'GUI', label: 'Win / Cmd' },
] as const;

/** A mouse move or scroll is one HID report: -127 to 127. */
export const MOUSE_RANGE = 127;

/** The compiler keeps a constant in 32 bits (`make_instruction_pushc`): a longer delay wraps (B199). */
export const DELAY_MAX = 0xffffffff;

/** What each kind is called, the five-letter name a new key gets from it, and the words its lines start with. */
export const ACTIONS: Record<ActionKind, { label: string; short: string; sub: string; words: readonly string[] }> = {
  shortcut: { label: 'Keyboard shortcut', short: 'Keys', sub: 'Hold keys, then press one', words: [] },
  text: { label: 'Type text', short: 'Text', sub: 'Types the words you enter', words: ['STRING', 'STRINGLN'] },
  media: { label: 'Media key', short: 'Media', sub: 'Volume, play and pause, skip', words: [] },
  mouse: { label: 'Mouse', short: 'Mouse', sub: 'Click, move or scroll', words: ['MOUSE_MOVE', 'MOUSE_WHEEL'] },
  delay: { label: 'Delay', short: 'Wait', sub: 'Wait between steps', words: ['DELAY'] },
  profile: { label: 'Switch profile', short: 'Go to', sub: 'Jump to another profile', words: ['GOTO_PROFILE', 'NEXT_PROFILE', 'PREV_PROFILE'] },
  oled: { label: 'OLED text', short: 'OLED', sub: 'Show words on the screen', words: ['OLED_CLEAR', 'OLED_PRINT', 'OLED_UPDATE'] },
};

export const ACTION_KINDS = Object.keys(ACTIONS) as ActionKind[];

/** The names a key combo line takes as its key: named keys and single characters. */
function comboKeys(keywords: Keywords): Set<string> {
  return new Set([...keywords.keys, ...keywords.combo_chars]);
}

/** The kinds whose every word the compiler knows; the media and mouse forms also need its media keys and buttons. */
export function offeredKinds(keywords: Keywords): ActionKind[] {
  const known = new Set([...keywords.commands, ...keywords.functions]);
  const lists: Partial<Record<ActionKind, readonly string[]>> = { media: keywords.media_keys, mouse: keywords.mouse_buttons };
  return ACTION_KINDS.filter((kind) => ACTIONS[kind].words.every((word) => known.has(word)) && (lists[kind] ?? ['']).length > 0);
}

/** The action a picked tile starts from. */
export function startAction(kind: ActionKind, keywords: Keywords, otherProfiles: readonly string[]): Action {
  switch (kind) {
    case 'shortcut': return { kind, mods: [], key: null };
    case 'text': return { kind, text: '', enter: false };
    case 'media': return { kind, key: keywords.media_keys.includes('MK_VOLUP') ? 'MK_VOLUP' : keywords.media_keys[0] };
    case 'mouse': return { kind, mouse: { do: 'click', button: keywords.mouse_buttons.includes('LMOUSE') ? 'LMOUSE' : keywords.mouse_buttons[0] } };
    case 'delay': return { kind, ms: 100 };
    case 'profile': return { kind, to: otherProfiles.length ? { go: 'to', name: otherProfiles[0] } : { go: 'next' } };
    case 'oled': return { kind, text: '' };
  }
}

const inRange = (n: number) => Number.isInteger(n) && Math.abs(n) <= MOUSE_RANGE;

/** The duckyScript lines of `action`, or null while its form is not filled in. */
export function writeAction(action: Action, keywords: Keywords): string | null {
  switch (action.kind) {
    case 'shortcut': {
      const { mods, key } = action;
      // A combo line starts with a key name: a lone character needs a modifier before it.
      if (key === null ? mods.length === 0 : mods.length === 0 && keywords.combo_chars.includes(key)) return null;
      const ordered = MODIFIERS.map((m) => m.name).filter((name) => mods.includes(name));
      return [...ordered, ...(key === null ? [] : [key])].join(' ');
    }
    case 'text':
      return action.text.trim() === '' || /[\r\n]/.test(action.text) ? null : `${action.enter ? 'STRINGLN' : 'STRING'} ${action.text}`;
    case 'media':
      return action.key;
    case 'mouse': {
      const { mouse } = action;
      if (mouse.do === 'click') return mouse.button;
      if (mouse.do === 'move') return inRange(mouse.x) && inRange(mouse.y) ? `MOUSE_MOVE ${mouse.x} ${mouse.y}` : null;
      return inRange(mouse.lines) ? `MOUSE_WHEEL ${mouse.lines}` : null;
    }
    case 'delay':
      return Number.isInteger(action.ms) && action.ms >= 0 && action.ms <= DELAY_MAX ? `DELAY ${action.ms}` : null;
    case 'profile': {
      const { to } = action;
      if (to.go === 'next') return 'NEXT_PROFILE';
      if (to.go === 'prev') return 'PREV_PROFILE';
      return to.name.trim() === '' ? null : `GOTO_PROFILE ${to.name}`;
    }
    case 'oled':
      return action.text.trim() === '' || /[\r\n]/.test(action.text) ? null : `OLED_CLEAR\nOLED_PRINT ${action.text}\nOLED_UPDATE`;
  }
}

type Reader = (script: string, keywords: Keywords) => Action | null;

/** One reader per kind: each takes only the shape its kind writes. `readAction` checks the rest by writing it back. */
const READERS: readonly Reader[] = [
  (s) => {
    const typed = /^(STRINGLN|STRING) (.+)$/.exec(s);
    return typed ? { kind: 'text', text: typed[2], enter: typed[1] === 'STRINGLN' } : null;
  },
  (s, k) => (k.media_keys.includes(s) ? { kind: 'media', key: s } : null),
  (s, k) => (k.mouse_buttons.includes(s) ? { kind: 'mouse', mouse: { do: 'click', button: s } } : null),
  (s) => {
    const move = /^MOUSE_MOVE (-?\d+) (-?\d+)$/.exec(s);
    return move ? { kind: 'mouse', mouse: { do: 'move', x: Number(move[1]), y: Number(move[2]) } } : null;
  },
  (s) => {
    const wheel = /^MOUSE_WHEEL (-?\d+)$/.exec(s);
    return wheel ? { kind: 'mouse', mouse: { do: 'scroll', lines: Number(wheel[1]) } } : null;
  },
  (s) => {
    const delay = /^DELAY (\d+)$/.exec(s);
    return delay ? { kind: 'delay', ms: Number(delay[1]) } : null;
  },
  (s) => {
    if (s === 'NEXT_PROFILE') return { kind: 'profile', to: { go: 'next' } };
    if (s === 'PREV_PROFILE') return { kind: 'profile', to: { go: 'prev' } };
    return s.startsWith('GOTO_PROFILE ') ? { kind: 'profile', to: { go: 'to', name: s.slice('GOTO_PROFILE '.length) } } : null;
  },
  (s) => {
    const oled = /^OLED_CLEAR\nOLED_PRINT (.+)\nOLED_UPDATE$/.exec(s);
    return oled ? { kind: 'oled', text: oled[1] } : null;
  },
  (s, k) => {
    const words = s.split(' ');
    const key = words.at(-1) ?? '';
    const mods = MODIFIERS.map((m) => m.name);
    if (mods.includes(key as (typeof mods)[number])) return { kind: 'shortcut', mods: words, key: null };
    return comboKeys(k).has(key) ? { kind: 'shortcut', mods: words.slice(0, -1), key } : null;
  },
];

/**
 * The action `script` is exactly the lines of, or null: then the script opens as raw text. A script with a last line
 * break reads as the same script without it, the form the core keeps a script in.
 */
export function readAction(script: string, keywords: Keywords): Action | null {
  const text = script.replace(/\n$/, '');
  for (const read of READERS) {
    const action = read(text, keywords);
    if (action && writeAction(action, keywords) === text) return action;
  }
  return null;
}
