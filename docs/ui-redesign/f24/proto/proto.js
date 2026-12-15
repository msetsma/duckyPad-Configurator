// F24 D3 layout prototype. Throwaway: plain script, no build, opens from disk. Data: fixture.js (export-fixture.mjs).
// The owner's pick at gate 1 (2026-12-15): the Pad navigator, a profile list over the drawn pad beside the editor
// (Input Remapper, ZMK keymap-editor), with a code editor's tabs and split editor groups (VS Code). Direction A
// (the script is the screen) with direction D (Device and Settings are separate rooms), and F8's Save and Deploy in
// the status bar. Every pane resizes by its splitter.
'use strict';

const F = window.FIXTURE;
const KNOWN = new Set(F.keywords);
const KNOB_FIRST = 20;
const KNOB_END = 26;
const SWITCHES = 20;
const MAX_GROUPS = 3;
const MAX_TABS = 12;
const COPY_NAME = 'duckyPad Pro (1A2B3C4D)';
const SIZES_KEY = 'f24sizes';
const DEFAULT_SIZES = { nav: 420, list: 260, problems: 180, groups: [1] };

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const clone = (v) => JSON.parse(JSON.stringify(v));

// ---------- state ----------
// An editor tab is { p: profile name, slot, side: 'press' | 'release', preview } or { header: true, preview }.
// A group is { tabs, active }. The focused group's active tab is "the open key": the pad marks it.

function snapshot(st) {
  return { profiles: clone(st.profiles), scripts: { ...st.scripts }, header: st.header };
}

function loadSizes() {
  try { return { ...DEFAULT_SIZES, ...JSON.parse(localStorage.getItem(SIZES_KEY) ?? '{}') }; } catch { return { ...DEFAULT_SIZES }; }
}

function fresh() {
  const st = {
    room: 'edit', profiles: clone(F.profiles), scripts: { ...F.scripts }, header: F.header,
    sel: 0, groups: [{ tabs: [], active: -1 }], focus: 0, filter: '', padMode: 'real', connected: false,
    problemsOpen: true, sizes: loadSizes(), overlay: null, menu: null, toast: null, cursor: null,
  };
  st.sizes = { ...st.sizes, groups: [1] };
  st.saved = snapshot(st);
  st.deployed = snapshot(st);
  return st;
}

let S = fresh();

const prof = () => S.profiles[S.sel];
const byName = (name) => S.profiles.find((p) => p.name === name);
const keyAt = (p, slot) => p.keys.find((k) => k.slot === slot);
const isKnob = (slot) => slot >= KNOB_FIRST && slot < KNOB_END;
const scriptOf = (name, slot, side) => S.scripts[`${name}:${slot}:${side}`] ?? '';
const knobOf = (slot) => (slot - KNOB_FIRST < 3 ? 1 : 2);
const knobGlyph = (slot) => ['↻', '↺', '●'][(slot - KNOB_FIRST) % 3];
const KNOB_ACTIONS = ['turn right', 'turn left', 'push'];
const tabOf = (g) => S.groups[g]?.tabs[S.groups[g].active] ?? null;
const current = () => tabOf(S.focus);
const sameTab = (a, b) => !!a && !!b && (a.header ? !!b.header : !b.header && a.p === b.p && a.slot === b.slot);

/** The slot the pad marks: the focused editor's key, when it belongs to the profile on the pad. */
function openSlot() {
  const t = current();
  return t && !t.header && t.p === prof().name ? t.slot : null;
}

function slotLabel(slot) {
  if (!isKnob(slot)) return `Key ${slot + 1}`;
  return `Knob ${knobOf(slot)} ${KNOB_ACTIONS[(slot - KNOB_FIRST) % 3]}`;
}

// ---------- checks, hints and marks ----------

/** The toy check of the fake core: the first word of each line must be a known word, or a call of a header
 * function (header.js) in a script with USE_UH, or in the header itself. */
function check(text, isHeader = false) {
  const fns = headerInfo().fnNames;
  const uh = isHeader || usesHeader(text);
  const lines = text.split('\n');
  for (let i = 0; i < lines.length; i++) {
    const word = lines[i].trim().split(/\s+/)[0];
    if (!word || word.startsWith('//') || word === 'REM') continue;
    const call = /^([A-Za-z_][A-Za-z0-9_]*)\(.*\)$/.exec(word);
    if (call && fns.has(call[1])) {
      if (uh) continue;
      return { ok: false, line: i + 1, text: `${call[1]}() is in the user header: add USE_UH` };
    }
    if (call) return { ok: false, line: i + 1, text: `Function ${call[1]}() not found` };
    if (!KNOWN.has(word)) return { ok: false, line: i + 1, text: `Unknown command: ${word}` };
  }
  if (uh && !isHeader && !S.header.trim()) {
    return { ok: false, line: text.split('\n').findIndex((l) => l.trim() === 'USE_UH') + 1, text: 'USE_UH needs a user header, and it is empty' };
  }
  return { ok: true, line: null, text: 'Code seems OK' };
}

function problems() {
  const out = [];
  const hc = headerCheck();
  if (!hc.ok) out.push({ pi: 'uh', slot: '', side: '', line: hc.line, text: hc.text });
  S.profiles.forEach((p, pi) => {
    for (const k of p.keys) for (const side of ['press', 'release']) {
      const c = check(scriptOf(p.name, k.slot, side));
      if (!c.ok) out.push({ pi, slot: k.slot, side, line: c.line, text: c.text });
    }
  });
  return out;
}

const MEDIA = { MK_VOLUP: 'Vol +', MK_VOLDOWN: 'Vol −', MK_MUTE: 'Mute', MK_PP: 'Play/Pause', MK_PLAY: 'Play', MK_NEXT: 'Next', MK_PREV: 'Prev', MK_STOP: 'Stop' };
const MODS = { CTRL: 'Ctrl', CONTROL: 'Ctrl', SHIFT: 'Shift', ALT: 'Alt', GUI: 'Win', WINDOWS: 'Win', COMMAND: 'Cmd', OPTION: 'Opt' };

/** A short reading of a script for the key cap and the knob list. */
function hint(text) {
  const lines = text.split('\n').map((l) => l.trim()).filter((l) => l && !l.startsWith('REM') && !l.startsWith('//') && l !== 'USE_UH' && l !== 'USE_STDLIB');
  if (!lines.length) return '';
  const [word, ...rest] = lines[0].split(/\s+/);
  const arg = lines[0].slice(word.length).trim();
  let h;
  if (word === 'STRING' || word === 'STRINGLN') h = `“${arg}”`;
  else if (MEDIA[word]) h = MEDIA[word];
  else if (word === 'MOUSE_WHEEL') h = `Scroll ${arg}`;
  else if (word === 'GOTO_PROFILE') h = `→ ${arg}`;
  else if (word.startsWith('OLED_')) h = 'OLED text';
  else if (word === 'DELAY') h = `Wait ${arg} ms`;
  else h = [word, ...rest].map((w) => MODS[w] ?? (w.length === 1 ? w.toUpperCase() : w[0] + w.slice(1).toLowerCase())).join('+');
  return lines.length > 1 ? `${h} +${lines.length - 1}` : h;
}

function keyDigest(p, slot, snap) {
  const s = snap.scripts;
  return JSON.stringify([keyAt(p, slot) ?? null, s[`${p.name}:${slot}:press`] ?? '', s[`${p.name}:${slot}:release`] ?? '']);
}

function profileDigest(p, snap) {
  const slots = p.keys.map((k) => k.slot).sort((a, b) => a - b);
  return JSON.stringify([p, slots.map((slot) => keyDigest(p, slot, snap))]);
}

/** Whether a key slot differs from the saved copy (also an added or removed key). */
function keyChanged(p, slot) {
  const old = S.saved.profiles.find((q) => q.name === p.name);
  if (!old) return !!keyAt(p, slot);
  return keyDigest(p, slot, S) !== keyDigest(old, slot, S.saved);
}

function profileChanged(p) {
  const old = S.saved.profiles.find((q) => q.name === p.name);
  return !old || profileDigest(p, S) !== profileDigest(old, S.saved);
}

