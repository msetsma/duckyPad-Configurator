import type { ClientMessage } from '../generated/core-protocol';

/** What the shell itself reports about the core process (not a core message). */
export type ShellEvent =
  | { kind: 'core-exit'; code: number | null }
  | { kind: 'core-garbage'; line: string };

export interface CoreStatus {
  /** Why the shell could not start the core, or null. */
  startError: string | null;
  /** Set once the core process has ended. */
  exited: boolean;
  exitCode: number | null;
  /** Where the shell writes the core's stderr, when it has a file for it. */
  logPath: string | null;
}

/** The levels the page logs (F16): errors and warnings only. */
export type LogLevel = 'error' | 'warning';

export type WindowTheme = 'light' | 'dark' | null;

/**
 * The only way the UI reaches the shell (README rule 5). `tauri.ts` is the real one;
 * `fake.ts` stands in for tests and for work in a plain browser.
 */
export interface Transport {
  readonly name: 'tauri' | 'fake';
  /** One message to the core's stdin. */
  send(msg: ClientMessage): Promise<void>;
  /** Every parsed JSON line from the core's stdout. Resolves once the listener is in place. */
  onMessage(fn: (msg: unknown) => void): Promise<() => void>;
  onShell(fn: (event: ShellEvent) => void): Promise<() => void>;
  coreStatus(): Promise<CoreStatus>;
  /** A native picker; it starts in `directory`, or where the OS chooses without one. */
  pickPath(kind: 'askdirectory' | 'askopenfilename', title: string | null, directory?: string): Promise<string | null>;
  /** null follows the OS theme. */
  setWindowTheme(theme: WindowTheme): Promise<void>;
  setWindowTitle(title: string): Promise<void>;
  /** The webview zoom, 1 for 100 % (UI scale, A4). */
  setZoom(factor: number): Promise<void>;
  /** One line into the shell's log (`<app data>/logs/shell.log`, logger `page`). Never script or typed text. */
  log(level: LogLevel, message: string): Promise<void>;
  /**
   * Download and verify release `tag` (`State.app_update.tag`), then close the app like the close button
   * and install it once the core allows the close. Rejects with the reason when the download fails.
   */
  installAppUpdate(tag: string): Promise<void>;
}
