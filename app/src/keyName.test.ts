import { describe, expect, it } from 'vitest';
import { landscapeNameWarning, nameTooLong } from './keyName';

describe('the turned-pad name warning (owner issue 9)', () => {
  it('judges each line against the layout hint', () => {
    expect(nameTooLong(['Copy', null], 'landscape')).toBe(false);
    expect(nameTooLong(['Copy', 'Paste'], 'landscape')).toBe(true);
    expect(nameTooLong(['Paste', null], 'portrait')).toBe(false);
  });

  it('names three keys, then counts the rest', () => {
    expect(landscapeNameWarning([])).toBeNull();
    expect(landscapeNameWarning(['A', 'B', 'C', 'D', 'E']))
      .toBe('Turned, the OLED fits 4 letters a line: A, B, C and 2 more have names that may be cut.');
  });
});