const tabChanged = (t) => (t.header ? S.header !== S.saved.header : keyChanged(byName(t.p), t.slot));
const unsavedProfiles = () => S.profiles.filter(profileChanged);
const unsavedCount = () => unsavedProfiles().length + (S.header !== S.saved.header ? 1 : 0);

function notDeployed() {
  return S.saved.profiles.filter((p) => {
    const old = S.deployed.profiles.find((q) => q.name === p.name);
    return !old || profileDigest(p, S.saved) !== profileDigest(old, S.deployed);
  });
}

// ---------- editor groups and tabs ----------

/** Opens `tab` in the focused group: an open tab of the same key is activated; else the group's preview tab is
 * replaced, as a code editor's single click does. A pinned tab stays until closed. */
function openTab(tab, { pin = false, line = null } = {}) {
  const group = S.groups[S.focus];
  let at = group.tabs.findIndex((t) => sameTab(t, tab));
  if (at >= 0) {
    group.tabs[at] = { ...group.tabs[at], side: tab.side ?? group.tabs[at].side, preview: group.tabs[at].preview && !pin };
  } else {
    const preview = group.tabs.findIndex((t) => t.preview);
    const next = { ...tab, preview: !pin };
    if (preview >= 0) { group.tabs[preview] = next; at = preview; }
    else { group.tabs = [...group.tabs, next].slice(-MAX_TABS); at = group.tabs.length - 1; }
  }
  group.active = at;
  S.cursor = { group: S.focus, line };
  if (!tab.header) S.sel = S.profiles.findIndex((p) => p.name === tab.p);
  S.room = 'edit';
  render({ focusEditor: true });
}

function closeTab(g, i) {
  const group = S.groups[g];
  group.tabs = group.tabs.filter((_, j) => j !== i);
  if (!group.tabs.length && S.groups.length > 1) return closeGroup(g);
  group.active = Math.min(group.active >= i ? group.active - 1 : group.active, group.tabs.length - 1);
  if (group.active < 0 && group.tabs.length) group.active = 0;
  render({ focusEditor: g === S.focus });
}

/** The groups' grid columns. Shares are normalised to sum to 1: fr values that sum below 1 leave the grid part empty,
    which closing a group (its share dropped) used to do. */
function groupColumns() {
  const shares = S.groups.map((_, g) => S.sizes.groups[g] ?? 1);
  const total = shares.reduce((a, b) => a + b, 0) || 1;
  return shares.map((x) => `${(x / total).toFixed(4)}fr`).join(' 5px ');
}

function closeGroup(g) {
  const sizes = S.sizes.groups.filter((_, i) => i !== g);
  S.groups = S.groups.filter((_, i) => i !== g);
  S.sizes = { ...S.sizes, groups: sizes.length ? sizes : [1] };
  S.focus = Math.min(S.focus, S.groups.length - 1);
  render({ focusEditor: true });
}

const MIN_GROUP = 240;

/** True when one more editor group still leaves every group MIN_GROUP px wide. */
function roomToSplit() {
  const width = document.querySelector('.groups')?.clientWidth ?? Infinity;
  return width / (S.groups.length + 1) >= MIN_GROUP;
}

/** Width shares after splitting group g in two: halve it, or share evenly when a half would be under MIN_GROUP. */
function splitSizes(g) {
  const sizes = [...S.sizes.groups];
  const total = sizes.reduce((a, b) => a + b, 0);
  const width = document.querySelector('.groups')?.clientWidth ?? Infinity;
  if ((width * sizes[g]) / total / 2 < MIN_GROUP) return Array(sizes.length + 1).fill(1);
  sizes.splice(g, 1, sizes[g] / 2, sizes[g] / 2);
  return sizes;
}

/** Opens the focused tab again in a new group to the right (Ctrl+\), as a code editor's Split Editor. */
function splitEditor() {
  const t = current();
  if (S.groups.length >= MAX_GROUPS) return toast(`At most ${MAX_GROUPS} editor groups.`);
  if (!roomToSplit()) return toast('Too narrow to split: widen the window or drag the pad column smaller.');
  const tabs = t ? [{ ...t, preview: false }] : [];
  const at = S.focus + 1;
  S.groups = [...S.groups.slice(0, at), { tabs, active: tabs.length ? 0 : -1 }, ...S.groups.slice(at)];
  S.sizes = { ...S.sizes, groups: splitSizes(S.focus) };
  S.focus = at;
  render({ focusEditor: true });
}

function focusGroup(g) {
  if (g === S.focus) return;
  S.focus = g;
  const t = current();
  if (t && !t.header) S.sel = S.profiles.findIndex((p) => p.name === t.p);
  render({ focusEditor: true });
}

function moveTab(fromG, fromI, toG) {
  if (fromG === toG) return;
  const tab = S.groups[fromG].tabs[fromI];
  S.groups[fromG].tabs = S.groups[fromG].tabs.filter((_, j) => j !== fromI);
  const dest = S.groups[toG];
  const existing = dest.tabs.findIndex((t) => sameTab(t, tab));
  if (existing < 0) dest.tabs = [...dest.tabs, { ...tab, preview: false }];
  dest.active = existing >= 0 ? existing : dest.tabs.length - 1;
  S.focus = toG;
  if (!S.groups[fromG].tabs.length && S.groups.length > 1) return closeGroup(fromG);
  S.groups[fromG].active = Math.min(S.groups[fromG].active, S.groups[fromG].tabs.length - 1);
  render({ focusEditor: true });
}

/** Opens a tab in a new group right of group g: a tab or a key dropped on a group's right edge. */
function splitWith(tab, g, from) {
  if (S.groups.length >= MAX_GROUPS) return toast(`At most ${MAX_GROUPS} editor groups.`);
  if (!roomToSplit()) return toast('Too narrow to split: widen the window or drag the pad column smaller.');
  const at = g + 1;
  S.groups = [...S.groups.slice(0, at), { tabs: [{ ...tab, preview: false }], active: 0 }, ...S.groups.slice(at)];
  S.sizes = { ...S.sizes, groups: splitSizes(g) };
  S.focus = at;
  if (from) {
    const src = from.g >= at ? from.g + 1 : from.g;
    S.groups[src].tabs = S.groups[src].tabs.filter((_, j) => j !== from.i);
    if (!S.groups[src].tabs.length) return closeGroup(src);
    S.groups[src].active = Math.min(S.groups[src].active, S.groups[src].tabs.length - 1);
  }
  render({ focusEditor: true });
}

// ---------- actions ----------

function selectProfile(pi) {
  S.sel = pi; S.room = 'edit';
  render();
}

const selectKey = (pi, slot, line = null, side = 'press') => openTab({ p: S.profiles[pi].name, slot, side }, { line });
const openHeader = () => focusHeaderTab() || openTab({ header: true }, { pin: true });

function ensureKey(p, slot) {
  let k = keyAt(p, slot);
  if (!k) {
    k = { slot, name: '', label: '', background: p.bg_color, has_press_script: true, has_release_script: false };
    p.keys = [...p.keys, k];
  }
  return k;
}

/** Stores a group's editor text and pins its tab: an edited tab is no longer a preview. */
function storeScript(g, text) {
  const t = tabOf(g);
  t.preview = false;
  if (t.header) { S.header = text; return; }
  const p = byName(t.p);
  if (!keyAt(p, t.slot) && !text) return;
  ensureKey(p, t.slot);
  S.scripts = { ...S.scripts, [`${p.name}:${t.slot}:${t.side}`]: text };
}

function save() {
  S.saved = snapshot(S);
  toast('Saved to the pad copy');
  render();
}

function deployDialog() {
  if (!S.connected) return toast(`Connect ${COPY_NAME} to deploy.`);
  const names = new Set([...notDeployed(), ...unsavedProfiles()].map((p) => p.name));
  S.overlay = { kind: 'deploy', names: [...names], pending: unsavedCount() };
  render();
}

function deploy() {
  if (unsavedCount()) S.saved = snapshot(S);
  S.deployed = snapshot(S);
  S.overlay = null;
  toast(`Deployed to ${COPY_NAME}`);
  render();
}

