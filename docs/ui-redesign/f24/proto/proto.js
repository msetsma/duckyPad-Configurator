// F24 D3 layout prototype. Throwaway: plain script, no build, opens from disk. Data: fixture.js (export-fixture.mjs).
// The owner's pick at gate 1 (2026-12-15): the Pad navigator, a profile list over the drawn pad beside the editor
// (Input Remapper, ZMK keymap-editor). Direction A (the script is the screen) with direction D (Device and Settings
// are separate rooms), and F8's Save and Deploy in the status bar. The panes resize by their splitters.
'use strict';

const F = window.FIXTURE;
const KNOWN = new Set(F.keywords);
const KNOB_FIRST = 20;
const KNOB_END = 26;
const SWITCHES = 20;
const COPY_NAME = 'duckyPad Pro (1A2B3C4D)';
const SIZES_KEY = 'f24sizes';
const DEFAULT_SIZES = { nav: 420, list: 260, problems: 180 };

const $ = (sel, root = document) => root.querySelector(sel);
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const clone = (v) => JSON.parse(JSON.stringify(v));

// ---------- state ----------

function snapshot(st) {
  return { profiles: clone(st.profiles), scripts: { ...st.scripts }, header: st.header };
}

function loadSizes() {
  try { return { ...DEFAULT_SIZES, ...JSON.parse(localStorage.getItem(SIZES_KEY) ?? '{}') }; } catch { return { ...DEFAULT_SIZES }; }
}

function fresh() {
  const st = {
    room: 'edit', profiles: clone(F.profiles), scripts: { ...F.scripts }, header: F.header,
    sel: 0, slot: null, tab: 'press', headerOpen: false, filter: '', padMode: 'real', connected: false,
    problemsOpen: true, sizes: loadSizes(), overlay: null, menu: null, toast: null, cursorLine: null,
  };
  st.saved = snapshot(st);
  st.deployed = snapshot(st);
  return st;
}

let S = fresh();

const prof = () => S.profiles[S.sel];
const keyAt = (p, slot) => p.keys.find((k) => k.slot === slot);
const isKnob = (slot) => slot >= KNOB_FIRST && slot < KNOB_END;
const scriptOf = (name, slot, tab) => S.scripts[`${name}:${slot}:${tab}`] ?? '';
const knobOf = (slot) => (slot - KNOB_FIRST < 3 ? 1 : 2);
const knobGlyph = (slot) => ['↻', '↺', '●'][(slot - KNOB_FIRST) % 3];
const KNOB_ACTIONS = ['turn right', 'turn left', 'push'];

function slotLabel(slot) {
  if (!isKnob(slot)) return `Key ${slot + 1}`;
  return `Knob ${knobOf(slot)} ${KNOB_ACTIONS[(slot - KNOB_FIRST) % 3]}`;
}

// ---------- checks, hints and marks ----------

/** The toy check of the fake core: the first word of each line must be a known word. */
function check(text) {
  const lines = text.split('\n');
  for (let i = 0; i < lines.length; i++) {
    const word = lines[i].trim().split(/\s+/)[0];
    if (word && !word.startsWith('//') && word !== 'REM' && !KNOWN.has(word)) return { ok: false, line: i + 1, text: `Unknown command: ${word}` };
  }
  return { ok: true, line: null, text: 'Code seems OK' };
}

function problems() {
  const out = [];
  S.profiles.forEach((p, pi) => {
    for (const k of p.keys) for (const tab of ['press', 'release']) {
      const c = check(scriptOf(p.name, k.slot, tab));
      if (!c.ok) out.push({ pi, slot: k.slot, tab, line: c.line, text: c.text });
    }
  });
  return out;
}

const MEDIA = { MK_VOLUP: 'Vol +', MK_VOLDOWN: 'Vol −', MK_MUTE: 'Mute', MK_PP: 'Play/Pause', MK_PLAY: 'Play', MK_NEXT: 'Next', MK_PREV: 'Prev', MK_STOP: 'Stop' };
const MODS = { CTRL: 'Ctrl', CONTROL: 'Ctrl', SHIFT: 'Shift', ALT: 'Alt', GUI: 'Win', WINDOWS: 'Win', COMMAND: 'Cmd', OPTION: 'Opt' };

