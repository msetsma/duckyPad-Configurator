// The context a drive script gets: `export default async function (ctx) { ... }`, run by `dpv.mjs drive`.
//
//   ctx.page            Playwright Page of the real app (CDP into WebView2)
//   ctx.run             { dir, evidence, logs, seed, home, appData } of the current run
//   ctx.expect          Playwright's expect
//   ctx.pick(path)      the next native file or folder picker returns `path` (null: Cancel); queue several in order;
//                       a picker with nothing queued answers Cancel
//   ctx.step(text)      one line in evidence/steps.log
//   ctx.shot(name)      evidence/<name>.png, the whole window
//   ctx.aria(name, loc) evidence/<name>.aria.yml, the ARIA tree of `loc` (default: body)
//   ctx.keep(name, p)   copies file or folder `p` into evidence/<name> (side-effect proof that outlives cleanup)
//   ctx.protocol()      the core protocol lines the shell echoed so far (logs/app.log, `[core <]` and `[core >]`)
import { appendFileSync, cpSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { attach, playwright } from './dpv.mjs';

// Only the OS picker is replaced: it is a native dialog CDP cannot reach. The page's `pick_path` IPC request
// (POST http://ipc.localhost/pick_path) is answered here; every other IPC call and everything after the
// picker is the real path. `__TAURI_INTERNALS__.invoke` itself is frozen, so the request is routed instead.
const PICK_URL = 'http://ipc.localhost/pick_path';
const CORS = {
  'Access-Control-Allow-Origin': '*',
  'Access-Control-Allow-Headers': '*',
  'Access-Control-Allow-Methods': 'POST, OPTIONS',
  'Access-Control-Expose-Headers': 'Tauri-Response',
};

async function routePicker(page, picks, step) {
  await page.route(PICK_URL, async (route) => {
    if (route.request().method() === 'OPTIONS') return route.fulfill({ status: 204, headers: CORS });
    if (!picks.length) {
      step('picker opened with no ctx.pick() queued: answering Cancel');
      return route.fulfill({ status: 200, headers: { ...CORS, 'Tauri-Response': 'ok', 'Content-Type': 'application/json' }, body: 'null' });
    }
    const path = picks.shift();
    step(`picker answered: ${path}`);
    return route.fulfill({ status: 200, headers: { ...CORS, 'Tauri-Response': 'ok', 'Content-Type': 'application/json' }, body: JSON.stringify(path) });
  });
}

export async function makeContext() {
  const { browser, page, st } = await attach();
  const { expect } = playwright();
  const steps = join(st.evidence, 'steps.log');
  const step = (text) => {
    const line = `${new Date().toISOString()} ${text}`;
    appendFileSync(steps, `${line}\n`);
    console.log(line);
  };
  const picks = [];
  await routePicker(page, picks, step);
  return {
    page,
    expect,
    run: { dir: st.dir, evidence: st.evidence, logs: st.logs, seed: st.seed, home: st.home, appData: st.appData },
    step,
    pick(path) {
      picks.push(path);
    },
    async shot(name) {
      await page.screenshot({ path: join(st.evidence, `${name}.png`) });
      step(`screenshot ${name}.png`);
    },
    async aria(name, loc) {
      writeFileSync(join(st.evidence, `${name}.aria.yml`), await (loc ?? page.locator('body')).ariaSnapshot());
      step(`aria ${name}.aria.yml`);
    },
    keep(name, path) {
      cpSync(path, join(st.evidence, name), { recursive: true });
      step(`kept ${path} as ${name}`);
    },
    protocol() {
      return readFileSync(join(st.logs, 'app.log'), 'utf8').split(/\r?\n/).filter((l) => /\[core [<>]\]/.test(l));
    },
    async close() {
      await browser.close(); // CDP disconnect only
    },
  };
}
