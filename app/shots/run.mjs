// Design feedback loop: screenshots (and videos) of the app against the fake backend.
// Output: app/shots-out/.
//
//   pnpm shots                  every app scene, light and dark
//   pnpm shots --only=05        scenes whose name contains "05"
//   pnpm shots --app            the same as no flag; the release check and CI name it
//   pnpm shots --dark           dark theme only (--light likewise)
//   pnpm shots --video          also record a .webm per app scene (the "tour" scene walks the main flow)
//   pnpm shots --tasks          the F24 task script: clicks, key presses, scrolls and latency per job (tasks.md)
//   pnpm shots --gifs           a short usage GIF of the app (shots/demos/app.ts), plus a frame sheet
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

const files = has('--gifs') ? ['shots/gifs.spec.ts']
  : has('--tasks') ? ['shots/tasks.spec.ts']
  : ['shots/scenes.spec.ts'];
const projects = has('--tasks') ? ['--project=light'] : has('--dark') ? ['--project=dark'] : has('--light') ? ['--project=light'] : [];
const cli = join(app, 'node_modules', '@playwright', 'test', 'cli.js');
const run = spawnSync(process.execPath, [cli, 'test', '-c', 'shots.config.ts', ...projects, ...files], {
  cwd: app, env, stdio: 'inherit',
});
console.log(`\nOutput: ${join(app, 'shots-out')}`);
process.exit(run.status ?? 1);