function addProfile() {
  let n = 1;
  while (S.profiles.some((p) => p.name === `New profile ${n}`)) n++;
  S.profiles = [...S.profiles, { name: `New profile ${n}`, bg_color: '#5b6270', dim_unused: true, landscape: false, keys: [] }];
  selectProfile(S.profiles.length - 1);
}

function copyKeyTo(t, target) {
  const p = byName(t.p);
  const q = S.profiles[target];
  const k = keyAt(p, t.slot);
  if (!k) return;
  let dest = 0;
  while (dest < SWITCHES && keyAt(q, dest)) dest++;
  if (dest === SWITCHES) return toast(`${q.name} has no empty key.`);
  q.keys = [...q.keys, { ...clone(k), slot: dest }];
  for (const side of ['press', 'release']) {
    const text = scriptOf(p.name, t.slot, side);
    if (text) S.scripts = { ...S.scripts, [`${q.name}:${dest}:${side}`]: text };
  }
  toast(`Copied to ${q.name}, ${slotLabel(dest)}`);
  render();
}

function removeKey(t) {
  const p = byName(t.p);
  p.keys = p.keys.filter((k) => k.slot !== t.slot);
  const scripts = { ...S.scripts };
  for (const side of ['press', 'release']) delete scripts[`${p.name}:${t.slot}:${side}`];
  S.scripts = scripts;
  render();
}

/** Moves a key to another slot of the pad's profile, swapping with a key there; open tabs follow their key. */
function moveKey(from, to) {
  const p = prof();
  if (from === to) return;
  const a = keyAt(p, from);
  const b = keyAt(p, to);
  const scripts = { ...S.scripts };
  for (const side of ['press', 'release']) {
    const [x, y] = [scripts[`${p.name}:${from}:${side}`], scripts[`${p.name}:${to}:${side}`]];
    delete scripts[`${p.name}:${from}:${side}`]; delete scripts[`${p.name}:${to}:${side}`];
    if (x !== undefined) scripts[`${p.name}:${to}:${side}`] = x;
    if (y !== undefined) scripts[`${p.name}:${from}:${side}`] = y;
  }
  p.keys = p.keys.map((k) => (k === a ? { ...k, slot: to } : k === b ? { ...k, slot: from } : k));
  S.scripts = scripts;
  for (const group of S.groups)
    group.tabs = group.tabs.map((t) => (t.header || t.p !== p.name ? t : t.slot === from ? { ...t, slot: to } : t.slot === to ? { ...t, slot: from } : t));
  render();
}

let toastTimer = 0;
function toast(text) {
  S.toast = text;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { S.toast = null; renderFloating(); }, 2200);
  renderFloating();
}

// ---------- the command bar ----------

function paletteItems(query) {
  const q = query.trim().toLowerCase();
  const items = [];
  if (q) {
    items.push({ kind: 'Text', label: `Type “${query.trim()}”`, script: `STRING ${query.trim()}` });
    if (q.includes('+')) {
      const parts = q.split('+').map((w) => w.trim()).filter(Boolean);
      const words = parts.map((w) => ({ ctrl: 'CTRL', shift: 'SHIFT', alt: 'ALT', win: 'GUI', cmd: 'GUI' })[w] ?? (w.length === 1 ? w : w.toUpperCase()));
      items.push({ kind: 'Shortcut', label: `Press ${parts.join('+')}`, script: words.join(' ') });
    }
  }
  for (const [word, label] of Object.entries(MEDIA)) items.push({ kind: 'Media', label, script: word });
  items.push({ kind: 'Delay', label: 'Wait 100 ms', script: 'DELAY 100' });
  items.push({ kind: 'Mouse', label: 'Left click', script: 'LMOUSE' });
  items.push({ kind: 'OLED', label: 'Show text on the screen', script: 'OLED_CLEAR\nOLED_PRINT Hello\nOLED_UPDATE' });
  for (const p of S.profiles) items.push({ kind: 'Go to', label: `Switch to ${p.name}`, script: `GOTO_PROFILE ${p.name}` });
  if (!current()?.header) items.push(...headerPaletteItems());
  for (const s of F.snippets) items.push({ kind: 'Snippet', label: s.name, script: s.script });
  for (const [pi, p] of S.profiles.entries()) items.push({ kind: 'Open', label: `Open profile ${p.name}`, open: pi });
  items.push({ kind: 'Editor', label: 'Split the editor', run: splitEditor });
  items.push({ kind: 'Pad', label: 'Deploy to the pad', run: deployDialog });
  const typed = items.filter((it) => it.kind === 'Text' || it.kind === 'Shortcut');
  const found = items.filter((it) => !typed.includes(it) && (!q || `${it.kind} ${it.label} ${it.script ?? ''}`.toLowerCase().includes(q)));
  // A typed shortcut ("ctrl+v") leads; typed text comes after the matches, so "vol" picks Vol + first.
  return [...typed.filter((it) => it.kind === 'Shortcut'), ...found, ...typed.filter((it) => it.kind === 'Text')];
}

function openPalette(mode = 'insert') {
  S.overlay = { kind: 'palette', mode, query: '', index: 0 };
  renderFloating();
  $('.palette input')?.focus();
}

function runPaletteItem(it) {
  S.overlay = null;
  if (it.open !== undefined) return selectProfile(it.open);
  if (it.run) { renderFloating(); return it.run(); }
  insertAtCursor(it.script);
  if (it.uh) addUseUh(S.focus);
}

const focusedCode = () => $(`.code[data-group="${S.focus}"]`);

function insertAtCursor(text) {
  const ta = focusedCode();
  if (!ta) { renderFloating(); return toast('Pick a key first.'); }
  const end = ta.value.indexOf('\n', ta.selectionEnd);
  const at = end === -1 ? ta.value.length : end;
  const before = ta.value.slice(0, at);
  const insert = (before && !before.endsWith('\n') ? '\n' : '') + text;
  ta.value = before + insert + ta.value.slice(at);
  ta.selectionStart = ta.selectionEnd = at + insert.length;
  renderFloating();
  ta.focus();
  onEdit(S.focus);
}

// ---------- render: navigator ----------

const ICONS = {
  edit: '<svg viewBox="0 0 24 24"><path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M13 7l4 4"/></svg>',
  device: '<svg viewBox="0 0 24 24"><rect x="3" y="5" width="18" height="14" rx="2"/><path d="M7 9h2M11 9h2M7 13h2M11 13h2"/><circle cx="17" cy="10" r="1.5"/></svg>',
  settings: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1L7 17M17 7l2.1-2.1"/></svg>',
  plus: '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 5v14M5 12h14"/></svg>',
  more: '<svg viewBox="0 0 24 24" width="16" height="16" fill="currentColor"><circle cx="5" cy="12" r="1.6"/><circle cx="12" cy="12" r="1.6"/><circle cx="19" cy="12" r="1.6"/></svg>',
  rotate: '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M4 12a8 8 0 1 0 2.3-5.7"/><path d="M4 4v4h4"/></svg>',
  split: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.7"><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M12 4v16"/></svg>',
  close: '<svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg>',
};

function railHtml() {
  const b = (room, label) => `<button type="button" data-room="${room}" aria-label="${label}" title="${label}" ${S.room === room ? 'aria-current="page"' : ''}>${ICONS[room]}</button>`;
  return `<nav class="rail" aria-label="Rooms">${b('edit', 'Edit profiles')}${b('device', 'Device')}<div class="spacer"></div>${b('settings', 'Settings')}</nav>`;
}

function profileRowHtml(p, pi, errs) {
  return `<button type="button" class="row" data-profile="${pi}" ${pi === S.sel ? 'aria-current="true"' : ''}>
    <span class="swatch" style="background:${esc(p.bg_color)}"></span><span class="name">${esc(p.name)}</span>
    ${errs ? `<span class="err" title="${errs} script errors">${errs}</span>` : ''}${profileChanged(p) ? '<span class="dot" title="Unsaved"></span>' : ''}</button>`;
}

