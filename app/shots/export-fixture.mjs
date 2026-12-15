// F24 D3: dump the fake backend's profile folder to the prototype page, so the prototypes show the data the app
// shows. Output: docs/ui-redesign/f24/proto/fixture.js (a script that sets `window.FIXTURE`, so the page opens
// from disk with no server).
//
//   node shots/export-fixture.mjs
//
// The 30-profile tree is `fakeTree(30)`, the one the task script loads for J10 and J11. The fake tree has no knob
// actions, no 30-line script and no snippets; the extras below add them, as the task script's setups do, and mark
// them in `extras` so a reader can tell the two apart.
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { fakeTree } from '../src/transport/fake-tree.ts';

const app = join(dirname(fileURLToPath(import.meta.url)), '..');
const out = join(app, '..', 'docs', 'ui-redesign', 'f24', 'proto', 'fixture.js');
const PROFILES = 30;

// Knob slots: 20 to 22 are the upper knob (turn right, turn left, push), 23 to 25 the lower one (keyGrid.ts).
const KNOBS = {
  Spotify: { 20: ['Vol +', 'MK_VOLUP'], 21: ['Vol -', 'MK_VOLDOWN'], 22: ['Mute', 'MK_MUTE'], 23: ['Next', 'MK_NEXT'], 24: ['Prev', 'MK_PREV'], 25: ['Play', 'MK_PP'] },
  Premiere: { 20: ['Frame +', 'RIGHT'], 21: ['Frame -', 'LEFT'], 22: ['Play', 'SPACE'], 23: ['Zoom +', 'CTRL ='], 24: ['Zoom -', 'CTRL -'] },
  Discord: { 20: ['Vol +', 'MK_VOLUP'], 21: ['Vol -', 'MK_VOLDOWN'], 22: ['Deafen', 'CTRL SHIFT d'] },
  Shortcuts: { 20: ['Scroll', 'MOUSE_WHEEL 3'], 21: ['Scroll', 'MOUSE_WHEEL -3'] },
};

/** J4's script: 30 lines on Shortcuts key 1, as `tasks.spec.ts` types it. */
const LONG_SCRIPT = ['STRING line 1', ...Array.from({ length: 29 }, (_, i) => `STRING line ${i + 2}`)].join('\n');

const SNIPPETS = [
  { name: 'Copy', script: 'CTRL c' },
  { name: 'Paste plain', script: 'CTRL SHIFT v' },
  { name: 'Lock screen', script: 'GUI l' },
  { name: 'Say hello', script: 'OLED_CLEAR\nOLED_PRINT Hello\nOLED_UPDATE' },
];

function knobKeys(name, background) {
  return Object.entries(KNOBS[name] ?? {}).map(([slot, [label]]) => ({
    slot: Number(slot), name: label, label, background, has_press_script: true, has_release_script: false,
  }));
}

// The keys those header scripts sit on: [profile, slot, name].
const HEADER_KEYS = [['Shortcuts', 1, 'Notepad'], ['Shortcuts', 2, 'Sign off'], ['VS Code', 4, 'Launch'], ['Photoshop', 3, 'Thanks']];

const HEADER = [
  'REM Shared code: a key gets it with a USE_UH line.',
  'DEFINE $GREETING Hello there',
  'DEFINE $SIGNATURE Best regards',
  'DEFINE $LAUNCH_WAIT 400',
  '',
  'FUN OPEN_APP()',
  '  GUI r',
  '  DELAY $LAUNCH_WAIT',
  'END_FUN',
  '',
  'FUN SIGN_OFF()',
  '  ENTER',
  '  STRINGLN $SIGNATURE',
  'END_FUN',
  '',
  'FUN MUTE_ALL()',
  '  MK_MUTE',
  'END_FUN',
].join('\n');

function main() {
  const tree = fakeTree(PROFILES);
  const scripts = Object.fromEntries(tree.scripts);
  scripts['Shortcuts:0:press'] = LONG_SCRIPT;
  scripts['Media:0:press'] = 'MK_PP';
  // Keys that use the user header (HEADER below): two with USE_UH, and one that calls a header function without
  // it, for the "Add USE_UH" fix.
  scripts['Shortcuts:1:press'] = 'USE_UH\nOPEN_APP()\nSTRING notepad\nENTER';
  scripts['Shortcuts:2:press'] = 'USE_UH\nSTRING $GREETING\nSIGN_OFF()';
  scripts['VS Code:4:press'] = 'USE_UH\nOPEN_APP()\nSTRING code\nENTER';
  scripts['Photoshop:3:press'] = 'STRING Thanks!\nSIGN_OFF()';
  for (const [name, knobs] of Object.entries(KNOBS))
    for (const [slot, [, script]] of Object.entries(knobs)) scripts[`${name}:${slot}:press`] = script;
  const profiles = tree.profiles.map((p) => ({
    name: p.name, bg_color: p.bg_color, dim_unused: p.dim_unused, landscape: p.landscape,
    keys: [...p.keys.map(({ slot, name, label, background, has_press_script, has_release_script }) =>
      ({ slot, name, label, background, has_press_script, has_release_script })), ...knobKeys(p.name, p.bg_color)],
  }));
  for (const [name, slot, label] of HEADER_KEYS) {
    const p = profiles.find((q) => q.name === name);
    const key = { slot, name: label, label, background: p.bg_color, has_press_script: true, has_release_script: false };
    p.keys = [...p.keys.filter((k) => k.slot !== slot), key].sort((a, b) => a.slot - b.slot);
  }
  const keywords = JSON.parse(readFileSync(join(app, 'src', 'transport', 'fake-keywords.json'), 'utf8'));
  const fixture = {
    source: `fakeTree(${PROFILES}) from app/src/transport/fake-tree.ts`,
    extras: ['knob actions on Spotify, Premiere, Discord and Shortcuts', 'a 30-line script on Shortcuts key 1', 'four snippets', 'a user header with three functions and four keys that call it'],
    profiles, scripts, snippets: SNIPPETS,
    keywords: ['MK_PLAY', 'USE_UH', 'USE_STDLIB', ...Object.entries(keywords).filter(([k]) => k !== 'combo_chars').flatMap(([, v]) => v)],
    header: HEADER,
  };
  mkdirSync(dirname(out), { recursive: true });
  writeFileSync(out, `// Written by app/shots/export-fixture.mjs. Do not edit.\nwindow.FIXTURE = ${JSON.stringify(fixture, null, 1)};\n`);
  process.stdout.write(`${out}: ${profiles.length} profiles, ${Object.keys(scripts).length} scripts\n`);
}

main();
