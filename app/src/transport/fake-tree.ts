// The profile folder the fake core loads: the two sample profiles, or as many profiles as a test asks for
// (F18 R6: a 30-profile list), with varied colours, key counts, release scripts and a few scripts that fail.
import type { KeyView, ProfileView } from '../generated/core-protocol';

/**
 * A loaded tree: its profiles and the scripts they hold, keyed `profile name:slot:tab`. `uncompiled`: the folder
 * holds no compiled key files, so the first Save writes into every profile it keeps (a hand-made folder).
 */
export interface FakeTree {
  profiles: ProfileView[];
  scripts: Map<string, string>;
  uncompiled?: boolean;
  /** The profiles whose scripts use the user header: a header edit compiles them anew, so Save changes them. */
  headerUsers?: readonly string[];
}

const BLUE = '#355486';

function key(slot: number, label: string, background: string, has_release_script = false): KeyView {
  return {
    slot, number: slot + 1, name: label, name_line2: null, label, foreground: 'white', background,
    color: null, allow_abort: false, dont_repeat: false, has_press_script: true, has_release_script, problems: 0,
  };
}

function profile(name: string, bg_color: string, keys: KeyView[]): ProfileView {
  return { name, bg_color, kd_color: null, dim_unused: true, landscape: false, upper_halfstep: false, lower_halfstep: false, keys };
}

const SAMPLE_PROFILES: readonly ProfileView[] = [
  profile('Shortcuts', BLUE, [key(0, 'Copy', BLUE)]),
  profile('Media', BLUE, [key(0, 'Play', BLUE)]),
];

const NAMES = [
  'Photoshop', 'Zoom', 'Discord', 'VS Code', 'Excel', 'OBS', 'Blender', 'Figma', 'Premiere', 'Spotify', 'Chrome', 'Terminal',
  'Outlook', 'Teams', 'Lightroom', 'Ableton', 'Fusion 360', 'KiCad', 'Minecraft', 'Elden Ring', 'Streaming', 'Macros',
  'Numpad', 'Emoji', 'Window Mgmt', 'Git', 'Slack', 'Notion',
];
const COLOURS = ['#355486', '#2d7d46', '#a83c32', '#7a4fb0', '#c2851b', '#1f7a8c', '#5b6270', '#b0457d'];
const LABELS = ['Copy', 'Paste', 'Undo', 'Redo', 'Save', 'Find', 'Zoom+', 'Zoom-', 'Mute', 'Cam', 'Next', 'Prev', 'Play', 'Lock'];

// tests/fixtures/profile/trees/dp20_typical in memory: its 2020 keys 1 to 15 in the Pro slots they map to (`key_layout`).
const DP20_SLOTS = [0, 1, 2, 4, 5, 6, 8, 9, 10, 12, 13, 14, 16, 17, 18];
const DP20_TYPICAL: FakeTree = {
  profiles: [
    profile('Default', BLUE, DP20_SLOTS.map((slot, index) => key(slot, `K${index + 1}`, BLUE, index === 14))),
    profile('Photoshop', BLUE, [key(0, 'Undo', BLUE), key(18, 'Redo', BLUE)]),
  ],
  scripts: new Map(),
  uncompiled: true,
};

/**
 * The profiles of a fixture tree the contract recordings load (`contract/*.json` opens `/contract/<tree>`), or null.
 * Keep the press scripts consistent with the key flags so pasting a key onto itself leaves the folder clean.
 */
export function contractTree(root: string): FakeTree | null {
  if (root.endsWith('/contract/dp20_typical')) return DP20_TYPICAL;
  if (!root.endsWith('/contract/pro_typical')) return null;
  return {
    profiles: [
      profile('Coding', BLUE, [key(0, 'Copy', BLUE)]),
      profile('Media', BLUE, [key(0, 'Play', BLUE)]),
      profile('Gaming', BLUE, []),
    ],
    scripts: new Map([['Coding:0:press', 'CONTROL c'], ['Media:0:press', 'MK_PP']]),
    uncompiled: true,
    headerUsers: ['Coding'],
  };
}

/** The sample profiles, then generated ones up to `count`; every fifth generated profile holds a script that fails. */
export function fakeTree(count = SAMPLE_PROFILES.length): FakeTree {
  const profiles = [...SAMPLE_PROFILES];
  const scripts = new Map<string, string>();
  for (let i = 0; profiles.length < count; i++) {
    const name = NAMES[i % NAMES.length] + (i < NAMES.length ? '' : ` ${Math.floor(i / NAMES.length) + 1}`);
    const colour = COLOURS[i % COLOURS.length];
    const keys = Array.from({ length: 3 + (i * 7) % 15 }, (_, slot) => key(slot, LABELS[slot % LABELS.length], colour, slot % 4 === 1));
    for (const k of keys) {
      scripts.set(`${name}:${k.slot}:press`, `STRING ${k.label}`);
      if (k.has_release_script) scripts.set(`${name}:${k.slot}:release`, 'ENTER');
    }
    if (i % 5 === 2) scripts.set(`${name}:0:press`, 'STRING ok\nTYPO_COMMAND');
    if (i % 10 === 7) scripts.set(`${name}:1:release`, 'NOT_A_COMMAND');
    profiles.push(profile(name, colour, keys));
  }
  return { profiles, scripts };
}