/** Whether a slot of the pad's profile is open in any editor group (a quieter mark than the focused one). */
function openAnywhere(slot) {
  const name = prof().name;
  return S.groups.some((g) => g.tabs.some((t) => !t.header && t.p === name && t.slot === slot));
}

function capHtml(p, slot, open) {
  const k = keyAt(p, slot);
  const text = scriptOf(p.name, slot, 'press');
  const bad = k && !check(text).ok;
  const fromHeader = k && !bad && headerIssue(text);
  const colour = k ? `style="--c:${esc(k.background || p.bg_color)}"` : '';
  return `<button type="button" class="cap ${k ? '' : 'unset'} ${p.dim_unused ? 'dim' : ''} ${openAnywhere(slot) ? 'open' : ''}" draggable="${k ? 'true' : 'false'}"
    data-cap="${slot}" ${colour} ${slot === open ? 'aria-selected="true"' : ''} aria-label="${esc(slotLabel(slot))}${k ? `, ${esc(k.name)}` : ''}">
    <span class="face"><span class="slotn">${slot + 1}</span><span class="cn">${esc(k ? k.name || '' : '')}</span><span class="ch">${esc(k ? hint(text) : '')}</span></span>
    ${bad ? '<span class="err">!</span>' : fromHeader ? `<span class="err uh-err" title="Error in the user header, line ${fromHeader.line}">{!}</span>` : keyChanged(p, slot) ? '<span class="dot"></span>' : ''}</button>`;
}

/** The case's right column, placed in key pitches as the app's PadSide draws it: USB-C, RE1 and RE2, the 128x128
 * OLED, the minus and plus buttons. A drawn knob picks its turn-right action. */
function sideHtml(p, open) {
  const on = (knob) => open !== null && isKnob(open) && knobOf(open) === knob;
  const sub = open !== null ? keyAt(p, open)?.name || slotLabel(open) : '';
  return `<div class="side">
    <span class="usb"></span>
    <button type="button" class="pad-knob k1" data-cap="20" aria-label="Knob 1" ${on(1) ? 'data-on' : ''}></button>
    <button type="button" class="pad-knob k2" data-cap="23" aria-label="Knob 2" ${on(2) ? 'data-on' : ''}></button>
    <span class="oled"><span class="oled-screen"><span class="oled-title">${esc(p.name)}</span><span class="oled-line">${esc(sub)}</span></span></span>
    <span class="hw minus" data-sign="−"></span><span class="hw plus" data-sign="+"></span></div>`;
}

function knobListHtml(p, open) {
  const group = (knob) => {
    const rows = [0, 1, 2].map((i) => {
      const slot = KNOB_FIRST + (knob - 1) * 3 + i;
      const k = keyAt(p, slot);
      const text = scriptOf(p.name, slot, 'press');
      return `<button type="button" class="row knob-row ${k ? '' : 'empty'}" data-cap="${slot}" ${slot === open ? 'aria-selected="true"' : ''}>
        <span class="num">${knobGlyph(slot)}</span><span class="name">${esc(k ? k.name || KNOB_ACTIONS[i] : KNOB_ACTIONS[i])}</span>
        <span class="hint">${esc(k ? hint(text) : '—')}</span>${keyChanged(p, slot) ? '<span class="dot"></span>' : ''}</button>`;
    }).join('');
    return `<div class="knob-group"><div class="knob-title">Knob ${knob} · ${knob === 1 ? 'upper' : 'lower'}</div>${rows}</div>`;
  };
  return `<div class="knob-list">${group(1)}${group(2)}</div>`;
}

function padHtml(p) {
  const open = openSlot();
  const caps = [...Array(SWITCHES).keys()].map((slot) => capHtml(p, slot, open)).join('');
  return `<div class="pad-area ${S.padMode} ${p.landscape ? 'landscape' : ''}">
    <div class="pad-wrap"><div class="device" role="group" aria-label="duckyPad Pro">
      <div class="keys">${caps}</div>${S.padMode === 'real' ? sideHtml(p, open) : ''}</div></div></div>${knobListHtml(p, open)}`;
}

function filtered() {
  const f = S.filter.trim().toLowerCase();
  return S.profiles.map((p, pi) => [p, pi]).filter(([p]) => !f || p.name.toLowerCase().includes(f));
}

function navHtml() {
  const p = prof();
  const errs = problems();
  const rows = filtered().map(([q, pi]) => profileRowHtml(q, pi, errs.filter((x) => x.pi === pi).length)).join('');
  const seg = (mode, label) => `<button type="button" data-padmode="${mode}" aria-pressed="${S.padMode === mode}">${label}</button>`;
  return `<aside class="nav" aria-label="Profiles and pad">
    <div class="uh-card-wrap">${headerCardHtml()}</div>
    <div class="nav-head"><h2>Profiles</h2><button type="button" class="icon-btn" data-action="add-profile" title="New profile">${ICONS.plus}</button></div>
    <input class="search" type="search" placeholder="Filter profiles" aria-label="Filter profiles" value="${esc(S.filter)}">
    <div class="scroll list">${rows}</div>
    <div class="split h" data-split="list" role="separator" aria-orientation="horizontal" aria-label="Resize the profile list" title="Drag to resize · double-click to reset"></div>
    <div class="scroll pad-pane">
      <div class="nav-head"><h2>${esc(p.name)}</h2>
        <button type="button" class="btn small" data-action="rotate" aria-pressed="${p.landscape}" title="Turn the pad a quarter to the left">${ICONS.rotate} Rotate</button>
        <span class="seg">${seg('real', 'Pad')}${seg('flat', 'Flat')}</span></div>
      ${padHtml(p)}</div></aside>`;
}

// ---------- render: editor groups and problems ----------

function tabTitle(t) {
  if (t.header) return '{ } User header';
  const k = keyAt(byName(t.p), t.slot);
  return `${k?.name || slotLabel(t.slot)}`;
}

function tabBarHtml(g) {
  const group = S.groups[g];
  const tabs = group.tabs.map((t, i) => {
    const bad = t.header ? !headerCheck().ok : ['press', 'release'].some((side) => !check(scriptOf(t.p, t.slot, side)).ok);
    const where = t.header ? '' : `<span class="where">${esc(t.p)}</span>`;
    return `<div class="tab ${t.preview ? 'preview' : ''} ${bad ? 'bad' : ''}" role="tab" draggable="true" data-tabat="${g}:${i}"
      aria-selected="${i === group.active}" title="${esc(t.header ? 'User header' : `${t.p} › ${slotLabel(t.slot)}`)}${t.preview ? ' (preview: double-click to keep)' : ''}">
      <span class="label">${esc(tabTitle(t))}</span>${where}
      ${tabChanged(t) ? '<span class="dot tab-dot"></span>' : ''}
      <button type="button" class="x" data-close="${g}:${i}" aria-label="Close">${ICONS.close}</button></div>`;
  }).join('');
  const closeGroupBtn = S.groups.length > 1 ? `<button type="button" class="icon-btn" data-closegroup="${g}" title="Close this group">${ICONS.close}</button>` : '';
  return `<div class="tabs" role="tablist" data-tabbar="${g}"><div class="tab-strip">${tabs}</div>
    <div class="tab-tools"><button type="button" class="icon-btn" data-action="split" data-group="${g}" title="Split the editor (Ctrl+\\)">${ICONS.split}</button>${closeGroupBtn}</div></div>`;
}

// Each label has a full and a short form; a narrow group shows the short one (container queries in proto.css).
const two = (full, short, tiny = short) => `<span class="full">${full}</span><span class="short">${short}</span><span class="tiny">${tiny}</span>`;

/** Press and Release: the last step of the path (profile › key › which script), as one segmented choice. */
function sidesHtml(g, t) {
  const p = byName(t.p);
  const seg = (side, full, short, tiny) => `<button type="button" data-side="${side}" data-group="${g}" title="${full} script${scriptOf(p.name, t.slot, side) ? '' : ' (empty)'}" aria-pressed="${t.side === side}">${two(full, short, tiny)}${scriptOf(p.name, t.slot, side) ? '' : ' ∅'}</button>`;
  return `<span class="seg sides" role="group" aria-label="Which script">${seg('press', 'On press', 'Press', '↓')}${seg('release', 'On release', 'Release', '↑')}</span>`;
}

