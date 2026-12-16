#!/usr/bin/env node
// Drive the real duckyPad Configurator desktop app (Tauri shell + Python core) for verification, on Windows.
//
//   node .claude/skills/verify-duckypad-app/scripts/dpv.mjs launch
//   node .claude/skills/verify-duckypad-app/scripts/dpv.mjs doctor
//   node .claude/skills/verify-duckypad-app/scripts/dpv.mjs drive <script.mjs>
//   node .claude/skills/verify-duckypad-app/scripts/dpv.mjs cleanup
//
// launch builds the debug shell, starts Vite on 5173 and the shell with WebView2's remote debugging port,
// waits until the page shows the core's state, and writes .verify-runs/current.json. Every run has its own
// folder .verify-runs/<run id>/ (evidence/ and logs/ survive cleanup; seed/, home/ and webview/ do not).
import { execFileSync, spawn } from 'node:child_process';
import { cpSync, existsSync, mkdirSync, openSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import net from 'node:net';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
export const REPO = resolve(HERE, '../../../..');
const APP = join(REPO, 'app');
const RUNS = join(REPO, '.verify-runs');
const CURRENT = join(RUNS, 'current.json');
const VITE_PORT = 5173; // fixed by tauri.conf.json devUrl, compiled into the debug shell
const CDP_PORT = Number(process.env.DPV_CDP_PORT ?? 9517);
const EXE = join(APP, 'src-tauri', 'target', 'debug', 'duckypad-configurator.exe');
// The owner's real app-data folder. The run's core never writes it (core_home/sitecustomize.py moves the
// core's home); launch lists it and cleanup reports anything new there, so a broken redirect is caught.
const OWNER_APP_DATA = join(process.env.APPDATA ?? '', 'dekuNukem', 'duckypad_config');
const APP_DATA_REL = join('AppData', 'Roaming', 'dekuNukem', 'duckypad_config');
const WATCHED = ['profile_backups', 'snippets'];
const FIXTURES = join(REPO, 'tests', 'fixtures', 'profile', 'trees');
const SEEDS = ['dp20_typical', 'pro_typical'];

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const log = (...a) => console.log('[dpv]', ...a);

function ps(script) {
  return execFileSync('powershell.exe', ['-NoProfile', '-NonInteractive', '-Command', script], { encoding: 'utf8' }).trim();
}

function alive(pid) {
  if (!pid) return false;
  try {
    process.kill(pid, 0);
    return true;
  } catch {
    return false;
  }
}

function portFree(port) {
  return new Promise((ok) => {
    const s = net.createServer();
    s.once('error', () => ok(false));
    s.once('listening', () => s.close(() => ok(true)));
    s.listen(port, '127.0.0.1');
  });
}

async function waitFor(what, fn, timeoutMs) {
  const end = Date.now() + timeoutMs;
  for (;;) {
    try {
      const v = await fn();
      if (v) return v;
    } catch { /* not yet */ }
    if (Date.now() > end) throw new Error(`timed out after ${timeoutMs} ms waiting for ${what}`);
    await sleep(500);
  }
}

/** Processes that look like a duckyPad app or core this run did not start. */
function strangers() {
  const out = ps(
    "Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'duckypad-configurator.exe' -or $_.Name -like 'duckyPad Configurator*' -or ($_.Name -match '^(python|pythonw|uv|duckypad_core)(\\.exe)?$' -and $_.CommandLine -like '*duckypad_core*') } | ForEach-Object { \"$($_.ProcessId) $($_.Name)\" }",
  );
  return out ? out.split(/\r?\n/) : [];
}

function descendants(pid) {
  const out = ps(
    `$all = Get-CimInstance Win32_Process | Select-Object ProcessId,ParentProcessId,Name,CommandLine; $q = @(${pid}); $r = @(); while ($q.Count) { $p = $q[0]; $q = $q[1..$q.Length]; foreach ($c in $all | Where-Object { $_.ParentProcessId -eq $p }) { $r += $c; $q += $c.ProcessId } }; $r | ForEach-Object { "$($_.ProcessId)|$($_.Name)|$($_.CommandLine)" }`,
  );
  return out ? out.split(/\r?\n/).map((l) => { const [p, name, cmd] = l.split('|'); return { pid: Number(p), name, cmd }; }) : [];
}

function listWatched() {
  const out = {};
  for (const d of WATCHED) {
    const p = join(OWNER_APP_DATA, d);
    out[d] = existsSync(p) ? readdirSync(p) : [];
  }
  return out;
}

export function playwright() {
  return createRequire(join(APP, 'package.json'))('@playwright/test');
}

export function readState() {
  if (!existsSync(CURRENT)) throw new Error('no current run: run `dpv.mjs launch` first');
  return JSON.parse(readFileSync(CURRENT, 'utf8'));
}

/** The app's page over CDP. */
export async function attach() {
  const st = readState();
  const browser = await playwright().chromium.connectOverCDP(`http://127.0.0.1:${st.cdpPort}`);
  const page = browser.contexts().flatMap((c) => c.pages()).find((p) => p.url().startsWith(`http://localhost:${VITE_PORT}`));
  if (!page) throw new Error('no app page on the CDP port');
  return { browser, page, st };
}

async function launch() {
  if (process.platform !== 'win32') throw new Error('Windows only: WebView2 is the only Tauri webview with CDP');
  if (existsSync(CURRENT)) {
    const old = JSON.parse(readFileSync(CURRENT, 'utf8'));
    if (alive(old.appPid) || alive(old.vitePid)) throw new Error(`run ${old.runId} is still up: run cleanup first`);
    log(`stale ${CURRENT} from run ${old.runId}; its processes are gone, replacing it`);
  }
  const others = strangers();
  if (others.length) throw new Error(`a duckyPad app or core is already running (not ours), refusing:\n  ${others.join('\n  ')}`);
  if (!(await portFree(VITE_PORT))) throw new Error(`port ${VITE_PORT} is taken (another checkout's pnpm dev?)`);
  if (!(await portFree(CDP_PORT))) throw new Error(`CDP port ${CDP_PORT} is taken; set DPV_CDP_PORT`);
  if (!existsSync(join(APP, 'node_modules'))) throw new Error('app/node_modules missing: run `corepack pnpm install` in app/');

  const runId = new Date().toISOString().replace(/[:.]/g, '-');
  const dir = join(RUNS, runId);
  const sub = (n) => { const p = join(dir, n); mkdirSync(p, { recursive: true }); return p; };
  const [evidence, logs, seed, home, webview] = ['evidence', 'logs', 'seed', 'home', 'webview'].map(sub);
  for (const s of SEEDS) cpSync(join(FIXTURES, s), join(seed, s), { recursive: true });
  const before = listWatched();

  log('cargo build (debug shell)');
  execFileSync('cargo', ['build'], { cwd: join(APP, 'src-tauri'), stdio: ['ignore', openSync(join(logs, 'cargo.log'), 'w'), openSync(join(logs, 'cargo.log'), 'a')] });

  log(`vite on ${VITE_PORT}`);
  const viteOut = openSync(join(logs, 'vite.log'), 'w');
  const vite = spawn(process.execPath, ['node_modules/vite/bin/vite.js', '--port', String(VITE_PORT), '--strictPort'], {
    cwd: APP, detached: true, stdio: ['ignore', viteOut, viteOut], windowsHide: true,
  });
  vite.unref();
  await waitFor('vite', async () => (await fetch(`http://localhost:${VITE_PORT}/`)).ok, 60_000);

  log('shell + core');
  const appOut = openSync(join(logs, 'app.log'), 'w');
  const app = spawn(EXE, [], {
    cwd: APP,
    detached: true,
    stdio: ['ignore', appOut, appOut],
    env: {
      ...process.env,
      WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS: `--remote-debugging-port=${CDP_PORT}`,
      WEBVIEW2_USER_DATA_FOLDER: webview, // page localStorage: theme, backups to keep, library root, Save preview
      // Only the core reads these (sitecustomize): its app data and ~/.duckypad_config go to the run's home/.
      PYTHONPATH: [join(HERE, 'core_home'), process.env.PYTHONPATH].filter(Boolean).join(';'),
      DPV_CORE_HOME: home,
      DUCKYPAD_BACKUP_KEEP: '9999', // never prune the owner's backups in the shared app-data folder
    },
  });
  app.unref();
  const state = { runId, dir, evidence, logs, seed, home, appPid: app.pid, vitePid: vite.pid, cdpPort: CDP_PORT, appData: join(home, APP_DATA_REL), ownerAppData: OWNER_APP_DATA, before };
  writeFileSync(CURRENT, JSON.stringify(state, null, 2));

  await waitFor('CDP', async () => (await fetch(`http://127.0.0.1:${CDP_PORT}/json/version`)).ok, 90_000);
  const { browser, page } = await waitFor('app page', () => attach(), 30_000);
  await page.getByTestId('status').waitFor({ timeout: 60_000 });
  await waitFor('core state in the status bar', async () => /Not connected|connected|Local folder/.test(await page.getByTestId('status').innerText()), 60_000);
  const core = descendants(app.pid).find((p) => /duckypad_core/.test(p.cmd ?? '') && /python/i.test(p.name));
  state.corePid = core?.pid ?? null;
  writeFileSync(CURRENT, JSON.stringify(state, null, 2));
  await browser.close(); // disconnects CDP only; the app keeps running
  log(`ready: run ${runId}`);
  log(`seed trees: ${SEEDS.map((s) => join(seed, s)).join(', ')}`);
  log(`evidence: ${evidence}`);
}

async function doctor() {
  const checks = [];
  const check = (name, ok, detail = '') => checks.push({ name, ok: !!ok, detail });
  let st;
  try { st = readState(); } catch (e) { check('current run', false, e.message); }
  if (st) {
    check('current run', true, st.runId);
    check('shell process', alive(st.appPid), `pid ${st.appPid}`);
    check('core process', alive(st.corePid), `pid ${st.corePid}`);
    check('vite process', alive(st.vitePid), `pid ${st.vitePid}`);
    const owner = ps(`(Get-NetTCPConnection -LocalPort ${VITE_PORT} -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1).OwningProcess`);
    const appLog = existsSync(join(st.logs, 'app.log')) ? readFileSync(join(st.logs, 'app.log'), 'utf8') : '';
    const backups = [...appLog.matchAll(/"backups_dir":"([^"]*)"/g)].pop()?.[1]?.replace(/\\\\/g, '\\');
    check('core app data is the run\'s', backups?.startsWith(st.home), backups ?? 'no state line in logs/app.log yet');
    check(`port ${VITE_PORT} is our vite`, Number(owner) === st.vitePid, `owner pid ${owner || 'none'}`);
    try {
      const { browser, page } = await attach();
      const facts = await page.evaluate(async () => ({
        tauri: '__TAURI_INTERNALS__' in window,
        fake: '__fakeCore' in window,
        title: document.title,
        core: await window.__TAURI_INTERNALS__.invoke('core_status').catch((e) => `error: ${e}`),
      }));
      check('real Tauri page (not the fake core)', facts.tauri && !facts.fake, facts.title);
      check('core status', facts.core && !String(facts.core).startsWith('error'), JSON.stringify(facts.core));
      check('status bar', true, (await page.getByTestId('status').innerText()).replace(/\s+/g, ' '));
      await browser.close();
    } catch (e) {
      check('CDP page', false, e.message);
    }
  }
  for (const c of checks) console.log(`${c.ok ? 'ok  ' : 'FAIL'} ${c.name}${c.detail ? `: ${c.detail}` : ''}`);
  if (checks.some((c) => !c.ok)) process.exitCode = 1;
}

async function drive(script) {
  if (!script) throw new Error('usage: dpv.mjs drive <script.mjs>');
  const { makeContext } = await import(pathToFileURL(join(HERE, 'lib.mjs')).href);
  const ctx = await makeContext();
  try {
    const mod = await import(pathToFileURL(resolve(script)).href);
    await mod.default(ctx);
    ctx.step('drive finished');
  } catch (e) {
    ctx.step(`FAILED: ${e.message}`);
    await ctx.shot('failure').catch(() => {});
    throw e;
  } finally {
    await ctx.close();
  }
}

/** Ends `pid` (with `tree`, its children too). */
function kill(pid, tree) {
  try {
    execFileSync('taskkill', ['/F', ...(tree ? ['/T'] : []), '/PID', String(pid)], { stdio: 'ignore' });
  } catch { /* gone already */ }
}

async function cleanup() {
  if (!existsSync(CURRENT)) { log('nothing to clean'); return; }
  const st = JSON.parse(readFileSync(CURRENT, 'utf8'));
  if (alive(st.appPid)) {
    // Safe by design: the shell never kills the core; the core sees its stdin end, finishes any Save and exits.
    // A forced end also skips the shell's window-state.json write into the owner's real config folder.
    log('ending the shell');
    kill(st.appPid, false); // not /T: that would end the core with it
  }
  if (alive(st.corePid)) {
    log('waiting for the core to finish (its stdin ended)');
    await waitFor('core exit', () => !alive(st.corePid), 60_000).catch(() => { log('core still up after 60 s; forcing'); kill(st.corePid, true); });
  }
  if (alive(st.vitePid)) kill(st.vitePid, true);
  const after = listWatched();
  const leaked = WATCHED.flatMap((d) => after[d].filter((n) => !(st.before[d] ?? []).includes(n)).map((n) => join(st.ownerAppData, d, n)));
  if (leaked.length) log(`WARNING: new entries in the owner's app data during the run (not removed; check them):\n  ${leaked.join('\n  ')}`);
  const coreLogs = join(st.appData, 'logs');
  if (existsSync(coreLogs)) cpSync(coreLogs, join(st.logs, 'core-logs'), { recursive: true });
  for (const n of ['seed', 'home', 'webview']) rmSync(join(st.dir, n), { recursive: true, force: true, maxRetries: 5, retryDelay: 500 });
  writeFileSync(join(st.dir, 'state.json'), JSON.stringify(st, null, 2));
  rmSync(CURRENT);
  log(`clean. evidence kept in ${st.evidence}, logs in ${st.logs}`);
}

const isMain = process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url);
if (isMain) {
  const [cmd, arg] = process.argv.slice(2);
  const run = { launch, doctor, drive: () => drive(arg), cleanup }[cmd];
  if (!run) {
    console.error('usage: dpv.mjs launch | doctor | drive <script.mjs> | cleanup');
    process.exit(2);
  }
  // Exit explicitly: the CDP client and the children's handles keep Node's loop alive.
  run().then(() => process.exit(process.exitCode ?? 0), (e) => { console.error(`[dpv] ${e.message}`); process.exit(1); });
}
