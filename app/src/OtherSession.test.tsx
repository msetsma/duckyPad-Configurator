// Phase 6.1: one core per app-data folder. A core that finds another core's lock (a shell that crashed
// while its core still saves) starts behind the `other_session` gate: every edit and operation is refused
// until the lock comes. The page says what it waits for, keeps its controls off, and still closes.
import { act, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { App } from './App';
import { OTHER_SESSION } from './generated/core-protocol';
import { statusLine } from './status';
import { FakeCore } from './transport/fake';

const WAITING = 'Waiting for the last session to finish its Save...';
const status = () => screen.getByTestId('status');
const button = (name: string | RegExp) => screen.getByRole('button', { name });
const closeReply = (core: FakeCore, id: number) => core.emitted.find((m) => m.type === 'reply' && m.id === id);

async function startGated() {
  const core = new FakeCore({ otherSession: true });
  render(<App transport={core} />);
  await vi.waitFor(() => expect(status()).toHaveTextContent(WAITING));
  return core;
}

describe('another session holds the core lock', () => {
  it('names the gate and says why input waits', () => {
    const line = statusLine({ phase: 'ready', state: { operation: OTHER_SESSION } } as Parameters<typeof statusLine>[0]);
    expect(line.title).toBe(WAITING);
    expect(line.sub).toBe('An earlier window of this app is still running. Editing starts when it ends.');
  });

  it('shows the wait from the first state, with Open folder, Connect and Save off', async () => {
    await startGated();
    expect(status()).toHaveTextContent('An earlier window of this app is still running.');
    expect(button('Open folder')).toBeDisabled();
    expect(button(/^Connect/)).toBeDisabled();
    expect(button(/^Sav/)).toBeDisabled();
  });

  it('lets the window close at once, with no flush and no question', async () => {
    const core = await startGated();
    act(() => core.requestClose(-1));
    await vi.waitFor(() => expect(closeReply(core, -1)).toMatchObject({ ok: true }));
    expect(core.emitted.some((m) => m.type === 'flush' || m.type === 'question')).toBe(false);
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('opens the controls when the lock comes', async () => {
    const core = await startGated();
    act(() => core.endOperation());
    await vi.waitFor(() => expect(button('Open folder')).toBeEnabled());
    expect(status()).not.toHaveTextContent(WAITING);
    expect(status()).toHaveTextContent('Not connected');
  });
});