function stripHtml(g, t) {
  const p = byName(t.p);
  const k = keyAt(p, t.slot);
  // Allow abort and Don't repeat are independent on/off settings, so each is a switch, not a segment of a choice.
  const flag = (name, full, short, hint) => `<button type="button" class="switch" role="switch" data-flag="${name}" data-group="${g}" title="${hint}" aria-checked="${Boolean(k?.[name])}"><span class="track"></span>${two(full, short)}</button>`;
  return `<div class="strip">
    <input class="key-name" data-group="${g}" aria-label="Key name" value="${esc(k?.name ?? '')}" placeholder="${esc(slotLabel(t.slot))}">
    <input class="color" data-group="${g}" type="color" aria-label="Key colour" value="${esc(k?.background ?? p.bg_color)}">
    <span class="flags" role="group" aria-label="Key options">${flag('allow_abort', 'Allow abort', 'Abort', 'Allow abort: pressing the key again while its script runs stops it')}${flag('dont_repeat', "Don't repeat", 'No repeat', "Don't repeat: holding the key runs the script once, not again and again")}</span>
    <span class="grow"></span>
    <button type="button" class="btn add" data-action="palette" data-group="${g}" title="Add action (Ctrl+K)">${ICONS.plus}<span class="lbl">Add action</span><kbd>Ctrl K</kbd></button>
    <button type="button" class="icon-btn" data-action="key-menu" data-group="${g}" aria-label="Key actions">${ICONS.more}</button></div>`;
}

function groupHtml(g) {
  const t = tabOf(g);
  let body;
  if (!t) body = `<div class="blank"><div><p>Pick a key or a knob on the pad.</p><p>Ctrl K adds an action at the cursor · Ctrl \\ splits the editor · Ctrl S saves</p></div></div>`;
  else if (t.header) body = headerBodyHtml(g);
  else {
    const p = t.header ? null : byName(t.p);
    const crumbs = t.header ? '<div class="crumbs">User header · used by every profile that has USE_UH</div>'
      : `<div class="crumbs"><button type="button" data-action="profile-settings" data-group="${g}" title="Profile settings">
        <span class="swatch" style="display:inline-block;width:9px;height:9px;border-radius:3px;background:${esc(p.bg_color)}"></span> ${esc(p.name)} ⚙</button>
        <span>›</span><span class="crumb-key">${esc(slotLabel(t.slot))}</span><span>›</span>${sidesHtml(g, t)}</div>`;
    const label = t.header ? 'User header' : `${p.name} ${slotLabel(t.slot)} ${t.side === 'press' ? 'On press' : 'On release'} script`;
    body = `${crumbs}${t.header ? '' : stripHtml(g, t) + uhBarHtml(g, t)}<div class="editor"><div class="gutter" data-group="${g}" aria-hidden="true"></div>
      <textarea class="code" data-group="${g}" spellcheck="false" aria-label="${esc(label)}" wrap="off"></textarea></div>`;
  }
  return `<section class="group ${g === S.focus ? 'focused' : ''} ${t?.header ? 'is-header' : ''}" data-groupat="${g}" aria-label="Editor group ${g + 1}">${tabBarHtml(g)}${body}</section>`;
}

function groupsHtml() {
  const cols = groupColumns();
  const parts = S.groups.map((_, g) => groupHtml(g) + (g < S.groups.length - 1
    ? `<div class="split v" data-split="group:${g}" role="separator" aria-orientation="vertical" aria-label="Resize the editor groups" title="Drag to resize · double-click to share evenly"></div>` : ''));
  return `<div class="groups" style="grid-template-columns:${cols}">${parts.join('')}</div>`;
}

function problemsHtml() {
  const list = problems();
  return `<section class="problems ${S.problemsOpen ? 'open' : ''}" aria-label="Problems">
    <div class="problems-head">
      <button type="button" class="problems-toggle" data-action="problems" aria-expanded="${S.problemsOpen}">
        <span class="chev">${S.problemsOpen ? '▾' : '▸'}</span>Problems<span class="badge ${list.length ? 'bad' : ''}">${list.length}</span></button>
      <span class="check"></span></div>
    ${S.problemsOpen ? `<div class="scroll problems-list">${list.map((x) => `<button type="button" class="row problem" data-problem="${x.pi}:${x.slot}:${x.side}:${x.line}">
      <span class="err">!</span><span class="name">${esc(x.text)}</span>
      <span class="where">${x.pi === 'uh' ? 'User header' : `${esc(S.profiles[x.pi].name)} › ${esc(slotLabel(x.slot))}${x.side === 'release' ? ' (release)' : ''}`} · line ${x.line}</span></button>`).join('')
      || '<p class="none">No problems in any profile.</p>'}</div>` : ''}</section>`;
}

function mainHtml() {
  const split = S.problemsOpen
    ? '<div class="split h" data-split="problems" role="separator" aria-orientation="horizontal" aria-label="Resize the Problems panel" title="Drag to resize · double-click to reset"></div>' : '';
  return `<main class="main">${groupsHtml()}${split}${problemsHtml()}</main>`;
}

function statusHtml() {
  const n = unsavedCount();
  const nd = notDeployed().length;
  const line = !S.connected ? 'Pad not connected' : nd ? `Not deployed (${nd} profile${nd === 1 ? '' : 's'})` : 'On the pad';
  const conn = S.room === 'device'
    ? `<span class="conn ${S.connected ? 'on' : ''}">${S.connected ? 'Connected' : 'Not connected'}</span>`
    : `<button type="button" class="btn conn ${S.connected ? 'on' : ''}" data-action="${S.connected ? 'room-device' : 'connect'}">${S.connected ? 'Connected' : 'Connect'}</button>`;
  const saveAccent = n > 0;
  const deployAccent = !saveAccent && S.connected && nd > 0;
  return `<footer class="status"><span class="copy">${esc(COPY_NAME)}</span>${conn}
    <span>${n ? `${n} unsaved` : 'All saved'}</span><span>${line}</span><span class="grow"></span>
    <button type="button" class="btn ${saveAccent ? 'primary' : ''}" data-action="save" ${n ? '' : 'disabled'}>Save<kbd>Ctrl S</kbd></button>
    <button type="button" class="btn ${deployAccent ? 'primary' : ''}" data-action="deploy" ${S.connected && (n || nd) ? '' : 'disabled'}>Deploy</button></footer>`;
}

function deviceRoom() {
  const nd = notDeployed().length;
  return `<main class="room"><h1>Device</h1><p class="lead">Pads, their copies on this computer, firmware and backups. Nothing here edits a profile.</p>
    <section><h2>Pad copies</h2><div class="pads">
      <div class="padcard"><div class="what"><strong>${esc(COPY_NAME)}</strong><small>Pro · serial 1A2B3C4D · ${S.connected ? 'connected' : 'not connected'} · ${nd ? `${nd} profiles not deployed` : 'on the pad'}</small></div>
        <button type="button" class="btn ${S.connected ? '' : 'primary'}" data-action="connect">${S.connected ? 'Disconnect' : 'Connect'}</button><button type="button" class="btn">Rename</button></div>
      <div class="padcard"><div class="what"><strong>Desk 2020</strong><small>2020 · serial 00C0FFEE · not connected · last Deploy 3 days ago</small></div><button type="button" class="btn">Open</button></div>
    </div><p><button type="button" class="btn">New pad copy</button> <button type="button" class="btn">Open folder…</button></p></section>
    <section><h2>Firmware</h2>
      <div class="setting"><div class="what">Firmware 1.4.0<small>1.4.2 is available</small></div><button type="button" class="btn">Update firmware…</button></div>
      <div class="setting"><div class="what">Flash a file<small>For a firmware file you downloaded</small></div><button type="button" class="btn">Flash a file…</button></div></section>
    <section><h2>Backups</h2>
      <div class="setting"><div class="what">Backups of this pad<small>One before every Deploy and every Save</small></div><button type="button" class="btn">Open backups</button></div>
      <div class="setting"><div class="what">Profile library folder<small>~/.duckypad_config</small></div><button type="button" class="btn">Change…</button></div></section></main>`;
}

