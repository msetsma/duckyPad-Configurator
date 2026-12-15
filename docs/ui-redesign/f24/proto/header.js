// F24 D3 prototype: the user header. Loads before proto.js and shares its globals (S, check, render, openTab ...);
// every function here runs only after proto.js has loaded.
//
// The user header (user_header.txt) is shared duckyScript: a key pulls it in with a USE_UH line. Six parts:
//   1. a card of its own at the top of the navigator: what it holds, who uses it, whether it is OK;
//   2. its tab: a tinted top row with "Used by N keys", New function and New define, and an outline of every
//      DEFINE and FUN, with the functions no key calls marked unused;
//   3. links from key scripts: a bar under the key strip opens the header beside the key, offers "Add USE_UH" when
//      a key calls a header function without it, and Ctrl+click on a header name opens its definition;
//   4. Ctrl+K lists the header's functions and defines, and adds USE_UH when it inserts one;
//   5. a header error shows once in Problems; the keys that use the header get a quieter mark that points to it;
//   6. an empty header explains itself, offers an example, and says it is not written to the pad.
'use strict';

const UH_LINE = /^\s*USE_UH\s*$/m;
const UH_EXAMPLE = [
  'REM Shared code: a key gets it with a USE_UH line.',
  'DEFINE $GREETING Hello there',
  '',
  'FUN SAY_HELLO()',
  '  STRINGLN $GREETING',
  'END_FUN',
].join('\n');

