// The user header's texts (slice 4.6, H2 to H8), shown in its editor tab (`shell/HeaderPane.tsx`).

export const HEADER_HINT = 'To include this header, add "USE_UH" to your script.';
export const STDLIB_INFO = 'duckyPad STDLIB contains many handy helper functions.\nTo include, add "USE_STDLIB" to your script.\nClick "StdLib Docs" to learn more. Updates checked daily.';

/** H2: the header is in use when one of its lines is not blank. */
export function headerInUse(header: string): boolean {
  return header.split('\n').some((line) => line.trim() !== '');
}
