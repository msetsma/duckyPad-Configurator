import { defineConfig, devices } from '@playwright/test';

// End-to-end tests in a plain browser against the fake backend (src/transport/fake.ts).
// Every run builds and serves this checkout: a server left by another checkout on the port is never reused, so
// worktrees side by side each set their own E2E_PORT. Plain node, so it runs where pnpm is only reachable
// through corepack.
const port = Number(process.env.E2E_PORT ?? 4173);

export default defineConfig({
  testDir: 'e2e',
  forbidOnly: !!process.env.CI,
  reporter: process.env.CI ? 'github' : 'list',
  use: { baseURL: `http://localhost:${port}` },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  webServer: {
    command: `node node_modules/vite/bin/vite.js build && node node_modules/vite/bin/vite.js preview --port ${port} --strictPort`,
    url: `http://localhost:${port}`,
    reuseExistingServer: false,
  },
});
