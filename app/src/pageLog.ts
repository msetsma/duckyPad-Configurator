import type { Transport } from './transport';

/**
 * The page's uncaught errors and unhandled rejections go into the shell's log (F16,
 * docs/logging.md). A line names the error's type and where it was thrown, never its
 * message: a message can quote what the user typed (a script line, a key name), and
 * §6 keeps that out of every log.
 */

/** Stack lines that are frames: V8 (`    at f (url:1:2)`) and WebKit (`f@url:1:2`). */
const FRAME = /^\s+at \S|^[^\s@]*@\S+:\d+:\d+$/;
const MAX_FRAMES = 10;

/** The error's type and its stack frames, without its message. */
export function errorSummary(error: unknown): string {
  if (!(error instanceof Error)) return `a thrown ${error === null ? 'null' : typeof error}`;
  const frames = (error.stack ?? '')
    .split('\n')
    .filter((line) => FRAME.test(line))
    .slice(0, MAX_FRAMES)
    .map((line) => `\n  ${line.trim()}`);
  return error.name + frames.join('');
}

/** Logs the page's uncaught errors and unhandled rejections until the returned function is called. */
export function installPageLog(target: Window, transport: Pick<Transport, 'log'>): () => void {
  const send = (text: string) => void transport.log('error', text).catch(() => {});
  const onError = (event: ErrorEvent) => {
    const where = event.filename ? ` at ${event.filename}:${event.lineno}:${event.colno}` : '';
    send(`uncaught error${where}: ${errorSummary(event.error)}`);
  };
  const onRejection = (event: PromiseRejectionEvent) => send(`unhandled rejection: ${errorSummary(event.reason)}`);
  target.addEventListener('error', onError);
  target.addEventListener('unhandledrejection', onRejection);
  return () => {
    target.removeEventListener('error', onError);
    target.removeEventListener('unhandledrejection', onRejection);
  };
}
