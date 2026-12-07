import type { KeyNameLimitKind } from './generated/core-protocol';

/** The core cuts every name line here (`dp_constants.KEY_NAME_MAX_CHAR_PER_LINE`). */
export const KEY_NAME_MAX_CHARS = 7;

/** The letters the hint promises to fit on the OLED, by layout (`ui_key_config.KEY_NAME_LIMIT_*`). */
export const KEY_NAME_HINT_LETTERS: Record<KeyNameLimitKind, number> = { portrait: 5, landscape: 4, dp20: 7 };

/** As `ui_text._clean_key_line`: printable ASCII, single spaces, 7 characters, stripped. */
export function cleanKeyLine(line: string): string {
  let text = [...line].filter((c) => c >= ' ' && c <= '~').join('');
  while (text.includes('  ')) text = text.replaceAll('  ', ' ');
  return text.slice(0, KEY_NAME_MAX_CHARS).trim();
}

/** As `ui_text.clean_key_name_2lines`: the first two lines, each cleaned; a missing line 2 is ''. */
export function cleanKeyName(text: string): [string, string] {
  const lines = text.replaceAll('\r', '').split('\n');
  return [cleanKeyLine(lines[0]), cleanKeyLine(lines[1] ?? '')];
}