function settingsRoom() {
  const row = (what, sub, control) => `<div class="setting"><div class="what">${what}<small>${sub}</small></div>${control}</div>`;
  return `<main class="room"><h1>Settings</h1><p class="lead">The app's own options.</p>
<section><h2>Appearance</h2>
      ${row('Style', 'The shape: Soft is round and airy, Studio is dense and flat', lookPickerHtml('style'))}
      ${row('Theme', 'The colours; each has a light and a dark version', lookPickerHtml('theme'))}
      ${row('Light or dark', 'Auto follows the system', lookPickerHtml('scheme'))}
    </section><section><h2>General</h2>
      ${row('Show Deploy preview', 'List what Deploy writes and deletes before it runs', '<input type="checkbox" checked>')}
      ${row('Backups to keep', 'Older backups are removed after a Deploy', '<input type="number" value="20" style="width:70px">')}
      ${row('Check for updates', 'At launch, once a day', '<input type="checkbox" checked>')}
      ${row('Pane sizes', 'Drag a splitter to resize; double-click it to reset', '<button type="button" class="btn" data-action="reset-sizes">Reset</button>')}</section></main>`;
}

function applySizes() {
  const app = $('#app');
  app.style.setProperty('--nav', `${S.sizes.nav}px`);
  app.style.setProperty('--list', `${S.sizes.list}px`);
  app.style.setProperty('--problems', `${S.sizes.problems}px`);
  const groups = $('.groups');
  if (groups) groups.style.gridTemplateColumns = groupColumns();
}

const SCROLLERS = '.nav .scroll, .problems-list, .tab-strip, .editor';

function render(opts = {}) {
  const scrolls = $$(SCROLLERS).map((el) => [el.scrollTop, el.scrollLeft]);
  const room = S.room === 'device' ? deviceRoom() : S.room === 'settings' ? settingsRoom() : null;
  const split = '<div class="split v" data-split="nav" role="separator" aria-orientation="vertical" aria-label="Resize the pad column" title="Drag to resize · double-click to reset"></div>';
  $('#app').innerHTML = `<div class="body ${room ? 'room-full' : ''}">${railHtml()}${room ?? navHtml() + split + mainHtml()}</div>${statusHtml()}<div id="floating"></div>`;
  applySizes();
  $$(SCROLLERS).forEach((el, i) => { [el.scrollTop, el.scrollLeft] = scrolls[i] ?? [0, 0]; });
  S.groups.forEach((_, g) => fillEditor(g));
  if (opts.focusEditor) focusEditor();
  if (opts.focusSearch) { const s = $('.search'); s.focus(); s.setSelectionRange(s.value.length, s.value.length); }
  $('.tab[aria-selected="true"]', $(`[data-groupat="${S.focus}"]`) ?? document)?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
  renderFloating();
}

function editorText(t) {
  return t.header ? S.header : scriptOf(t.p, t.slot, t.side);
}

function fillEditor(g) {
  const ta = $(`.code[data-group="${g}"]`);
  if (!ta) return;
  ta.value = editorText(tabOf(g));
  paintEditor(g);
}

/** Puts the cursor in the focused editor: at the end of the script, or on the line a problem names. */
function focusEditor() {
  const ta = focusedCode();
  if (!ta) return;
  ta.focus({ preventScroll: true });
  const line = S.cursor?.group === S.focus ? S.cursor.line : null;
  if (line) {
    const lines = ta.value.split('\n');
    const at = lines.slice(0, line - 1).join('\n').length + (line > 1 ? 1 : 0);
    ta.setSelectionRange(at, at + lines[line - 1].length);
  } else ta.setSelectionRange(ta.value.length, ta.value.length);
  S.cursor = null;
}

function paintEditor(g) {
  const ta = $(`.code[data-group="${g}"]`);
  if (!ta) return;
  const c = check(ta.value, Boolean(tabOf(g)?.header));
  const n = ta.value.split('\n').length;
  $(`.gutter[data-group="${g}"]`).innerHTML = Array.from({ length: n }, (_, i) => (i + 1 === c.line ? `<span class="bad">${i + 1}</span>` : String(i + 1))).join('\n');
  ta.rows = n;
  ta.style.width = `${Math.max(20, ...ta.value.split('\n').map((l) => l.length)) + 4}ch`;
  if (g === S.focus) paintCheck();
}

function paintCheck() {
  const out = $('.check');
  if (!out) return;
  const t = current();
  if (!t) { out.textContent = ''; return; }
  const c = check(editorText(t), Boolean(t.header));
  out.textContent = c.ok ? `${tabTitle(t)}: ${c.text}` : `${tabTitle(t)}, line ${c.line}: ${c.text}`;
  out.className = `check ${c.ok ? '' : 'bad'}`;
}

/** After a keystroke: the typed-in editor keeps its element (and its undo); other groups showing the same script
 * take the new text; the navigator, the tab bars, Problems and the status bar redraw. */
function onEdit(g) {
  const ta = $(`.code[data-group="${g}"]`);
  storeScript(g, ta.value);
  const t = tabOf(g);
  S.groups.forEach((_, other) => {
    const o = tabOf(other);
    if (other !== g && sameTab(o, t) && (o.header || o.side === t.side)) fillEditor(other);
  });
  const scrolls = $$('.nav .scroll, .problems-list, .tab-strip').map((el) => [el.scrollTop, el.scrollLeft]);
  $('.nav').outerHTML = navHtml();
  $('.problems').outerHTML = problemsHtml();
  $('.status').outerHTML = statusHtml();
  S.groups.forEach((_, i) => { $(`[data-tabbar="${i}"]`).outerHTML = tabBarHtml(i); });
  $$('.nav .scroll, .problems-list, .tab-strip').forEach((el, i) => { [el.scrollTop, el.scrollLeft] = scrolls[i] ?? [0, 0]; });
  refreshHeaderBits();
  S.groups.forEach((_, i) => { if (i !== g) paintEditor(i); });
  paintEditor(g);
  paintCheck();
}

function renderFloating() {
  const host = $('#floating');
  if (!host) return;
  let html = '';
  const o = S.overlay;
  if (o?.kind === 'palette') {
    const items = paletteItems(o.query);
    o.index = Math.min(o.index, Math.max(0, items.length - 1));
    html += `<div class="scrim" data-scrim><div class="float palette" role="dialog" aria-label="Add action">
      <input placeholder="${o.mode === 'open' ? 'Open a profile…' : 'Add an action, a snippet, or open a profile…'}" value="${esc(o.query)}" aria-label="Search actions">
      <ul role="listbox">${items.slice(0, 60).map((it, i) => `<li role="option" data-item="${i}" aria-selected="${i === o.index}">
        <span class="kind">${esc(it.kind)}</span><span>${esc(it.label)}</span>${it.script ? `<code>${esc(it.script.split('\n')[0])}</code>` : ''}</li>`).join('')}</ul></div></div>`;
  } else if (o?.kind === 'deploy') {
    html += `<div class="scrim" data-scrim><div class="float dialog" role="dialog" aria-label="Deploy">
      <h3>Deploy to ${esc(COPY_NAME)}?</h3>
      ${o.pending ? `<p>Deploy saves ${o.pending} unsaved change${o.pending === 1 ? '' : 's'} to the copy first.</p>` : ''}
      <p>These profiles change on the pad:</p><ul>${o.names.slice(0, 12).map((n) => `<li>${esc(n)}</li>`).join('')}</ul>
      <p style="color:var(--muted)">The pad's profiles are backed up first.</p>
      <div class="actions"><button type="button" class="btn" data-action="close">Cancel</button><button type="button" class="btn primary" data-action="do-deploy">Deploy</button></div></div></div>`;
  } else if (o?.kind?.startsWith('uh-')) {
    html += headerFloatingHtml(o);
  } else if (o?.kind === 'profile-settings') {
    const p = byName(o.profile);
    html += `<div class="scrim" data-scrim style="background:transparent"></div><div class="float popover" style="left:${o.x}px;top:${o.y}px" role="dialog" aria-label="Profile settings">
      <strong>${esc(p.name)}</strong>
      <label class="toggle">Background <input type="color" data-pset="bg_color" value="${esc(p.bg_color)}"></label>
      <label class="toggle"><input type="checkbox" data-pset="dim_unused" ${p.dim_unused ? 'checked' : ''}> Dim unused keys</label>
      <div class="actions" style="display:flex;gap:6px"><button type="button" class="btn">Rename…</button><button type="button" class="btn">Duplicate</button></div></div>`;
  }
  if (S.menu) {
    const t = tabOf(S.menu.group);
    const others = S.profiles.map((p, i) => [p, i]).filter(([p]) => p.name !== t.p).slice(0, 10);
    const k = keyAt(byName(t.p), t.slot);
    const check = (name, label) => `<button type="button" role="menuitemcheckbox" aria-checked="${Boolean(k?.[name])}" data-flag="${name}" data-group="${S.menu.group}">${k?.[name] ? '✓ ' : ''}${label}</button>`;
    // The key options and colour are here too, for a group too narrow to show them in its strip.
    html += `<div class="scrim" data-scrim style="background:transparent"></div><div class="float menu" style="left:${S.menu.x}px;top:${S.menu.y}px" role="menu">
      ${check('allow_abort', 'Allow abort')}${check('dont_repeat', "Don't repeat")}
      <label class="menu-color">Key colour <input class="color" data-group="${S.menu.group}" type="color" value="${esc(k?.background ?? byName(t.p).bg_color)}"></label>
      <div class="sep"></div><div class="label">Copy to profile</div>${others.map(([p, i]) => `<button type="button" role="menuitem" data-copyto="${i}">${esc(p.name)}</button>`).join('')}
      <div class="sep"></div><button type="button" role="menuitem" data-action="remove-key">Remove key</button></div>`;
  }
  if (S.toast) html += `<div class="float toast" role="status">${esc(S.toast)}</div>`;
  host.innerHTML = html;
}

