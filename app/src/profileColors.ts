import type { ProfileView } from './generated/core-protocol';

/**
 * The colours a profile already uses (owner issue 12), for the picker's swatches: its background, its key-down colour
 * and every key's own colour, upper case, each once, in that order.
 */
export function profileColors(profile: ProfileView): string[] {
  const colors = [profile.bg_color, profile.kd_color, ...profile.keys.map((key) => key.color)];
  return [...new Set(colors.filter((color): color is string => !!color).map((color) => color.toUpperCase()))];
}