/** The header's defines and functions, with their 1-based lines. */
function headerInfo(text = S.header) {
  const defines = [];
  const fns = [];
  text.split('\n').forEach((raw, i) => {
    const d = /^\s*DEFINE\s+(\S+)\s*(.*)$/.exec(raw);
    if (d) defines.push({ name: d[1], value: d[2], line: i + 1 });
    const f = /^\s*(?:FUN|FUNCTION)\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(/.exec(raw);
    if (f) fns.push({ name: f[1], line: i + 1 });
  });
  return { defines, fns, fnNames: new Set(fns.map((f) => f.name)) };
}

const usesHeader = (script) => UH_LINE.test(script);

/** Every key script, as { pi, slot, side, text }. */
function allScripts() {
  const out = [];
  S.profiles.forEach((p, pi) => {
    for (const k of p.keys) for (const side of ['press', 'release']) {
      const text = scriptOf(p.name, k.slot, side);
      if (text) out.push({ pi, slot: k.slot, side, text });
    }
  });
  return out;
}

/** The keys whose script has USE_UH, one entry per key (press or release). */
function headerUsers() {
  const seen = new Map();
  for (const s of allScripts()) if (usesHeader(s.text)) seen.set(`${s.pi}:${s.slot}`, s);
  return [...seen.values()];
}

/** How many key scripts name `name` (a function call NAME() or a define). */
function usageCount(name, isFn) {
  const re = isFn ? new RegExp(`\\b${name}\\s*\\(`) : new RegExp(`(^|[^\\w$])${name.replace(/\$/g, '\\$')}\\b`);
  return allScripts().filter((s) => re.test(s.text)).length;
}

/** The header's own check: an empty header is fine (it is not written to the pad). */
const headerCheck = () => (S.header.trim() ? check(S.header, true) : { ok: true, line: null, text: 'Empty' });

/** Whether a key script inherits an error from the header it uses. */
function headerIssue(script) {
  if (!usesHeader(script)) return null;
  const c = headerCheck();
  return c.ok ? null : c;
}

/** The first header function a script calls without USE_UH, or null. */
function missingUseUh(script) {
  if (usesHeader(script)) return null;
  const names = headerInfo().fnNames;
  for (const m of script.matchAll(/\b([A-Za-z_][A-Za-z0-9_]*)\s*\(\s*\)/g)) if (names.has(m[1])) return m[1];
  return null;
}

// ---------- 1. the navigator card ----------

function headerCardHtml() {
  const info = headerInfo();
  const empty = !S.header.trim();
  const c = headerCheck();
  const users = headerUsers().length;
  const changed = S.header !== S.saved.header;
  const open = current()?.header;
  const summary = empty ? 'Shared code your keys can use'
    : `${info.defines.length} define${info.defines.length === 1 ? '' : 's'} · ${info.fns.length} function${info.fns.length === 1 ? '' : 's'} · used by ${users} key${users === 1 ? '' : 's'}`;
  const state = empty ? '' : c.ok ? '<span class="uh-state ok" title="The header checks OK"></span>'
    : `<span class="uh-state bad" title="Line ${c.line}: ${esc(c.text)}"></span>`;
  return `<button type="button" class="uh-card ${open ? 'open' : ''}" data-header aria-current="${Boolean(open)}">
    <span class="uh-icon" aria-hidden="true">{ }</span>
    <span class="uh-text"><span class="uh-title">User header${changed ? ' <span class="dot" title="Unsaved"></span>' : ''}</span>
      <span class="uh-sum">${summary}</span></span>
    ${empty ? '<span class="btn small">Add</span>' : state}</button>`;
}

// ---------- 2 and 6. the header's tab ----------

function usersButtonHtml(g) {
  const n = headerUsers().length;
  return `<button type="button" class="btn small uh-users" data-action="uh-users" data-group="${g}" title="The keys with a USE_UH line">${two(`Used by ${n} key${n === 1 ? '' : 's'}`, `${n} key${n === 1 ? '' : 's'}`)} ▾</button>`;
}

function headerStripHtml(g) {
  return `<div class="strip uh-strip">${usersButtonHtml(g)}
    <button type="button" class="btn small uh-outline-btn" data-action="uh-outline" data-group="${g}">Outline ▾</button>
    <span class="grow"></span>
    <button type="button" class="btn small" data-uhnew="fn" data-group="${g}" title="Insert a new function at the cursor">${ICONS.plus}${two('New function', 'Function')}</button>
    <button type="button" class="btn small" data-uhnew="define" data-group="${g}" title="Insert a new define at the cursor">${ICONS.plus}${two('New define', 'Define')}</button></div>`;
}

function outlineItemsHtml() {
  const info = headerInfo();
  if (!info.defines.length && !info.fns.length) return '<p class="uh-none">No defines or functions yet.</p>';
  const defines = info.defines.map((d) => `<button type="button" class="row uh-item" data-uhline="${d.line}">
    <span class="uh-kind">=</span><span class="name">${esc(d.name)}</span><span class="hint">${esc(d.value)}</span></button>`).join('');
  const fns = info.fns.map((f) => {
    const n = usageCount(f.name, true);
    return `<button type="button" class="row uh-item ${n ? '' : 'unused'}" data-uhline="${f.line}" title="${n ? `Called by ${n} key script${n === 1 ? '' : 's'}` : 'No key calls this function'}">
      <span class="uh-kind">ƒ</span><span class="name">${esc(f.name)}()</span><span class="hint">${n ? `${n} use${n === 1 ? '' : 's'}` : 'unused'}</span></button>`;
  }).join('');
  return `${info.defines.length ? `<div class="uh-group">Defines</div>${defines}` : ''}${info.fns.length ? `<div class="uh-group">Functions</div>${fns}` : ''}`;
}

function outlineHtml(g) {
  return `<aside class="uh-outline" data-outline="${g}" aria-label="Header outline"><div class="uh-group-head">Outline</div>${outlineItemsHtml()}</aside>`;
}

function headerEmptyHtml() {
  if (S.header.trim()) return '';
  return `<div class="uh-empty"><p><strong>Code every key can share.</strong> Put defines and functions here, then add a
    <code>USE_UH</code> line to a key to use them.</p>
    <p class="uh-note">An empty header is not written to the pad.</p>
    <button type="button" class="btn small primary" data-uhexample>Insert an example</button></div>`;
}

function headerBodyHtml(g) {
  return `<div class="crumbs"><span class="crumb-key">User header</span><span>·</span><span>shared code for keys with USE_UH</span></div>
    ${headerStripHtml(g)}<div data-uhempty="${g}">${headerEmptyHtml()}</div>
    <div class="uh-body"><div class="editor"><div class="gutter" data-group="${g}" aria-hidden="true"></div>
      <textarea class="code" data-group="${g}" spellcheck="false" aria-label="User header" wrap="off"></textarea></div>${outlineHtml(g)}</div>`;
}

// ---------- 3 and 5. the bar in a key's tab ----------

function uhBarHtml(g, t) {
  const script = scriptOf(t.p, t.slot, t.side);
  const missing = missingUseUh(script);
  const issue = headerIssue(script);
  let inner = '';
  if (missing) {
    inner = `<span class="uh-msg"><code>${esc(missing)}()</code> is in the user header, and this script has no <code>USE_UH</code> line.</span>
      <button type="button" class="btn small primary" data-uhfix data-group="${g}">Add USE_UH</button>`;
  } else if (issue) {
    inner = `<span class="uh-msg bad">The user header has an error on line ${issue.line}: ${esc(issue.text)}. This key uses it.</span>
      <button type="button" class="btn small" data-uhopen="${issue.line}">Open the header</button>`;
  } else if (usesHeader(script)) {
    inner = `<button type="button" class="uh-chip" data-uhopen="0" title="Open the header beside this key · Ctrl+click a header name to go to it">{ } Uses the user header ↗</button>`;
  }
  return `<div class="uh-bar ${inner ? '' : 'none'} ${missing || issue ? 'warn' : ''}" data-uhbar="${g}">${inner}</div>`;
}

/** After an edit: the parts of every group that depend on the header or on USE_UH lines. */
function refreshHeaderBits() {
  S.groups.forEach((_, g) => {
    const t = tabOf(g);
    const bar = $(`[data-uhbar="${g}"]`);
    if (bar && t && !t.header) bar.outerHTML = uhBarHtml(g, t);
    const outline = $(`[data-outline="${g}"]`);
    if (outline) outline.outerHTML = outlineHtml(g);
    const empty = $(`[data-uhempty="${g}"]`);
    if (empty) empty.innerHTML = headerEmptyHtml();
    const users = $(`[data-groupat="${g}"] .uh-users`);
    if (users) users.outerHTML = usersButtonHtml(g);
  });
}

/** Focuses the header's tab where it is already open; false when no group has it. One header tab is enough. */
function focusHeaderTab(line = 0) {
  const where = S.groups.findIndex((gr) => gr.tabs.some((t) => t.header));
  if (where < 0) return false;
  S.focus = where;
  S.groups[where].active = S.groups[where].tabs.findIndex((t) => t.header);
  S.cursor = { group: where, line: line || null };
  render({ focusEditor: true });
  return true;
}

/** Opens the header beside the focused key (or focuses it where it is open), with the cursor on `line`. */
function openHeaderBeside(line = 0) {
  if (focusHeaderTab(line)) return;
  if (S.groups.length < MAX_GROUPS && roomToSplit() && current()) {
    S.cursor = { group: S.focus + 1, line: line || null };
    return splitWith({ header: true }, S.focus, null);
  }
  openTab({ header: true }, { pin: true, line: line || null });
}

/** Adds a USE_UH line at the top of the script in group g. */
function addUseUh(g) {
  const ta = $(`.code[data-group="${g}"]`);
  if (!ta || usesHeader(ta.value)) return;
  const at = ta.selectionStart;
  ta.value = `USE_UH\n${ta.value}`;
  ta.setSelectionRange(at + 7, at + 7);
  onEdit(g);
}

/** Ctrl+click in a script: the header name under the caret opens the header beside, on its definition. */
function goToDefinition(ta) {
  const text = ta.value;
  let a = ta.selectionStart;
  let b = a;
  while (a > 0 && /[\w$]/.test(text[a - 1])) a--;
  while (b < text.length && /[\w$]/.test(text[b])) b++;
  const word = text.slice(a, b);
  if (!word) return false;
  const info = headerInfo();
  const hit = info.fns.find((f) => f.name === word) ?? info.defines.find((d) => d.name === word);
  if (!hit) return false;
  openHeaderBeside(hit.line);
  return true;
}

// ---------- 4. Ctrl+K ----------

function headerPaletteItems() {
  const info = headerInfo();
  return [
    ...info.fns.map((f) => ({ kind: 'Header', label: `${f.name}()`, script: `${f.name}()`, uh: true })),
    ...info.defines.map((d) => ({ kind: 'Header', label: `${d.name} (${d.value})`, script: `STRING ${d.name}`, uh: true })),
  ];
}

// ---------- floating lists and clicks ----------

function headerFloatingHtml(o) {
  if (o.kind === 'uh-users') {
    const users = headerUsers();
    const byProfile = new Map();
    for (const u of users) byProfile.set(u.pi, [...(byProfile.get(u.pi) ?? []), u]);
    const rows = [...byProfile.entries()].map(([pi, list]) => `<div class="label">${esc(S.profiles[pi].name)}</div>${list.map((u) => {
      const k = keyAt(S.profiles[pi], u.slot);
      return `<button type="button" role="menuitem" data-uhkey="${pi}:${u.slot}:${u.side}">${esc(k?.name || slotLabel(u.slot))} <span class="hint">${esc(slotLabel(u.slot))}</span></button>`;
    }).join('')}`).join('');
    return `<div class="scrim" data-scrim style="background:transparent"></div><div class="float menu uh-menu" style="left:${o.x}px;top:${o.y}px" role="menu">
      ${rows || '<div class="label">No key has a USE_UH line yet.</div>'}</div>`;
  }
  if (o.kind === 'uh-outline') {
    return `<div class="scrim" data-scrim style="background:transparent"></div><div class="float menu uh-menu" style="left:${o.x}px;top:${o.y}px" role="menu">${outlineItemsHtml()}</div>`;
  }
  return '';
}

/** Header clicks; true when handled. Runs before proto.js's own click handling. */
function onHeaderClick(e) {
  const t = e.target;
  const at = (sel) => t.closest(sel);
  if (t.classList?.contains('code') && (e.ctrlKey || e.metaKey)) return goToDefinition(t);
  const line = at('[data-uhline]');
  if (line) {
    S.overlay = null;
    const n = Number(line.dataset.uhline);
    const g = S.groups.findIndex((_, i) => tabOf(i)?.header);
    if (g >= 0) { S.focus = g; S.cursor = { group: g, line: n }; render({ focusEditor: true }); } else openHeaderBeside(n);
    return true;
  }
  const key = at('[data-uhkey]');
  if (key) {
    const [pi, slot, side] = key.dataset.uhkey.split(':');
    S.overlay = null;
    selectKey(Number(pi), Number(slot), null, side);
    return true;
  }
  const open = at('[data-uhopen]');
  if (open) { openHeaderBeside(Number(open.dataset.uhopen)); return true; }
  const fix = at('[data-uhfix]');
  if (fix) { addUseUh(Number(fix.dataset.group)); return true; }
  const neu = at('[data-uhnew]');
  if (neu) {
    S.focus = Number(neu.dataset.group);
    insertAtCursor(neu.dataset.uhnew === 'fn' ? 'FUN NEW_FUNCTION()\n  STRING hello\nEND_FUN' : 'DEFINE $NEW_NAME value');
    return true;
  }
  if (at('[data-uhexample]')) {
    const g = S.groups.findIndex((_, i) => tabOf(i)?.header);
    S.header = UH_EXAMPLE;
    if (g >= 0) S.groups[g].tabs[S.groups[g].active].preview = false;
    render({ focusEditor: true });
    return true;
  }
  return false;
}