// ---------- splitters ----------

const SPLITS = {
  nav: { key: 'nav', axis: 'x', min: 300, max: () => innerWidth - 480 },
  list: { key: 'list', axis: 'y', min: 80, max: () => innerHeight - 320 },
  problems: { key: 'problems', axis: 'y', min: 60, max: () => innerHeight * 0.65, invert: true },
};

function saveSizes() { localStorage.setItem(SIZES_KEY, JSON.stringify({ ...S.sizes, groups: undefined })); }

/** Drags the splitter between editor groups g and g + 1: the two share their width, each at least 240 px. */
function groupDrag(g, start) {
  const els = $$('.group');
  const [a, b] = [els[g].getBoundingClientRect().width, els[g + 1].getBoundingClientRect().width];
  const total = S.sizes.groups[g] + S.sizes.groups[g + 1];
  return (x) => {
    const left = Math.min(a + b - MIN_GROUP, Math.max(MIN_GROUP, a + x - start));
    const sizes = [...S.sizes.groups];
    sizes[g] = (total * left) / (a + b);
    sizes[g + 1] = total - sizes[g];
    S.sizes = { ...S.sizes, groups: sizes };
    applySizes();
  };
}

function startSplit(e, el) {
  const name = el.dataset.split;
  const isGroup = name.startsWith('group:');
  const split = isGroup ? { axis: 'x' } : SPLITS[name];
  const start = split.axis === 'x' ? e.clientX : e.clientY;
  const from = isGroup ? 0 : S.sizes[split.key];
  const dragGroup = isGroup ? groupDrag(Number(name.slice(6)), start) : null;
  el.setPointerCapture(e.pointerId);
  el.classList.add('dragging');
  document.body.classList.add(split.axis === 'x' ? 'resizing-x' : 'resizing-y');
  const move = (ev) => {
    const pos = split.axis === 'x' ? ev.clientX : ev.clientY;
    if (dragGroup) return dragGroup(pos);
    const delta = pos - start;
    S.sizes = { ...S.sizes, [split.key]: Math.round(Math.min(split.max(), Math.max(split.min, from + (split.invert ? -delta : delta)))) };
    applySizes();
  };
  const up = () => {
    el.removeEventListener('pointermove', move);
    el.classList.remove('dragging');
    document.body.classList.remove('resizing-x', 'resizing-y');
    saveSizes();
  };
  el.addEventListener('pointermove', move);
  el.addEventListener('pointerup', up, { once: true });
}

document.addEventListener('pointerdown', (e) => {
  const el = e.target.closest?.('[data-split]');
  if (el && e.button === 0) { e.preventDefault(); startSplit(e, el); }
});

function onDoubleClick(e) {
  const el = e.target.closest?.('[data-split]');
  if (el) {
    const name = el.dataset.split;
    if (name.startsWith('group:')) S.sizes = { ...S.sizes, groups: S.groups.map(() => 1) };
    else S.sizes = { ...S.sizes, [name]: DEFAULT_SIZES[name] };
    saveSizes();
    applySizes();
    return;
  }
  const tab = e.target.closest?.('[data-tabat]');
  if (tab) {
    const [g, i] = tab.dataset.tabat.split(':').map(Number);
    S.groups[g].tabs[i].preview = false;
    render({ focusEditor: true });
  }
}

// ---------- events ----------

function closeFloating() {
  S.overlay = null; S.menu = null;
  renderFloating();
}

function onClick(e) {
  const t = e.target;
  const at = (sel) => t.closest(sel);
  if (at('[data-scrim]') && t === at('[data-scrim]')) return closeFloating();
  if (onHeaderClick(e)) return;
  const item = at('[data-item]');
  if (item) return runPaletteItem(paletteItems(S.overlay.query)[Number(item.dataset.item)]);
  const copyto = at('[data-copyto]');
  if (copyto) { const tab = tabOf(S.menu.group); S.menu = null; return copyKeyTo(tab, Number(copyto.dataset.copyto)); }
  const room = at('[data-room]');
  if (room) { S.room = room.dataset.room; return render(); }
  const close = at('[data-close]');
  if (close) { const [g, i] = close.dataset.close.split(':').map(Number); return closeTab(g, i); }
  const closeG = at('[data-closegroup]');
  if (closeG) return closeGroup(Number(closeG.dataset.closegroup));
  const tabEl = at('[data-tabat]');
  if (tabEl) {
    const [g, i] = tabEl.dataset.tabat.split(':').map(Number);
    S.focus = g; S.groups[g].active = i;
    const tab = tabOf(g);
    if (!tab.header) S.sel = S.profiles.findIndex((p) => p.name === tab.p);
    return render({ focusEditor: true });
  }
  const groupEl = at('[data-group]');
  if (groupEl && Number(groupEl.dataset.group) !== S.focus) S.focus = Number(groupEl.dataset.group);
  const problem = at('[data-problem]');
  if (problem) {
    const [pi, slot, side, line] = problem.dataset.problem.split(':');
    if (pi === 'uh') return openHeaderBeside(Number(line));
    return selectKey(Number(pi), Number(slot), Number(line), side);
  }
  const cap = at('[data-cap]');
  if (cap) return selectKey(S.sel, Number(cap.dataset.cap));
  const row = at('[data-profile]');
  if (row) return selectProfile(Number(row.dataset.profile));
  if (at('[data-header]')) return openHeader();
  const flagEl = at('[data-flag]');
  if (flagEl) S.menu = null;
  if (flagEl) return toggleFlag(Number(flagEl.dataset.group), flagEl.dataset.flag);
  const side = at('[data-side]');
  if (side) { const tab = tabOf(Number(side.dataset.group)); tab.side = side.dataset.side; return render({ focusEditor: true }); }
  const mode = at('[data-padmode]');
  if (mode) { S.padMode = mode.dataset.padmode; return render(); }
  const action = at('[data-action]')?.dataset.action;
  if (!action) {
    const group = at('[data-groupat]');
    if (group && Number(group.dataset.groupat) !== S.focus && !at('textarea')) focusGroup(Number(group.dataset.groupat));
    return;
  }
  const rect = at('[data-action]').getBoundingClientRect();
  const run = {
    reset: () => { localStorage.removeItem(SIZES_KEY); S = fresh(); render(); },
    'reset-sizes': () => { localStorage.removeItem(SIZES_KEY); S.sizes = { ...DEFAULT_SIZES, groups: S.groups.map(() => 1) }; applySizes(); },
    'add-profile': addProfile,
    save,
    deploy: deployDialog,
    'do-deploy': deploy,
    close: closeFloating,
    connect: () => { S.connected = !S.connected; toast(S.connected ? `Connected to ${COPY_NAME}. Opened its copy.` : 'Disconnected'); render(); },
    'room-device': () => { S.room = 'device'; render(); },
    rotate: () => { prof().landscape = !prof().landscape; render(); },
    problems: () => { S.problemsOpen = !S.problemsOpen; render(); },
    split: splitEditor,
    palette: () => openPalette(),
    'uh-users': () => { S.overlay = { kind: 'uh-users', x: rect.left, y: rect.bottom + 4 }; renderFloating(); },
    'uh-outline': () => { S.overlay = { kind: 'uh-outline', x: rect.left, y: rect.bottom + 4 }; renderFloating(); },
    'key-menu': () => { S.menu = { group: S.focus, x: Math.min(rect.left, innerWidth - 200), y: rect.bottom + 4 }; renderFloating(); },
    'remove-key': () => { const tab = tabOf(S.menu.group); S.menu = null; removeKey(tab); },
    'profile-settings': () => { S.overlay = { kind: 'profile-settings', profile: current().p, x: rect.left, y: rect.bottom + 4 }; renderFloating(); },
  }[action];
  run?.();
}

