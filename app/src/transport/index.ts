import { FakeCore } from './fake';
import { tauriTransport } from './tauri';
import type { Transport } from './types';

declare global {
  interface Window {
    /** The fake backend, when the page runs outside Tauri (plain browser, Playwright). */
    __fakeCore?: FakeCore;
  }
}

/** The shell when the page runs in Tauri, else the fake backend. */
export function pickTransport(): Transport {
  if ('__TAURI_INTERNALS__' in window) return tauriTransport;
  const fake = new FakeCore({ delay: 20 });
  window.__fakeCore = fake;
  return fake;
}

export type { LogLevel, Transport } from './types';
