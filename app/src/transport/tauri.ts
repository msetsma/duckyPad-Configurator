// The only module that imports Tauri (README rule 5): a move to Electron replaces this file
// and the shell, nothing else. src/transport/rule5.test.ts checks that.
import { invoke } from '@tauri-apps/api/core';
import { listen } from '@tauri-apps/api/event';
import { getCurrentWebview } from '@tauri-apps/api/webview';
import { getCurrentWindow } from '@tauri-apps/api/window';
import type { ClientMessage } from '../generated/core-protocol';
import type { CoreStatus, LogLevel, ShellEvent, Transport, WindowTheme } from './types';

export const tauriTransport: Transport = {
  name: 'tauri',
  send: (msg: ClientMessage) => invoke('core_send', { msg }),
  onMessage: (fn) => listen<unknown>('core', (e) => fn(e.payload)),
  async onShell(fn: (event: ShellEvent) => void) {
    const offExit = await listen<number | null>('core-exit', (e) => fn({ kind: 'core-exit', code: e.payload }));
    const offGarbage = await listen<string>('core-garbage', (e) => fn({ kind: 'core-garbage', line: e.payload }));
    return () => {
      offExit();
      offGarbage();
    };
  },
  coreStatus: () => invoke<CoreStatus>('core_status'),
  pickPath: (kind, title, directory) =>
    invoke<string | null>('pick_path', { folder: kind === 'askdirectory', title, directory: directory ?? null }),
  setWindowTheme: (theme: WindowTheme) => getCurrentWindow().setTheme(theme),
  setWindowTitle: (title: string) => getCurrentWindow().setTitle(title),
  setZoom: (factor: number) => getCurrentWebview().setZoom(factor),
  log: (level: LogLevel, message: string) => invoke('page_log', { level, message }),
  installAppUpdate: (tag: string) => invoke('install_app_update', { tag }),
};
