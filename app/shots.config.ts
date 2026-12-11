import { defineConfig, devices } from '@playwright/test';

// Screenshots and videos of the page for design review (`pnpm shots`, `pnpm shots:video`).
// Runs against the fake backend like the e2e suite; output lands in shots-out/ (ignored).
const video = process.env.SHOTS_VIDEO === '1';
const size = { width: 1280, height: 800 };
// As in playwright.config.ts: each run serves this checkout on SHOTS_PORT, never a server another checkout left.
const port = Number(process.env.SHOTS_PORT ?? 4174);

export default defineConfig({
  testDir: 'shots',
  outputDir: 'shots-out/.runs',
  reporter: 'list',
  workers: 2,
  use: {
    baseURL: `http://localhost:${port}`,
    viewport: size,
    deviceScaleFactor: 2,
    video: video ? { mode: 'on', size } : 'off',
  },
  projects: [
    { name: 'light', use: { ...devices['Desktop Chrome'], viewport: size, deviceScaleFactor: 2, colorScheme: 'light' } },
    { name: 'dark', use: { ...devices['Desktop Chrome'], viewport: size, deviceScaleFactor: 2, colorScheme: 'dark' } },
  ],
  webServer: {
    // Plain node, so it runs where pnpm is only reachable through corepack.
    command: `node node_modules/vite/bin/vite.js build && node node_modules/vite/bin/vite.js preview --port ${port} --strictPort`,
    url: `http://localhost:${port}`,
    reuseExistingServer: false,
  },
});