/** A short reading of a script for the key cap and the knob list. */
function hint(text) {
  const lines = text.split('\n').map((l) => l.trim()).filter((l) => l && !l.startsWith('REM') && !l.startsWith('//'));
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

const unsavedProfiles = () => S.profiles.filter(profileChanged);
const unsavedCount = () => unsavedProfiles().length + (S.header !== S.saved.header ? 1 : 0);

function notDeployed() {
  return S.saved.profiles.filter((p) => {
    const old = S.deployed.profiles.find((q) => q.name === p.name);
    return !old || profileDigest(p, S.saved) !== profileDigest(old, S.deployed);
  });
}

// ---------- actions ----------

function selectProfile(pi) {
  S.sel = pi; S.slot = null; S.headerOpen = false; S.room = 'edit';
  render();
}

function selectKey(pi, slot, line = null, tab = 'press') {
  S.sel = pi; S.slot = slot; S.tab = tab; S.headerOpen = false; S.room = 'edit'; S.cursorLine = line;
  render({ focusEditor: true });
}

function openHeader() {
  S.headerOpen = true; S.slot = null; S.room = 'edit';
  render({ focusEditor: true });
}

function ensureKey(p, slot) {
  let k = keyAt(p, slot);
  if (!k) {
    k = { slot, name: '', label: '', background: p.bg_color, has_press_script: true, has_release_script: false };
    p.keys = [...p.keys, k];
  }
  return k;
}

function storeScript(text) {
  if (S.headerOpen) { S.header = text; return; }
  const p = prof();
  if (!keyAt(p, S.slot) && !text) return;
  ensureKey(p, S.slot);
  S.scripts = { ...S.scripts, [`${p.name}:${S.slot}:${S.tab}`]: text };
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

function copyKeyTo(slot, target) {
  const p = prof();
  const q = S.profiles[target];
  const k = keyAt(p, slot);
  if (!k) return;
  let dest = 0;
  while (dest < SWITCHES && keyAt(q, dest)) dest++;
  if (dest === SWITCHES) return toast(`${q.name} has no empty key.`);
  q.keys = [...q.keys, { ...clone(k), slot: dest }];
  for (const tab of ['press', 'release']) {
    const text = scriptOf(p.name, slot, tab);
    if (text) S.scripts = { ...S.scripts, [`${q.name}:${dest}:${tab}`]: text };
  }
  toast(`Copied to ${q.name}, ${slotLabel(dest)}`);
  render();
}

function removeKey(slot) {
  const p = prof();
  p.keys = p.keys.filter((k) => k.slot !== slot);
  const scripts = { ...S.scripts };
  for (const tab of ['press', 'release']) delete scripts[`${p.name}:${slot}:${tab}`];
  S.scripts = scripts;
  render();
}

function moveKey(from, to) {
  const p = prof();
  if (from === to) return;
  const a = keyAt(p, from);
  const b = keyAt(p, to);
  const scripts = { ...S.scripts };
  for (const tab of ['press', 'release']) {
    const [x, y] = [scripts[`${p.name}:${from}:${tab}`], scripts[`${p.name}:${to}:${tab}`]];
    delete scripts[`${p.name}:${from}:${tab}`]; delete scripts[`${p.name}:${to}:${tab}`];
    if (x !== undefined) scripts[`${p.name}:${to}:${tab}`] = x;
    if (y !== undefined) scripts[`${p.name}:${from}:${tab}`] = y;
  }
  p.keys = p.keys.map((k) => (k === a ? { ...k, slot: to } : k === b ? { ...k, slot: from } : k));
  S.scripts = scripts;
  S.slot = to;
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
  for (const s of F.snippets) items.push({ kind: 'Snippet', label: s.name, script: s.script });
  for (const [pi, p] of S.profiles.entries()) items.push({ kind: 'Open', label: `Open profile ${p.name}`, open: pi });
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
}

function insertAtCursor(text) {
  const ta = $('.code');
  if (!ta) { renderFloating(); return toast('Pick a key first.'); }
  const end = ta.value.indexOf('\n', ta.selectionEnd);
  const at = end === -1 ? ta.value.length : end;
  const before = ta.value.slice(0, at);
  const insert = (before && !before.endsWith('\n') ? '\n' : '') + text;
  ta.value = before + insert + ta.value.slice(at);
  ta.selectionStart = ta.selectionEnd = at + insert.length;
  renderFloating();
  ta.focus();
  onEdit();
}

// ---------- render: navigator ----------

const ICONS = {
  edit: '<svg viewBox="0 0 24 24"><path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M13 7l4 4"/></svg>',
  device: '<svg viewBox="0 0 24 24"><rect x="3" y="5" width="18" height="14" rx="2"/><path d="M7 9h2M11 9h2M7 13h2M11 13h2"/><circle cx="17" cy="10" r="1.5"/></svg>',
  settings: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1L7 17M17 7l2.1-2.1"/></svg>',
  plus: '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 5v14M5 12h14"/></svg>',
  more: '<svg viewBox="0 0 24 24" width="16" height="16" fill="currentColor"><circle cx="5" cy="12" r="1.6"/><circle cx="12" cy="12" r="1.6"/><circle cx="19" cy="12" r="1.6"/></svg>',
  rotate: '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M4 12a8 8 0 1 0 2.3-5.7"/><path d="M4 4v4h4"/></svg>',
};

function railHtml() {
  const b = (room, label) => `<button type="button" data-room="${room}" aria-label="${label}" title="${label}" ${S.room === room ? 'aria-current="page"' : ''}>${ICONS[room]}</button>`;
  return `<nav class="rail" aria-label="Rooms">${b('edit', 'Edit profiles')}${b('device', 'Device')}<div class="spacer"></div>${b('settings', 'Settings')}</nav>`;
}

function profileRowHtml(p, pi, errs) {
  return `<button type="button" class="row" data-profile="${pi}" ${pi === S.sel && !S.headerOpen ? 'aria-current="true"' : ''}>
    <span class="swatch" style="background:${esc(p.bg_color)}"></span><span class="name">${esc(p.name)}</span>
    ${errs ? `<span class="err" title="${errs} script errors">${errs}</span>` : ''}${profileChanged(p) ? '<span class="dot" title="Unsaved"></span>' : ''}</button>`;
}

function capHtml(p, slot) {
  const k = keyAt(p, slot);
  const text = scriptOf(p.name, slot, 'press');
  const bad = k && !check(text).ok;
  const colour = k ? `style="--c:${esc(k.background || p.bg_color)}"` : '';
  return `<button type="button" class="cap ${k ? '' : 'unset'} ${p.dim_unused ? 'dim' : ''}" draggable="${k ? 'true' : 'false'}" data-cap="${slot}" ${colour}
    ${slot === S.slot && !S.headerOpen ? 'aria-selected="true"' : ''} aria-label="${esc(slotLabel(slot))}${k ? `, ${esc(k.name)}` : ''}">
    <span class="face"><span class="slotn">${slot + 1}</span><span class="cn">${esc(k ? k.name || '' : '')}</span><span class="ch">${esc(k ? hint(text) : '')}</span></span>
    ${bad ? '<span class="err">!</span>' : keyChanged(p, slot) ? '<span class="dot"></span>' : ''}</button>`;
}

/** The case's right column, placed in key pitches as the app's PadSide draws it: USB-C, RE1 and RE2, the 128x128
 * OLED, the minus and plus buttons. A drawn knob picks its turn-right action. */
function sideHtml(p) {
  const on = (knob) => S.slot !== null && isKnob(S.slot) && knobOf(S.slot) === knob;
  const sub = S.slot !== null ? keyAt(p, S.slot)?.name || slotLabel(S.slot) : '';
  return `<div class="side">
    <span class="usb"></span>
    <button type="button" class="pad-knob k1" data-cap="20" aria-label="Knob 1" ${on(1) ? 'data-on' : ''}></button>
    <button type="button" class="pad-knob k2" data-cap="23" aria-label="Knob 2" ${on(2) ? 'data-on' : ''}></button>
    <span class="oled"><span class="oled-screen"><span class="oled-title">${esc(p.name)}</span><span class="oled-line">${esc(sub)}</span></span></span>
    <span class="hw minus" data-sign="−"></span><span class="hw plus" data-sign="+"></span></div>`;
}

function knobListHtml(p) {
  const group = (knob) => {
    const rows = [0, 1, 2].map((i) => {
      const slot = KNOB_FIRST + (knob - 1) * 3 + i;
      const k = keyAt(p, slot);
      const text = scriptOf(p.name, slot, 'press');
      return `<button type="button" class="row knob-row ${k ? '' : 'empty'}" data-cap="${slot}" ${slot === S.slot && !S.headerOpen ? 'aria-selected="true"' : ''}>
        <span class="num">${knobGlyph(slot)}</span><span class="name">${esc(k ? k.name || KNOB_ACTIONS[i] : KNOB_ACTIONS[i])}</span>
        <span class="hint">${esc(k ? hint(text) : '—')}</span>${keyChanged(p, slot) ? '<span class="dot"></span>' : ''}</button>`;
    }).join('');
    return `<div class="knob-group"><div class="knob-title">Knob ${knob} · ${knob === 1 ? 'upper' : 'lower'}</div>${rows}</div>`;
  };
  return `<div class="knob-list">${group(1)}${group(2)}</div>`;
}

function padHtml(p) {
  const caps = [...Array(SWITCHES).keys()].map((slot) => capHtml(p, slot)).join('');
  return `<div class="pad-area ${S.padMode} ${p.landscape ? 'landscape' : ''}">
    <div class="pad-wrap"><div class="device" role="group" aria-label="duckyPad Pro">
      <div class="keys">${caps}</div>${S.padMode === 'real' ? sideHtml(p) : ''}</div></div></div>${knobListHtml(p)}`;
}

function filtered() {
  const f = S.filter.trim().toLowerCase();
  return S.profiles.map((p, pi) => [p, pi]).filter(([p]) => !f || p.name.toLowerCase().includes(f));
}

function headerRowHtml() {
  return `<button type="button" class="row" data-header ${S.headerOpen ? 'aria-current="true"' : ''}>
    <span class="name">User header</span>${S.header !== S.saved.header ? '<span class="dot"></span>' : ''}</button>`;
}

function navHtml() {
  const p = prof();
  const errs = problems();
  const rows = filtered().map(([q, pi]) => profileRowHtml(q, pi, errs.filter((x) => x.pi === pi).length)).join('');
  const seg = (mode, label) => `<button type="button" data-padmode="${mode}" aria-pressed="${S.padMode === mode}">${label}</button>`;
  return `<aside class="nav" aria-label="Profiles and pad">
    <div class="nav-head"><h2>Profiles</h2><button type="button" class="icon-btn" data-action="add-profile" title="New profile">${ICONS.plus}</button></div>
    <input class="search" type="search" placeholder="Filter profiles" aria-label="Filter profiles" value="${esc(S.filter)}">
    <div class="scroll list">${headerRowHtml()}${rows}</div>
    <div class="split h" data-split="list" role="separator" aria-orientation="horizontal" aria-label="Resize the profile list" title="Drag to resize · double-click to reset"></div>
    <div class="scroll pad-pane">
      <div class="nav-head"><h2>${esc(p.name)}</h2>
        <button type="button" class="btn small" data-action="rotate" aria-pressed="${p.landscape}" title="Turn the pad a quarter to the left">${ICONS.rotate} Rotate</button>
        <span class="seg">${seg('real', 'Pad')}${seg('flat', 'Flat')}</span></div>
      ${padHtml(p)}</div></aside>`;
}

// ---------- render: editor and problems ----------

function stripHtml(p, k) {
  const seg = (tab, label) => `<button type="button" data-tab="${tab}" aria-pressed="${S.tab === tab}">${label}${scriptOf(p.name, S.slot, tab) ? '' : ' ∅'}</button>`;
  return `<div class="strip">
    <input class="key-name" aria-label="Key name" value="${esc(k?.name ?? '')}" placeholder="${esc(slotLabel(S.slot))}">
    <input class="color" type="color" aria-label="Key colour" value="${esc(k?.background ?? p.bg_color)}">
    <label class="toggle"><input type="checkbox" data-flag="allow_abort" ${k?.allow_abort ? 'checked' : ''}>Allow abort</label>
    <label class="toggle"><input type="checkbox" data-flag="dont_repeat" ${k?.dont_repeat ? 'checked' : ''}>Don't repeat</label>
    <span class="seg">${seg('press', 'On press')}${seg('release', 'On release')}</span>
    <span class="grow"></span>
    <button type="button" class="btn" data-action="palette">Add action<kbd>Ctrl K</kbd></button>
    <button type="button" class="icon-btn" data-action="key-menu" aria-label="Key actions">${ICONS.more}</button></div>`;
}

function problemsHtml() {
  const list = problems();
  return `<section class="problems ${S.problemsOpen ? 'open' : ''}" aria-label="Problems">
    <div class="problems-head">
      <button type="button" class="problems-toggle" data-action="problems" aria-expanded="${S.problemsOpen}">
        <span class="chev">${S.problemsOpen ? '▾' : '▸'}</span>Problems<span class="badge ${list.length ? 'bad' : ''}">${list.length}</span></button>
      <span class="check"></span></div>
    ${S.problemsOpen ? `<div class="scroll problems-list">${list.map((x) => `<button type="button" class="row problem" data-problem="${x.pi}:${x.slot}:${x.tab}:${x.line}">
      <span class="err">!</span><span class="name">${esc(x.text)}</span>
      <span class="where">${esc(S.profiles[x.pi].name)} › ${esc(slotLabel(x.slot))}${x.tab === 'release' ? ' (release)' : ''} · line ${x.line}</span></button>`).join('')
      || '<p class="none">No problems in any profile.</p>'}</div>` : ''}</section>`;
}

function editorHtml(title) {
  return `<div class="editor"><div class="gutter" aria-hidden="true"></div>
    <textarea class="code" spellcheck="false" aria-label="${esc(title)}" wrap="off"></textarea></div>`;
}

/** The editor over the Problems panel; a splitter between them sets the panel's height while it is open. */
function withProblems(top) {
  const split = S.problemsOpen
    ? '<div class="split h" data-split="problems" role="separator" aria-orientation="horizontal" aria-label="Resize the Problems panel" title="Drag to resize · double-click to reset"></div>' : '';
  return `<main class="main"><div class="main-top">${top}</div>${split}${problemsHtml()}</main>`;
}

function mainHtml() {
  const p = prof();
  if (S.headerOpen) return withProblems(`<div class="crumbs">User header · used by every profile that has USE_UH</div>${editorHtml('User header')}`);
  const crumbs = `<div class="crumbs"><button type="button" data-action="profile-settings" title="Profile settings">
    <span class="swatch" style="display:inline-block;width:9px;height:9px;border-radius:3px;background:${esc(p.bg_color)}"></span> ${esc(p.name)} ⚙</button>
    ${S.slot !== null ? `<span>›</span><span>${esc(slotLabel(S.slot))}</span>` : ''}</div>`;
  if (S.slot === null)
    return withProblems(`${crumbs}<div class="blank"><div><p>Pick a key or a knob on the pad.</p>
      <p>Ctrl K adds an action at the cursor · Ctrl P opens a profile · Ctrl S saves</p></div></div>`);
  return withProblems(`${crumbs}${stripHtml(p, keyAt(p, S.slot))}${editorHtml(`${slotLabel(S.slot)} ${S.tab === 'press' ? 'On press' : 'On release'} script`)}`);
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
    <section><h2>General</h2>
      ${row('Theme', 'Picked after the style step of D3', '<select><option>System</option><option>Dark</option><option>Light</option></select>')}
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
}

function render(opts = {}) {
  const scrolls = [...document.querySelectorAll('.nav .scroll, .problems-list')].map((el) => el.scrollTop);
  const room = S.room === 'device' ? deviceRoom() : S.room === 'settings' ? settingsRoom() : null;
  const split = '<div class="split v" data-split="nav" role="separator" aria-orientation="vertical" aria-label="Resize the pad column" title="Drag to resize · double-click to reset"></div>';
  $('#app').innerHTML = `<div class="body ${room ? 'room-full' : ''}">${railHtml()}${room ?? navHtml() + split + mainHtml()}</div>${statusHtml()}<div id="floating"></div>`;
  applySizes();
  document.querySelectorAll('.nav .scroll, .problems-list').forEach((el, i) => { el.scrollTop = scrolls[i] ?? 0; });
  fillEditor(opts.focusEditor);
  if (opts.focusSearch) { const s = $('.search'); s.focus(); s.setSelectionRange(s.value.length, s.value.length); }
  renderFloating();
  if (opts.focusEditor) $('.nav [aria-current="true"]')?.scrollIntoView({ block: 'nearest' });
}

function fillEditor(focus) {
  const ta = $('.code');
  if (!ta) return;
  ta.value = S.headerOpen ? S.header : scriptOf(prof().name, S.slot, S.tab);
  paintEditor();
  if (!focus) return;
  ta.focus();
  if (S.cursorLine) {
    const lines = ta.value.split('\n');
    const at = lines.slice(0, S.cursorLine - 1).join('\n').length + (S.cursorLine > 1 ? 1 : 0);
    ta.setSelectionRange(at, at + lines[S.cursorLine - 1].length);
    S.cursorLine = null;
  } else ta.setSelectionRange(ta.value.length, ta.value.length);
}

function paintEditor() {
  const ta = $('.code');
  const out = $('.check');
  if (!ta) { if (out) out.textContent = ''; return; }
  const c = check(ta.value);
  const n = ta.value.split('\n').length;
  $('.gutter').innerHTML = Array.from({ length: n }, (_, i) => (i + 1 === c.line ? `<span class="bad">${i + 1}</span>` : String(i + 1))).join('\n');
  ta.rows = n;
  ta.style.width = `${Math.max(20, ...ta.value.split('\n').map((l) => l.length)) + 4}ch`;
  out.textContent = c.ok ? `This script: ${c.text}` : `This script, line ${c.line}: ${c.text}`;
  out.className = `check ${c.ok ? '' : 'bad'}`;
}

/** After a keystroke: the editor keeps its element (and its undo); the navigator, Problems and status bar redraw. */
function onEdit() {
  storeScript($('.code').value);
  const scrolls = [...document.querySelectorAll('.nav .scroll, .problems-list')].map((el) => el.scrollTop);
  $('.nav').outerHTML = navHtml();
  $('.problems').outerHTML = problemsHtml();
  $('.status').outerHTML = statusHtml();
  document.querySelectorAll('.nav .scroll, .problems-list').forEach((el, i) => { el.scrollTop = scrolls[i] ?? 0; });
  paintEditor();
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
  } else if (o?.kind === 'profile-settings') {
    const p = prof();
    html += `<div class="scrim" data-scrim style="background:transparent"></div><div class="float popover" style="left:${o.x}px;top:${o.y}px" role="dialog" aria-label="Profile settings">
      <strong>${esc(p.name)}</strong>
      <label class="toggle">Background <input type="color" data-pset="bg_color" value="${esc(p.bg_color)}"></label>
      <label class="toggle"><input type="checkbox" data-pset="dim_unused" ${p.dim_unused ? 'checked' : ''}> Dim unused keys</label>
      <div class="actions" style="display:flex;gap:6px"><button type="button" class="btn">Rename…</button><button type="button" class="btn">Duplicate</button></div></div>`;
  }
  if (S.menu) {
    const others = S.profiles.map((p, i) => [p, i]).filter(([, i]) => i !== S.sel).slice(0, 10);
    html += `<div class="scrim" data-scrim style="background:transparent"></div><div class="float menu" style="left:${S.menu.x}px;top:${S.menu.y}px" role="menu">
      <div class="label">Copy to profile</div>${others.map(([p, i]) => `<button type="button" role="menuitem" data-copyto="${i}">${esc(p.name)}</button>`).join('')}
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

function startSplit(e, el) {
  const split = SPLITS[el.dataset.split];
  const start = split.axis === 'x' ? e.clientX : e.clientY;
  const from = S.sizes[split.key];
  el.setPointerCapture(e.pointerId);
  el.classList.add('dragging');
  document.body.classList.add(split.axis === 'x' ? 'resizing-x' : 'resizing-y');
  const move = (ev) => {
    const delta = (split.axis === 'x' ? ev.clientX : ev.clientY) - start;
    S.sizes = { ...S.sizes, [split.key]: Math.round(Math.min(split.max(), Math.max(split.min, from + (split.invert ? -delta : delta)))) };
    applySizes();
  };
  const up = () => {
    el.removeEventListener('pointermove', move);
    el.classList.remove('dragging');
    document.body.classList.remove('resizing-x', 'resizing-y');
    localStorage.setItem(SIZES_KEY, JSON.stringify(S.sizes));
  };
  el.addEventListener('pointermove', move);
  el.addEventListener('pointerup', up, { once: true });
}

document.addEventListener('pointerdown', (e) => {
  const el = e.target.closest?.('[data-split]');
  if (el && e.button === 0) { e.preventDefault(); startSplit(e, el); }
});
document.addEventListener('dblclick', (e) => {
  const el = e.target.closest?.('[data-split]');
  if (!el) return;
  const key = SPLITS[el.dataset.split].key;
  S.sizes = { ...S.sizes, [key]: DEFAULT_SIZES[key] };
  localStorage.setItem(SIZES_KEY, JSON.stringify(S.sizes));
  applySizes();
});

// ---------- events ----------

function closeFloating() {
  S.overlay = null; S.menu = null;
  renderFloating();
}

function onClick(e) {
  const t = e.target;
  const at = (sel) => t.closest(sel);
  if (at('[data-scrim]') && t === at('[data-scrim]')) return closeFloating();
  const item = at('[data-item]');
  if (item) return runPaletteItem(paletteItems(S.overlay.query)[Number(item.dataset.item)]);
  const copyto = at('[data-copyto]');
  if (copyto) { S.menu = null; return copyKeyTo(S.slot, Number(copyto.dataset.copyto)); }
  const room = at('[data-room]');
  if (room) { S.room = room.dataset.room; return render(); }
  const problem = at('[data-problem]');
  if (problem) {
    const [pi, slot, tab, line] = problem.dataset.problem.split(':');
    return selectKey(Number(pi), Number(slot), Number(line), tab);
  }
  const cap = at('[data-cap]');
  if (cap) return selectKey(S.sel, Number(cap.dataset.cap));
  const row = at('[data-profile]');
  if (row) return selectProfile(Number(row.dataset.profile));
  if (at('[data-header]')) return openHeader();
  const tab = at('[data-tab]');
  if (tab) { S.tab = tab.dataset.tab; return render({ focusEditor: true }); }
  const mode = at('[data-padmode]');
  if (mode) { S.padMode = mode.dataset.padmode; return render(); }
  const action = at('[data-action]')?.dataset.action;
  if (!action) return;
  const rect = at('[data-action]').getBoundingClientRect();
  const run = {
    reset: () => { localStorage.removeItem(SIZES_KEY); S = fresh(); render(); },
    'reset-sizes': () => { localStorage.removeItem(SIZES_KEY); S.sizes = { ...DEFAULT_SIZES }; applySizes(); },
    'add-profile': addProfile,
    save,
    deploy: deployDialog,
    'do-deploy': deploy,
    close: closeFloating,
    connect: () => { S.connected = !S.connected; toast(S.connected ? `Connected to ${COPY_NAME}. Opened its copy.` : 'Disconnected'); render(); },
    'room-device': () => { S.room = 'device'; render(); },
    rotate: () => { prof().landscape = !prof().landscape; render(); },
    problems: () => { S.problemsOpen = !S.problemsOpen; render({ focusEditor: false }); },
    palette: () => openPalette(),
    'key-menu': () => { S.menu = { x: Math.min(rect.left, innerWidth - 200), y: rect.bottom + 4 }; renderFloating(); },
    'remove-key': () => { S.menu = null; removeKey(S.slot); },
    'profile-settings': () => { S.overlay = { kind: 'profile-settings', x: rect.left, y: rect.bottom + 4 }; renderFloating(); },
  }[action];
  run?.();
}

function onInput(e) {
  const t = e.target;
  if (t.classList.contains('code')) return onEdit();
  if (t.classList.contains('search')) { S.filter = t.value; return render({ focusSearch: true }); }
  if (t.closest('.palette')) {
    S.overlay.query = t.value; S.overlay.index = 0; renderFloating();
    const i = $('.palette input'); i.focus(); i.setSelectionRange(i.value.length, i.value.length);
    return;
  }
  const p = prof();
  if (t.classList.contains('key-name')) { ensureKey(p, S.slot).name = t.value; return onEdit(); }
  if (t.classList.contains('color') && S.slot !== null) { ensureKey(p, S.slot).background = t.value; return onEdit(); }
  if (t.dataset.pset) { p[t.dataset.pset] = t.type === 'checkbox' ? t.checked : t.value; render(); }
}

function onChange(e) {
  const t = e.target;
  if (t.dataset.flag) { ensureKey(prof(), S.slot)[t.dataset.flag] = t.checked; onEdit(); }
}

function onKeyDown(e) {
  const mod = e.ctrlKey || e.metaKey;
  if (mod && e.key.toLowerCase() === 's') { e.preventDefault(); if (unsavedCount()) save(); return; }
  if (mod && e.key.toLowerCase() === 'k') { e.preventDefault(); openPalette(); return; }
  if (mod && e.key.toLowerCase() === 'p') { e.preventDefault(); openPalette('open'); return; }
  if (mod && e.shiftKey && e.key.toLowerCase() === 'm') { e.preventDefault(); S.problemsOpen = !S.problemsOpen; render(); return; }
  const o = S.overlay;
  if (e.key === 'Escape' && (o || S.menu)) { closeFloating(); $('.code')?.focus(); return; }
  if (o?.kind !== 'palette') return;
  const items = paletteItems(o.query);
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault();
    o.index = (o.index + (e.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length;
    renderFloating(); const i = $('.palette input'); i.focus(); i.setSelectionRange(i.value.length, i.value.length);
    $('.palette [aria-selected="true"]')?.scrollIntoView({ block: 'nearest' });
  } else if (e.key === 'Enter' && items[o.index]) { e.preventDefault(); runPaletteItem(items[o.index]); }
}

let dragFrom = null;
document.addEventListener('dragstart', (e) => { const c = e.target.closest?.('.cap'); if (c) dragFrom = Number(c.dataset.cap); });
document.addEventListener('dragover', (e) => { if (dragFrom !== null && e.target.closest?.('.cap')) e.preventDefault(); });
document.addEventListener('drop', (e) => {
  const c = e.target.closest?.('.cap');
  if (c && dragFrom !== null) { e.preventDefault(); moveKey(dragFrom, Number(c.dataset.cap)); }
  dragFrom = null;
});
document.addEventListener('click', onClick);
document.addEventListener('input', onInput);
document.addEventListener('change', onChange);
document.addEventListener('keydown', onKeyDown);
render();
