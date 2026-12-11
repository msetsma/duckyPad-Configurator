import { describe, expect, it } from 'vitest';
import KEYWORDS from '../transport/fake-keywords.json';
import { offeredKinds, readAction, writeAction, type Action } from './actions';
import { recordKey } from './keyRecorder';
import SAMPLES from './samples.json';

// samples.json is shared with tests/compiler/test_action_builder_samples.py, which compiles each script.
const samples = SAMPLES as { action: Action; script: string }[];

describe('the shared samples', () => {
  it.each(samples)('writes $script', ({ action, script }) => {
    expect(writeAction(action, KEYWORDS)).toBe(script);
  });

  it.each(samples)('reads $script back into its form', ({ action, script }) => {
    expect(readAction(script, KEYWORDS)).toEqual(action);
    expect(readAction(`${script}\n`, KEYWORDS)).toEqual(action);
  });
});

describe('writeAction', () => {
  it.each<[string, Action]>([
    ['an empty shortcut', { kind: 'shortcut', mods: [], key: null }],
    ['a lone character, which a combo line cannot start with', { kind: 'shortcut', mods: [], key: 'a' }],
    ['no text', { kind: 'text', text: '  ', enter: false }],
    ['a second line of text', { kind: 'text', text: 'a\nb', enter: false }],
    ['a delay that is not a whole number', { kind: 'delay', ms: 1.5 }],
    ['an empty delay box', { kind: 'delay', ms: Number.NaN }],
    ['a delay past the 32 bits the compiler stores (B199)', { kind: 'delay', ms: 4294967296 }],
    ['a delay JavaScript writes in exponent form (B199)', { kind: 'delay', ms: 1e21 }],
    ['a mouse move past one report', { kind: 'mouse', mouse: { do: 'move', x: 128, y: 0 } }],
    ['a profile with no name', { kind: 'profile', to: { go: 'to', name: '' } }],
    ['no words on the screen', { kind: 'oled', text: '' }],
  ])('writes nothing for %s', (_, action) => {
    expect(writeAction(action, KEYWORDS)).toBeNull();
  });

  it('writes the modifiers in one order, whatever order they were picked in', () => {
    expect(writeAction({ kind: 'shortcut', mods: ['GUI', 'CTRL'], key: 'v' }, KEYWORDS)).toBe('CTRL GUI v');
  });
});

describe('readAction', () => {
  it.each([
    'CONTROL c', // a modifier the form does not write
    'SHIFT CTRL c', // another order
    'CTRL LMOUSE',
    'STRING a\nSTRING b',
    'DELAY 05',
    'DELAY 4294967297', // the compiler would wrap it to DELAY 1 (B199)
    'MOUSE_MOVE 200 0',
    'OLED_PRINT hi',
    'GOTO_PROFILE ',
    'REM hello',
    '',
  ])('leaves %j as raw text', (script) => {
    expect(readAction(script, KEYWORDS)).toBeNull();
  });
});

describe('offeredKinds', () => {
  it('offers every action the compiler has the names for', () => {
    expect(offeredKinds(KEYWORDS)).toEqual(['shortcut', 'text', 'media', 'mouse', 'delay', 'profile', 'oled']);
  });

  it('drops an action whose command the compiler does not know, or whose names it has none of', () => {
    const older = { ...KEYWORDS, functions: KEYWORDS.functions.filter((name) => name !== 'OLED_PRINT'), media_keys: [] };
    expect(offeredKinds(older)).toEqual(['shortcut', 'text', 'mouse', 'delay', 'profile']);
  });
});

describe('recordKey', () => {
  const press = (code: string, key: string, held: Partial<Record<'ctrlKey' | 'shiftKey' | 'altKey' | 'metaKey', boolean>> = {}) =>
    recordKey({ code, key, ctrlKey: false, shiftKey: false, altKey: false, metaKey: false, ...held }, KEYWORDS);

  it('names a key and the modifiers held with it', () => {
    expect(press('Escape', 'Escape', { ctrlKey: true, shiftKey: true })).toEqual({ mods: ['CTRL', 'SHIFT'], key: 'ESC' });
    expect(press('F13', 'F13')).toEqual({ mods: [], key: 'F13' });
    expect(press('Numpad7', '7')).toEqual({ mods: [], key: 'KP_7' });
    expect(press('ArrowLeft', 'ArrowLeft', { metaKey: true })).toEqual({ mods: ['GUI'], key: 'LEFT' });
  });

  it('takes a digit or sign from the key, not the character Shift makes of it', () => {
    expect(press('Digit1', '!', { shiftKey: true })).toEqual({ mods: ['SHIFT'], key: '1' });
    expect(press('Slash', '?', { shiftKey: true })).toEqual({ mods: ['SHIFT'], key: '/' });
  });

  it('takes a letter from the layout, so Ctrl C is c on any layout', () => {
    expect(press('KeyI', 'c', { ctrlKey: true })).toEqual({ mods: ['CTRL'], key: 'c' });
    expect(press('KeyA', 'A', { shiftKey: true })).toEqual({ mods: ['SHIFT'], key: 'a' });
    expect(press('KeyA', 'å', { altKey: true })).toEqual({ mods: ['ALT'], key: 'a' });
  });

  it('records nothing for a modifier alone or a key with no duckyScript name', () => {
    expect(press('ControlLeft', 'Control', { ctrlKey: true })).toBeNull();
    expect(press('AudioVolumeUp', 'AudioVolumeUp')).toBeNull();
  });
});
