// The one module that talks to the shell (rule 5): a move to Electron changes this file only.
import { invoke } from '@tauri-apps/api/core';
import { listen, type UnlistenFn } from '@tauri-apps/api/event';
import { getCurrentWindow } from '@tauri-apps/api/window';
import { open } from '@tauri-apps/plugin-dialog';

export type Msg = Record<string, any>;

export type ShellInfo = {
  since_start_ms: number | null;
  core_alive: boolean;
  core_error: string | null;
  garbage_lines: number;
  core_lines: number;
  log: string | null;
  debug: boolean;
};

// Ids start from the clock so that replies meant for a page before a reload never match this page's commands.
let nextId = Date.now() * 1000;
const waiting = new Map<number, (reply: Msg) => void>();

export function send(msg: Msg): Promise<void> {
  return invoke('core_send', { msg });
}

/** Send a command; resolves with its reply (`ok`, `result` or `error`). */
export function cmd(name: string, args: Msg = {}): Promise<Msg> {
  const id = nextId++;
  return new Promise((resolve) => {
    waiting.set(id, resolve);
    send({ type: 'cmd', id, name, args }).catch((e) => {
      waiting.delete(id);
      resolve({ type: 'reply', id, ok: false, error: String(e) });
    });
  });
}

/** Fire-and-count: send a command without waiting; the reply still reaches `onCore`. */
export function cmdNoWait(name: string, args: Msg = {}): number {
  const id = nextId++;
  void send({ type: 'cmd', id, name, args });
  return id;
}

export function answer(id: number, value: unknown): Promise<void> {
  return send({ type: 'answer', id, value });
}

export async function onCore(fn: (msg: Msg) => void): Promise<UnlistenFn> {
  return listen<Msg>('core', (e) => {
    const msg = e.payload;
    if (msg.type === 'reply') {
      const done = waiting.get(msg.id);
      if (done) {
        waiting.delete(msg.id);
        done(msg);
      }
    }
    fn(msg);
  });
}

export function onShell(event: 'core-log' | 'core-garbage' | 'core-exit', fn: (payload: unknown) => void): Promise<UnlistenFn> {
  return listen(event, (e) => fn(e.payload));
}

export const shellInfo = () => invoke<ShellInfo>('shell_info');
export const forceClose = () => invoke('force_close');
export const crashShell = () => invoke('crash_shell');

export async function pickFolder(): Promise<string> {
  const picked = await open({ directory: true });
  return typeof picked === 'string' ? picked : '';
}

export async function pickFile(title: string): Promise<string> {
  const picked = await open({ title });
  return typeof picked === 'string' ? picked : '';
}

export async function windowTheme(onChange: (theme: string) => void): Promise<UnlistenFn> {
  const win = getCurrentWindow();
  onChange((await win.theme()) ?? 'unknown');
  return win.onThemeChanged(({ payload }) => onChange(payload));
}
