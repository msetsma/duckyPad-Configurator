// Design feedback loop: screenshots (and videos) of the app against the fake backend, plus the
// static redesign mockups. Output: app/shots-out/.
//
//   pnpm shots                  every app scene and mockup, light and dark
//   pnpm shots --only=05        scenes or mockups whose name contains "05"
//   pnpm shots --app            app scenes only
//   pnpm shots --mockups        mockups only
//   pnpm shots --dark           dark theme only (--light likewise)
//   pnpm shots --video          also record a .webm per app scene (the "tour" scene walks the main flow)
//   pnpm shots --board          one comparison image of every mockup, light beside dark (run --mockups first)
//   pnpm shots --tasks          the F24 task script: clicks, key presses, scrolls and latency per job (tasks.md)
//   pnpm shots --gifs           short usage GIFs of the app and each mockup (shots/demos/), plus a frame sheet each
import { spawnSync } from 'node:child_process';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const app = join(dirname(fileURLToPath(import.meta.url)), '..');
const args = process.argv.slice(2);
const has = (flag) => args.includes(flag);
const only = args.find((a) => a.startsWith('--only='))?.slice('--only='.length);

const env = { ...process.env };
if (has('--video')) env.SHOTS_VIDEO = '1';
if (only) env.SHOTS_ONLY = only;

const files = has('--app') ? ['shots/scenes.spec.ts']
  : has('--mockups') ? ['shots/mockups.spec.ts']
  : has('--gifs') ? ['shots/gifs.spec.ts']
  : has('--board') ? ['shots/board.spec.ts']
  : has('--tasks') ? ['shots/tasks.spec.ts']
  : ['shots/scenes.spec.ts', 'shots/mockups.spec.ts'];
const projects = has('--tasks') ? ['--project=light'] : has('--dark') ? ['--project=dark'] : has('--light') ? ['--project=light'] : [];
const cli = join(app, 'node_modules', '@playwright', 'test', 'cli.js');
const run = spawnSync(process.execPath, [cli, 'test', '-c', 'shots.config.ts', ...projects, ...files], {
  cwd: app, env, stdio: 'inherit',
});
console.log(`\nOutput: ${join(app, 'shots-out')}`);
process.exit(run.status ?? 1);
