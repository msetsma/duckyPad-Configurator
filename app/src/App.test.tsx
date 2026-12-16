import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { App, TITLE } from './App';
import { DEFAULT_SCHEME } from './theme';
import { CoreClient } from './core/client';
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
    expect(screen.getByText(/^(\d+ )?[Uu]nsaved$/)).toBeInTheDocument();
    expect(within(screen.getByRole('tablist', { name: 'Profiles' })).getAllByRole('tab').map((tab) => tab.textContent)).toEqual(['a', 'b']);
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

  it('keeps an open folder when the next picker is cancelled', async () => {
    const fake = setup(new FakeCore({ pickerPath: null }));
    await waitFor(() => expect(status()).toHaveTextContent('Not connected'));
    act(() => fake.publish({ connection: 'local_dir', device_model: 'dp20', root_path: '/original' }));
    await userEvent.click(screen.getByRole('button', { name: 'Open folder' }));
    await waitFor(() => expect(fake.sent).toContainEqual({ type: 'answer', id: 2, value: '' }));
    await waitFor(() => expect(status()).toHaveTextContent('/original'));
    expect(screen.queryByRole('alertdialog')).toBeNull();
  });

  it('rotates target key numbers and distinguishes a nameless key from an empty slot', async () => {
    const fake = setup();
    await waitFor(() => expect(status()).toHaveTextContent('Not connected'));
    act(() => fake.publish({
      connection: 'local_dir', device_model: 'dp20', profile_names: ['Keys'], selected_profile: 0,
      visible_slots: [0, 1, 2, 4, 5, 6, 8, 9, 10, 12, 13, 14, 16, 17, 18],
      profile: {
        name: 'Keys', bg_color: '#235689', kd_color: null, dim_unused: false, landscape: true,
        upper_halfstep: false, lower_halfstep: false, keys: [{
          slot: 2, number: 3, name: null, name_line2: 'Second', label: '', foreground: 'black',
          background: '#aaffee', color: '#aaffee', allow_abort: false, dont_repeat: false, has_press_script: false, has_release_script: false, problems: 0,
        }],
      },
    }));
    const keys = within(await screen.findByRole('list', { name: 'Keys' })).getAllByRole('listitem');
    expect(keys[0]).toHaveTextContent('Key 3(no name)Second');
    // The cap's colour and text colour (F18 R4 draws the cap from them).
    expect(keys[0].style.getPropertyValue('--c')).toBe('#aaffee');
    expect(keys[0].style.getPropertyValue('--t')).toBe('black');
    expect(keys[1]).toHaveTextContent('Key 6+');
    expect(keys[1].style.getPropertyValue('--c')).toBe('#235689');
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

describe('questions, flush and close', () => {
  it('shows a question and sends the answer the user picks', async () => {
    const fake = setup();
    await waitFor(() => expect(status()).toHaveTextContent('Not connected'));
    let answer: unknown;
    act(() => void fake.ask({ kind: 'askyesno_warning', title: 'Delete', message: 'Delete 2 profiles?' }).then((v) => (answer = v)));
    const dialog = await screen.findByRole('alertdialog', { name: 'Delete' });
    expect(dialog).toHaveTextContent('Delete 2 profiles?');
    await userEvent.click(within(dialog).getByRole('button', { name: 'No' }));
    await waitFor(() => expect(answer).toBe(false));
    expect(screen.queryByRole('alertdialog')).toBeNull();
  });

  it('keeps a question open on Escape, since no answer is safe for every question (D17)', async () => {
    const fake = setup();
    await waitFor(() => expect(status()).toHaveTextContent('Not connected'));
    let answer: unknown = 'none';
    act(() => void fake.ask({ kind: 'askyesno', title: 'Stale files', message: null }).then((v) => (answer = v)));
    const dialog = await screen.findByRole('alertdialog', { name: 'Stale files' });
    await userEvent.keyboard('{Escape}');
    expect(dialog).toBeInTheDocument();
    expect(answer).toBe('none');
  });

  it('answers a native picker with the chosen path, and a device pick with its row', async () => {
    const fake = setup(new FakeCore({ pickerPath: '/tmp/out' }));
    const picker = vi.spyOn(fake, 'pickPath');
    await waitFor(() => expect(status()).toHaveTextContent('Not connected'));
    let path: unknown;
    act(() => void fake.ask({ kind: 'askdirectory', title: 'Export Location', message: null }).then((v) => (path = v)));
    await waitFor(() => expect(path).toBe('/tmp/out'));
    expect(picker).toHaveBeenCalledWith('askdirectory', 'Export Location');
    let row: unknown;
    act(() => void fake.ask({ kind: 'pick_device', title: 'Select a duckyPad', message: null, choices: ['Pro P1', 'Pro P2'] }).then((v) => (row = v)));
    // Rows from an older core come as text only; the picker shows each as one column.
    await userEvent.dblClick(await screen.findByRole('option', { name: 'Pro P2' }));
    await waitFor(() => expect(row).toBe(1));
  });

  it('cancels a file question on picker failure and shows the error', async () => {
    const fake = setup();
    vi.spyOn(fake, 'pickPath').mockRejectedValue(new Error('Dialog unavailable'));
    await waitFor(() => expect(status()).toHaveTextContent('Not connected'));
    let answer: unknown;
    act(() => void fake.ask({ kind: 'askopenfilename', title: 'Import', message: null }).then((v) => (answer = v)));
    await waitFor(() => expect(answer).toBe(''));
    expect(screen.getByRole('alert')).toHaveTextContent('Dialog unavailable');
  });

  it('answers a flush request with the pending edits (none yet) and shows status and progress', async () => {
    const fake = setup();
    await waitFor(() => expect(status()).toHaveTextContent('Not connected'));
    let edits: unknown;
    act(() => void fake.requestFlush().then((v) => (edits = v)));
    await waitFor(() => expect(edits).toEqual([]));
    act(() => fake.startOperation('save'));
    act(() => fake.status('Compiling...'));
    await waitFor(() => expect(status()).toHaveTextContent('Compiling...'));
    act(() => fake.progress('copying key1.dsb'));
    await waitFor(() => expect(status()).toHaveTextContent('copying key1.dsb'));
    expect(screen.queryByRole('alert')).toBeNull(); // none of them is an unknown message
  });

  it('closes at once without unsaved changes; asks with them, and No keeps the window', async () => {
    const fake = setup();
    await waitFor(() => expect(status()).toHaveTextContent('Not connected'));
    act(() => fake.requestClose(-1));
    await waitFor(() => expect(fake.sent).toContainEqual({ type: 'flushed', id: 1, edits: [] }));
    await waitFor(() => expect(fake.emitted).toContainEqual({ type: 'reply', id: -1, ok: true, error: null }));
    act(() => fake.publish({ unsaved: true }));
    act(() => fake.requestClose(-2));
    const dialog = await screen.findByRole('alertdialog', { name: 'Unsaved changes' });
    await userEvent.click(within(dialog).getByRole('button', { name: 'No' }));
    await waitFor(() => expect(fake.sent).toContainEqual({ type: 'answer', id: 3, value: false }));
    await waitFor(() => expect(fake.emitted).toContainEqual(expect.objectContaining({ type: 'reply', id: -2, ok: false })));
    await waitFor(() => expect(screen.queryByRole('alertdialog')).toBeNull());
    expect(screen.queryByRole('alert')).toBeNull(); // a cancelled close is no error
  });

  it('answers a flush with no edits when reading them throws', async () => {
    const fake = new FakeCore();
    const client = new CoreClient(fake, () => {
      throw new Error('editor gone');
    });
    await client.start();
    await waitFor(() => expect(client.getView().phase).toBe('ready'));
    expect(await fake.requestFlush()).toEqual([]);
    expect(client.getView().errors.map((e) => e.title)).toEqual(['Pending edits not read']);
  });

  it('shows a close refused during an operation', async () => {
    const fake = setup();
    await waitFor(() => expect(status()).toHaveTextContent('Not connected'));
    act(() => fake.startOperation('save'));
    act(() => fake.requestClose(-1));
    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('Close refused');
    expect(alert).toHaveTextContent('Save is running. Wait for it to finish, then close the window.');
    act(() => fake.publish({ operation: 'export_profiles' }));
    act(() => fake.requestClose(-2));
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('Export is running.'));
    expect(screen.getAllByRole('alert')).toHaveLength(1); // a repeated close replaces its card
  });
});

describe('theme', () => {
  /** The scheme and the theme live in Settings (F18 R10, F24). */
  async function schemePicker() {
    await userEvent.click(await screen.findByRole('button', { name: /^More/ }));
    await userEvent.click(await screen.findByRole('menuitem', { name: 'Settings...' }));
    return screen.findByRole('radiogroup', { name: 'Light or dark' });
  }

  it('starts on the default and stores the choice', async () => {
    setup();
    expect(document.documentElement.dataset.theme).toBe(DEFAULT_SCHEME === 'system' ? 'light' : DEFAULT_SCHEME);
    const picker = await schemePicker();
    await userEvent.click(within(picker).getByRole('radio', { name: 'Light' }));
    expect(document.documentElement.dataset.theme).toBe('light');
    expect(localStorage.getItem('duckypad.theme')).toBe('light');
  });

  it('passes the choice to the window, null for Auto', async () => {
    const calls: unknown[] = [];
    const fake = new FakeCore();
    fake.setWindowTheme = async (theme) => void calls.push(theme);
    localStorage.setItem('duckypad.theme', 'system');
    render(<App transport={fake} />);
    await userEvent.click(within(await schemePicker()).getByRole('radio', { name: 'Light' }));
    expect(calls).toEqual([null, 'light']);
  });

  it('restores a stored choice and theme, and writes the theme\'s roles', async () => {
    localStorage.setItem('duckypad.theme', 'dark');
    localStorage.setItem('duckypad.palette', 'nord');
    setup();
    expect(document.documentElement.dataset.theme).toBe('dark');
    expect(document.documentElement.dataset.palette).toBe('nord');
    expect(document.getElementById('duckypad-theme')?.textContent).toContain('--p-nord0: #2e3440;');
    await schemePicker();
    expect(screen.getByRole('radio', { name: 'Nord (dark only)' })).toHaveAttribute('aria-checked', 'true');
    await userEvent.click(screen.getByRole('radio', { name: 'Gruvbox' }));
    expect(localStorage.getItem('duckypad.palette')).toBe('gruvbox');
    expect(document.getElementById('duckypad-theme')?.textContent).toContain('--p-dark0: #282828;');
  });
});
