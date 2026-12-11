// F19: the keyboard shortcut form's key recorder. A pressed key becomes the duckyScript name the compiler knows for it
// (`Keywords`); a key it has no name for records nothing. Names come from the physical key (`code`), so a held Shift
// or Alt does not turn `1` into `!`; a letter comes from the layout (`key`), so Ctrl C on AZERTY or Dvorak is `c`.
import type { Keywords } from '../generated/core-protocol';

/** Keys whose `code` has a duckyScript name (dsvm_common.ds_hid_keyname_dict). F1 to F24 are read from the code. */
const NAMED: Record<string, string> = {
  Enter: 'ENTER', Escape: 'ESC', Backspace: 'BACKSPACE', Tab: 'TAB', Space: 'SPACE', Delete: 'DELETE', Insert: 'INSERT',
  Home: 'HOME', End: 'END', PageUp: 'PAGEUP', PageDown: 'PAGEDOWN', ArrowUp: 'UP', ArrowDown: 'DOWN', ArrowLeft: 'LEFT',
  ArrowRight: 'RIGHT', CapsLock: 'CAPSLOCK', PrintScreen: 'PRINTSCREEN', ScrollLock: 'SCROLLLOCK', Pause: 'PAUSE',
  NumLock: 'NUMLOCK', ContextMenu: 'MENU', NumpadAdd: 'KP_PLUS', NumpadSubtract: 'KP_MINUS', NumpadMultiply: 'KP_ASTERISK',
  NumpadDivide: 'KP_SLASH', NumpadDecimal: 'KP_DOT', NumpadEnter: 'KP_ENTER', NumpadEqual: 'KP_EQUAL',
};

/** The unshifted character of each key that types one on a US layout. */
const CHARS: Record<string, string> = {
  Minus: '-', Equal: '=', BracketLeft: '[', BracketRight: ']', Backslash: '\\', Semicolon: ';', Quote: "'",
  Comma: ',', Period: '.', Slash: '/', Backquote: '`',
};

/** The modifier each held-key flag stands for, in the shortcut form's order (`MODIFIERS`). */
const HELD = [['ctrlKey', 'CTRL'], ['shiftKey', 'SHIFT'], ['altKey', 'ALT'], ['metaKey', 'GUI']] as const;

const MODIFIER_KEYS = new Set(['Control', 'Shift', 'Alt', 'Meta', 'OS', 'AltGraph']);

/** A modifier pressed by itself (`KeyboardEvent.key`): the recorder waits for the key held with it. */
export const isModifier = (key: string) => MODIFIER_KEYS.has(key);

export interface RecordedKey {
  mods: string[];
  key: string;
}

type KeyPress = Pick<KeyboardEvent, 'code' | 'key' | 'ctrlKey' | 'shiftKey' | 'altKey' | 'metaKey'>;

function nameOf(code: string): string | undefined {
  if (code in NAMED) return NAMED[code];
  if (/^F\d{1,2}$/.test(code)) return code;
  const numpad = /^Numpad(\d)$/.exec(code);
  if (numpad) return `KP_${numpad[1]}`;
  const digit = /^Digit(\d)$/.exec(code);
  if (digit) return digit[1];
  return CHARS[code];
}

/** The pressed key and the modifiers held with it, or null: a modifier alone, or a key with no duckyScript name. */
export function recordKey(press: KeyPress, keywords: Keywords): RecordedKey | null {
  if (isModifier(press.key)) return null;
  const letter = /^[a-z]$/i.test(press.key) && !press.altKey ? press.key.toLowerCase() : undefined;
  const fromCode = /^Key[A-Z]$/.test(press.code) ? press.code.slice(3).toLowerCase() : nameOf(press.code);
  const key = letter ?? fromCode;
  if (key === undefined || !(keywords.keys.includes(key) || keywords.combo_chars.includes(key))) return null;
  const mods = HELD.filter(([flag, name]) => press[flag] && keywords.modifiers.includes(name)).map(([, name]) => name);
  return { mods, key };
}
