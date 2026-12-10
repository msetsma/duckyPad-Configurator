import { act, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { App } from './App';
import { installPageLog } from './pageLog';
import { FakeCore } from './transport/fake';

// F16: the page's errors and warnings reach the shell's log, never the text the user typed (docs/logging.md §6).
const SECRET = 'STRING hunter2';

let remove: (() => void) | null = null;
afterEach(() => {
  remove?.();
  remove = null;
});

function listen(): FakeCore {
  const fake = new FakeCore();
  remove = installPageLog(window, fake);
  return fake;
}

describe('uncaught errors and rejections', () => {
  it('logs an uncaught error with its type and place, not its message', () => {
    const fake = listen();
    const error = new TypeError(`bad key ${SECRET}`);
    window.dispatchEvent(new ErrorEvent('error', { error, filename: 'app.js', lineno: 12, colno: 3 }));
    expect(fake.logged).toHaveLength(1);
    expect(fake.logged[0].level).toBe('error');
    expect(fake.logged[0].message).toMatch(/^uncaught error at app\.js:12:3: TypeError/);
    expect(fake.logged[0].message).not.toContain('hunter2');
  });

  it('logs an unhandled rejection, also of a value that is not an Error', () => {
    const fake = listen();
    window.dispatchEvent(Object.assign(new Event('unhandledrejection'), { reason: new RangeError(SECRET) }));
    window.dispatchEvent(Object.assign(new Event('unhandledrejection'), { reason: SECRET }));
    expect(fake.logged.map((l) => l.level)).toEqual(['error', 'error']);
    expect(fake.logged[0].message).toMatch(/^unhandled rejection: RangeError/);
    expect(fake.logged[1].message).toBe('unhandled rejection: a thrown string');
    expect(JSON.stringify(fake.logged)).not.toContain('hunter2');
  });

  it('stops logging once removed', () => {
    const fake = listen();
    remove?.();
    remove = null;
    window.dispatchEvent(new ErrorEvent('error', { filename: 'app.js', lineno: 1, colno: 1 }));
    expect(fake.logged).toEqual([]);
  });
});

describe('what the page already notices', () => {
  it('logs an error card by its title, without the message that may quote a script', async () => {
    const fake = new FakeCore();
    render(<App transport={fake} />);
    await waitFor(() => expect(screen.getByTestId('status')).toHaveTextContent('Not connected'));
    act(() => fake.error('internal', `line 3: ${SECRET}`));
    await screen.findByText(/hunter2/);
    expect(fake.logged).toEqual([{ level: 'warning', message: 'Core error (internal)' }]);
  });

  it('logs the end of the core as an error', async () => {
    const fake = new FakeCore();
    render(<App transport={fake} />);
    await waitFor(() => expect(screen.getByTestId('status')).toHaveTextContent('Not connected'));
    act(() => fake.exit(3));
    await waitFor(() => expect(fake.logged).toEqual([{ level: 'error', message: 'The core process ended (exit code 3).' }]));
  });
});
