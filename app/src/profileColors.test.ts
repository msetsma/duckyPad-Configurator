import { describe, expect, it } from 'vitest';
import type { KeyView, ProfileView } from './generated/core-protocol';
import { profileColors } from './profileColors';

const key = (slot: number, color: string | null): KeyView => ({
  slot, number: slot + 1, name: 'K', name_line2: null, label: 'K', foreground: 'white', background: color ?? '#355486',
  color, allow_abort: false, dont_repeat: false, has_press_script: false, has_release_script: false, problems: 0,
});

describe('profileColors (owner issue 12)', () => {
  it('lists the background, key-down and own key colours once each', () => {
    const profile: ProfileView = {
      name: 'Work', bg_color: '#355486', kd_color: null, dim_unused: true, landscape: false, upper_halfstep: false,
      lower_halfstep: false, keys: [key(0, '#ff0000'), key(1, null), key(2, '#FF0000'), key(3, '#00ff00')],
    };
    expect(profileColors(profile)).toEqual(['#355486', '#FF0000', '#00FF00']);
    expect(profileColors({ ...profile, kd_color: '#00ff00', keys: [] })).toEqual(['#355486', '#00FF00']);
  });
});
