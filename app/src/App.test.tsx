import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { App, TITLE } from './App';
import { PROTOCOL } from './generated/core-protocol';
import { FakeCore } from './transport/fake';
import type { CoreStatus, Transport } from './transport/types';

function setup(fake = new FakeCore()) {
  render(<App transport={fake} />);
  return fake;
}

const status = () => screen.getByTestId('status');

describe('app frame', () => {
  it('says hello, asks for the state and shows "Not connected"', async () => {
    const fake = setup();
    await waitFor(() => expect(status()).toHaveTextContent('Not connected'));
    expect(fake.sent[0]).toEqual({ type: 'hello', protocol: PROTOCOL });
    expect(fake.sent[1]).toMatchObject({ type: 'cmd', command: { name: 'get_state' } });
    expect(document.title).toBe(TITLE);
    expect(screen.getByText('No duckyPad loaded')).toBeInTheDocument();
  });

  it('shows "Starting the core..." until the hello reply arrives', () => {
    setup(new FakeCore({ delay: 10_000 }));
    expect(status()).toHaveTextContent('Starting the core...');
  });

  it('shows the busy overlay while state.operation is set, and locks the frame', async () => {
    const fake = setup();
    await waitFor(() => expect(status()).toHaveTextContent('Not connected'));
    expect(screen.queryByTestId('busy-overlay')).toBeNull();

    act(() => fake.startOperation('save'));
    await waitFor(() => expect(screen.getByTestId('busy-overlay')).toBeInTheDocument());
    expect(status()).toHaveTextContent('Saving...');
    expect(screen.getByRole('banner').closest('.work')).toHaveAttribute('inert');

    act(() => fake.endOperation());
    await waitFor(() => expect(screen.queryByTestId('busy-overlay')).toBeNull());
    expect(status()).toHaveTextContent('Not connected');
  });

  it('drops a state older than the one shown', async () => {
    const fake = setup();
    await waitFor(() => expect(status()).toHaveTextContent('Not connected'));
    act(() => fake.startOperation('connect'));
    await waitFor(() => expect(status()).toHaveTextContent('Connecting...'));
    // Re-send an old version by hand: the page must keep the newer one.
    act(() => {
      (fake as unknown as { emit: (m: unknown) => void }).emit({
        type: 'state', version: 0, operation: null, unsaved: false, root_path: '',
        device_model: 'unknown', connection: 'none', profile_names: [],
      });
    });
    await new Promise((r) => setTimeout(r, 20));
    expect(status()).toHaveTextContent('Connecting...');
  });

  it('shows the loaded folder and the unsaved badge from the state', async () => {
    const fake = setup();
    await waitFor(() => expect(status()).toHaveTextContent('Not connected'));
    act(() => fake.publish({ connection: 'local_dir', device_model: 'pro', root_path: '/tmp/dp', unsaved: true, profile_names: ['a', 'b'] }));
    await waitFor(() => expect(status()).toHaveTextContent('Local folder (duckyPad Pro)'));
    expect(status()).toHaveTextContent('/tmp/dp');
    expect(screen.getByText('Unsaved')).toBeInTheDocument();
    expect(screen.getByText('2 profiles loaded.')).toBeInTheDocument();
  });

  it('shows core errors above the overlay until dismissed', async () => {
    const fake = setup();
    await waitFor(() => expect(status()).toHaveTextContent('Not connected'));
    act(() => fake.startOperation('save'));
    act(() => fake.error('internal', 'something broke'));
    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('Core error (internal)');
    expect(alert).toHaveTextContent('something broke');
    expect(alert.closest('.work')).toBeNull(); // not under the inert work area
    await userEvent.click(within(alert).getByRole('button', { name: /Dismiss/ }));
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('shows an unreadable stdout line as an error', async () => {
    const fake = setup();
    await waitFor(() => expect(status()).toHaveTextContent('Not connected'));
    act(() => fake.garbage('not json'));
    expect(await screen.findByRole('alert')).toHaveTextContent('Unreadable line from the core');
  });

  it('shows a refused hello as a version mismatch', async () => {
    setup(new FakeCore({ protocol: 99 }));
    await waitFor(() => expect(status()).toHaveTextContent('Core version mismatch'));
    expect(status()).toHaveTextContent('protocol 99');
  });

  it('shows a core that ended, and hides the overlay', async () => {
    const fake = setup();
    await waitFor(() => expect(status()).toHaveTextContent('Not connected'));
    act(() => fake.startOperation('save'));
    await waitFor(() => expect(screen.getByTestId('busy-overlay')).toBeInTheDocument());
    act(() => fake.exit(1));
    await waitFor(() => expect(status()).toHaveTextContent('The core stopped'));
    expect(status()).toHaveTextContent('exit code 1');
    expect(screen.queryByTestId('busy-overlay')).toBeNull();
  });

  it('keeps "stopped" when a late hello arrives after the exit', async () => {
    const fake = setup();
    await waitFor(() => expect(status()).toHaveTextContent('Not connected'));
    act(() => fake.exit(3));
    await waitFor(() => expect(status()).toHaveTextContent('exit code 3'));
    // A line the core wrote before it ended, delivered after the exit event.
    act(() => (fake as unknown as { emit: (m: unknown) => void }).emit({ type: 'hello', protocol: PROTOCOL, accepted: true, pid: 1, frozen: false }));
    await new Promise((r) => setTimeout(r, 20));
    expect(status()).toHaveTextContent('exit code 3');
  });

  it('shows a core that could not start, with the log path', async () => {
    const fake = new FakeCore();
    const broken: Transport = Object.assign(Object.create(fake), {
      coreStatus: async (): Promise<CoreStatus> => ({ startError: 'uv not found', exited: false, exitCode: null, logPath: '/logs/core.log' }),
    });
    render(<App transport={broken} />);
    await waitFor(() => expect(status()).toHaveTextContent('The core could not start: uv not found'));
    expect(status()).toHaveTextContent('/logs/core.log');
    expect(fake.sent).toEqual([]);
  });
});

describe('theme', () => {
  it('starts on system and stores the choice', async () => {
    setup();
    const select = screen.getByRole('combobox', { name: 'Theme' });
    expect(select).toHaveValue('system');
    expect(document.documentElement.dataset.theme).toBe('light');
    await userEvent.selectOptions(select, 'dark');
    expect(document.documentElement.dataset.theme).toBe('dark');
    expect(localStorage.getItem('duckypad.theme')).toBe('dark');
  });

  it('passes the choice to the window, null for system', async () => {
    const calls: unknown[] = [];
    const fake = new FakeCore();
    fake.setWindowTheme = async (theme) => void calls.push(theme);
    render(<App transport={fake} />);
    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Theme' }), 'light');
    expect(calls).toEqual([null, 'light']);
  });

  it('restores a stored choice', () => {
    localStorage.setItem('duckypad.theme', 'dark');
    setup();
    expect(screen.getByRole('combobox', { name: 'Theme' })).toHaveValue('dark');
    expect(document.documentElement.dataset.theme).toBe('dark');
  });
});
