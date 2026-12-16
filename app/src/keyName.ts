import type { KeyNameLimitKind, KeyView, State } from './generated/core-protocol';
import { isChannel, isEncoder } from './keyGrid';

/** The core cuts every name line here (`dp_constants.KEY_NAME_MAX_CHAR_PER_LINE`). */
export const KEY_NAME_MAX_CHARS = 7;

/** The letters the hint promises to fit on the OLED, by layout. */
export const KEY_NAME_HINT_LETTERS: Record<KeyNameLimitKind, number> = { portrait: 5, landscape: 4, dp20: 7 };

/**
 * The name a key made by typing into an empty slot's script gets (owner issue 13), to rename later: its number, short
 * enough for every layout's hint (4 letters in landscape).
 */
export function draftKeyName(slot: number): string {
  return `K${slot + 1}`;
}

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

/** A key name line that is longer than the layout's hint promises to fit on the OLED. */
export function nameTooLong(lines: readonly (string | null)[], limit: KeyNameLimitKind): boolean {
  return lines.some((line) => (line ?? '').length > KEY_NAME_HINT_LETTERS[limit]);
}

/** The keys of the shown profile whose names a turned pad may cut (owner issue 9), by slot; none when not turned. */
export function longNameKeys(state: Pick<State, 'key_name_limit' | 'profile'>): KeyView[] {
  if (state.key_name_limit !== 'landscape' || !state.profile) return [];
  return state.profile.keys
    .filter((key) => !isEncoder(key.slot) && !isChannel(key.slot) && nameTooLong([key.name, key.name_line2], 'landscape'))
    .sort((a, b) => a.slot - b.slot);
}

/**
 * The warning a turned pad shows when names no longer fit its OLED (owner issue 9): the first three keys by caption,
 * then how many more. Null when every name fits.
 */
export function landscapeNameWarning(captions: readonly string[]): string | null {
  if (captions.length === 0) return null;
  const shown = captions.slice(0, 3).join(', ');
  const more = captions.length > 3 ? ` and ${captions.length - 3} more` : '';
  const verb = captions.length === 1 ? 'has a name' : 'have names';
  return `Turned, the OLED fits ${KEY_NAME_HINT_LETTERS.landscape} letters a line: ${shown}${more} ${verb} that may be cut.`;
}
