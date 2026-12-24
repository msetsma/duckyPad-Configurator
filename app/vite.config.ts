/// <reference types="vitest/config" />
import { readFileSync } from 'node:fs';
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

const { version } = JSON.parse(readFileSync(new URL('./package.json', import.meta.url), 'utf8'));

// Tauri expects a fixed dev port and serves the built files from dist/.
export default defineConfig({
  plugins: [react()],
  define: { __APP_VERSION__: JSON.stringify(version) },
  clearScreen: false,
  server: { port: 5173, strictPort: true },
  build: { target: 'es2022' },
  test: {
    environment: 'jsdom',
    include: ['src/**/*.test.{ts,tsx}'],
    setupFiles: ['src/test-setup.ts'],
    // One jsdom and one load of the modules per worker, not per test file: about half the CPU time. So a test puts back
    // what it changes outside React and localStorage (test-setup.ts clears those): module state, spies, fake timers.
    isolate: false,
    // Many tests click through the whole app: up to 2 s idle, over the default 5 s when other work shares the CPU.
    // A wait for something that never comes still fails after its own 1 s.
    testTimeout: 30_000,
  },
});