function onFocusIn(e) {
  const g = e.target.dataset?.group;
  if (e.target.classList?.contains('code') && Number(g) !== S.focus) {
    S.focus = Number(g);
    const t = current();
    if (t && !t.header) S.sel = S.profiles.findIndex((p) => p.name === t.p);
    $$('.group').forEach((el, i) => el.classList.toggle('focused', i === S.focus));
    const scrolls = $$('.nav .scroll').map((el) => el.scrollTop);
    $('.nav').outerHTML = navHtml();
    $$('.nav .scroll').forEach((el, i) => { el.scrollTop = scrolls[i] ?? 0; });
    paintCheck();
  }
}

function onInput(e) {
  const t = e.target;
  const g = Number(t.dataset.group ?? S.focus);
  if (t.classList.contains('code')) return onEdit(g);
  if (t.classList.contains('search')) { S.filter = t.value; return render({ focusSearch: true }); }
  if (t.closest('.palette')) {
    S.overlay.query = t.value; S.overlay.index = 0; renderFloating();
    const i = $('.palette input'); i.focus(); i.setSelectionRange(i.value.length, i.value.length);
    return;
  }
  const tab = tabOf(g);
  if (t.classList.contains('key-name')) { ensureKey(byName(tab.p), tab.slot).name = t.value; tab.preview = false; return onEdit(g); }
  if (t.classList.contains('color') && tab && !tab.header) { ensureKey(byName(tab.p), tab.slot).background = t.value; tab.preview = false; return onEdit(g); }
  if (t.dataset.pset) { byName(S.overlay.profile)[t.dataset.pset] = t.type === 'checkbox' ? t.checked : t.value; render(); }
}

function onChange() {}

/** Allow abort and Don't repeat are on/off buttons in a segmented group, like On press and On release. */
function toggleFlag(g, name) {
  const tab = tabOf(g);
  const key = ensureKey(byName(tab.p), tab.slot);
  key[name] = !key[name];
  tab.preview = false;
  render({ focusEditor: true });
}

function onKeyDown(e) {
  const mod = e.ctrlKey || e.metaKey;
  const key = e.key.toLowerCase();
  if (mod && key === 's') { e.preventDefault(); if (unsavedCount()) save(); return; }
  if (mod && key === 'k') { e.preventDefault(); openPalette(); return; }
  if (mod && key === 'p') { e.preventDefault(); openPalette('open'); return; }
  if (mod && e.key === '\\') { e.preventDefault(); splitEditor(); return; }
  if (mod && key === 'w') { e.preventDefault(); const gr = S.groups[S.focus]; if (gr.active >= 0) closeTab(S.focus, gr.active); return; }
  if (mod && /^[1-3]$/.test(e.key) && S.groups[Number(e.key) - 1]) { e.preventDefault(); focusGroup(Number(e.key) - 1); return; }
  if (mod && e.shiftKey && key === 'm') { e.preventDefault(); S.problemsOpen = !S.problemsOpen; render(); return; }
  const o = S.overlay;
  if (e.key === 'Escape' && (o || S.menu)) { closeFloating(); focusedCode()?.focus(); return; }
  if (o?.kind !== 'palette') return;
  const items = paletteItems(o.query);
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault();
    o.index = (o.index + (e.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length;
    renderFloating(); const i = $('.palette input'); i.focus(); i.setSelectionRange(i.value.length, i.value.length);
    $('.palette [aria-selected="true"]')?.scrollIntoView({ block: 'nearest' });
  } else if (e.key === 'Enter' && items[o.index]) { e.preventDefault(); runPaletteItem(items[o.index]); }
}

// Drags: a cap onto another cap moves the key; a tab onto another group's tab bar or editor moves the tab there;
// a cap onto an editor group opens that key there.
let drag = null;
document.addEventListener('dragstart', (e) => {
  const cap = e.target.closest?.('.cap');
  const tab = e.target.closest?.('[data-tabat]');
  if (cap) drag = { cap: Number(cap.dataset.cap) };
  else if (tab) { const [g, i] = tab.dataset.tabat.split(':').map(Number); drag = { g, i }; }
  if (drag) e.dataTransfer.effectAllowed = 'move';
});
document.addEventListener('dragover', (e) => {
  if (!drag) return;
  const group = e.target.closest?.('[data-groupat]');
  if ((drag.cap !== undefined && (e.target.closest?.('.cap') || group)) || (drag.g !== undefined && group)) {
    e.preventDefault();
    const right = group && rightEdge(group, e);
    $$('.group').forEach((el) => { el.classList.toggle('drop', el === group && !right); el.classList.toggle('drop-right', el === group && right); });
  }
});
/** The right third of a group, below its tab bar, splits; the rest opens or moves into the group. */
function rightEdge(group, e) {
  if (S.groups.length >= MAX_GROUPS || e.target.closest?.('.tabs')) return false;
  const r = group.getBoundingClientRect();
  return e.clientX > r.right - r.width / 3;
}
document.addEventListener('drop', (e) => {
  if (!drag) return;
  const cap = e.target.closest?.('.cap');
  const group = e.target.closest?.('[data-groupat]');
  e.preventDefault();
  const right = group && rightEdge(group, e);
  $$('.group').forEach((el) => el.classList.remove('drop', 'drop-right'));
  if (right) {
    const g = Number(group.dataset.groupat);
    const tab = drag.cap !== undefined ? { p: prof().name, slot: drag.cap, side: 'press' } : S.groups[drag.g].tabs[drag.i];
    const from = drag.cap !== undefined || (drag.g === g && S.groups[g].tabs.length === 1) ? null : drag;
    drag = null;
    return splitWith(tab, g, from);
  }
  if (drag.cap !== undefined && cap) moveKey(drag.cap, Number(cap.dataset.cap));
  else if (drag.cap !== undefined && group) { S.focus = Number(group.dataset.groupat); openTab({ p: prof().name, slot: drag.cap, side: 'press' }, { pin: true }); }
  else if (drag.g !== undefined && group) moveTab(drag.g, drag.i, Number(group.dataset.groupat));
  drag = null;
});
document.addEventListener('dragend', () => { drag = null; $$('.group').forEach((el) => el.classList.remove('drop', 'drop-right')); });
document.addEventListener('click', onClick);
document.addEventListener('dblclick', onDoubleClick);
document.addEventListener('focusin', onFocusIn);
document.addEventListener('input', onInput);
document.addEventListener('change', onChange);
document.addEventListener('keydown', onKeyDown);
render();
