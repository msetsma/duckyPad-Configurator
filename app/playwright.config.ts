import { createHash } from 'node:crypto';
import { defineConfig, devices } from '@playwright/test';

// End-to-end tests in a plain browser against the fake backend (src/transport/fake.ts).
// Every run builds and serves this checkout: a server left by another checkout on the port is never reused, so
// each checkout has a port of its own, made from its path. E2E_PORT sets another. Plain node, so it runs where pnpm
// is only reachable through corepack.
const checkoutPort = 20000 + (createHash('sha256').update(import.meta.dirname).digest().readUInt16BE(0) % 10000);
const port = Number(process.env.E2E_PORT ?? checkoutPort);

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
