// F8 S4: the pad copies in the page. The pad list, New and Rename pad copy, the empty screen's list, the status bar
// of §7 (the copy, its pad, "N unsaved", the Deploy line, Save and Deploy), the marks and the two settings. The core's
// side is pinned in Python (test_pad_copies.py); the fake follows it (`transport/fake-pad-copies.ts`).
import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { App } from './App';
import type { Command, LibraryCopyView } from './generated/core-protocol';
import { FakeCore } from './transport/fake';

type User = ReturnType<typeof userEvent.setup>;

const status = () => screen.getByTestId('status');
const button = (name: string | RegExp) => screen.getByRole('button', { name });
const deployButton = () => button(/^(Deploy|Deploying\.\.\.)$/);
/** Deploy can run. Not `toBeEnabled`, which passes on a button that is off but keeps its focus (`aria-disabled`). */
const deployIsOn = () => {
  expect(deployButton()).toBeEnabled();
  expect(deployButton()).not.toHaveAttribute('aria-disabled', 'true');
};
const saveButton = () => button(/^(Save|Saving\.\.\.)$/);
const commands = (core: FakeCore): Command[] => core.sent.flatMap((m) => (m.type === 'cmd' ? [m.command] : []));
const named = (core: FakeCore, name: Command['name']) => commands(core).filter((c) => c.name === name);
const DESK: LibraryCopyView = { folder: 'new-1', pad_name: 'Desk', model: '2020', serial: null, last_deploy: null };

async function start(core = new FakeCore()) {
  const user = userEvent.setup();
  render(<App transport={core} />);
  await waitFor(() => expect(button('Open folder')).toBeEnabled());
  return { core, user };
}

async function connect(user: User) {
  await user.click(button('Connect'));
  await waitFor(deployIsOn);
}

/** Goes to a room of the rail (F24 B3). */
async function room(user: User, name: 'Edit profiles' | 'Device' | 'Settings') {
  await user.click(within(screen.getByRole('navigation', { name: 'Rooms' })).getByRole('button', { name: new RegExp(`^${name}`) }));
  return name === 'Edit profiles' ? null : within(await screen.findByRole('main', { name }));
}

/** Send one command as a page control would; the fake takes it at once. */
function command(core: FakeCore, id: number, cmd: Command) {
  act(() => void core.send({ type: 'cmd', id, command: cmd }));
}

beforeEach(() => localStorage.clear());

describe('the status bar with a pad copy (F8 §7)', () => {
  it('names the copy and its pad, then the Deploy line, Save and Deploy, in that order', async () => {
    const { user } = await start();
    expect(screen.queryByRole('button', { name: 'Deploy' })).toBeNull(); // nothing open: no Deploy
    await connect(user);
    expect(status()).toHaveTextContent('duckyPad Pro');
    expect(status()).toHaveTextContent('duckyPad Pro connected');
    const actions = document.querySelector('.statusbar .actions')!;
    const order = [...actions.querySelectorAll('.deploy-line, button')].map((e) => e.textContent);
    expect(order.slice(-3)).toEqual(['On the pad', 'Save', 'Deploy']);
    expect(saveButton()).not.toHaveClass('primary');
    expect(deployButton()).not.toHaveClass('primary');
  });

  it('counts the unsaved profiles, marks the row and the key, and makes Save the accent', async () => {
    const { core, user } = await start();
    await connect(user);
    command(core, 900, { name: 'move_key', source: 0, destination: 5 });
    await waitFor(() => expect(screen.getByText('1 unsaved')).toBeInTheDocument());
    expect(saveButton()).toHaveClass('primary');
    expect(screen.getByRole('tab', { name: 'Shortcuts' }).querySelector('.unsaved-mark')).not.toBeNull();
    expect(document.getElementById('profile-facts-0')).toHaveTextContent('unsaved changes');
    const marked = [...document.querySelectorAll('.cap.key-unsaved')].map((cap) => cap.getAttribute('data-slot'));
    expect(marked).toEqual(['0', '5']);

    await user.click(saveButton()); // a pad copy: no preview
    await waitFor(() => expect(screen.getByText('Not deployed (1 profile)')).toBeInTheDocument());
    expect(document.querySelectorAll('.cap.key-unsaved')).toHaveLength(0);
    expect(deployButton()).toHaveClass('primary');
    expect(saveButton()).not.toHaveClass('primary');
  });
});

describe('Deploy (J19: Deploy, then Deploy in the preview)', () => {
  it('writes the saved copy to the pad in two clicks', async () => {
    const { core, user } = await start();
    await connect(user);
    command(core, 900, { name: 'move_key', source: 0, destination: 5 });
    await user.click(saveButton());
    await waitFor(() => expect(deployButton()).toHaveClass('primary'));
    await user.click(deployButton());
    const preview = await screen.findByRole('alertdialog', { name: 'Deploy these changes?' });
    expect(preview).toHaveTextContent('Changed 1Shortcuts');
    await user.click(within(preview).getByRole('button', { name: 'Deploy' }));
    await waitFor(() => expect(screen.getByText('On the pad')).toBeInTheDocument());
    expect(status()).toHaveTextContent('Done!');
  });

  it('is off, with the reason, while the copy is not linked or its pad not connected', async () => {
    const { core } = await start();
    command(core, 900, { name: 'new_pad_copy', model: 'pro', pad_name: 'Desk' });
    await waitFor(() => expect(status()).toHaveTextContent('Desk'));
    expect(status()).toHaveTextContent('Not linked to a duckyPad Pro yet');
    expect(screen.getByText('Not deployed yet')).toBeInTheDocument();
    expect(deployButton()).toHaveAttribute('aria-disabled', 'true');
    expect(deployButton()).toHaveAttribute('title', expect.stringContaining('link it'));
  });

  it('is off, with the reason, in the status bar and the palette while the copy did not load after a pull', async () => {
    const { core, user } = await start();
    await connect(user);
    act(() => core.publish({ editable: false }));
    await waitFor(() => expect(deployButton()).toHaveAttribute('aria-disabled', 'true'));
    expect(deployButton()).toHaveAttribute('title', expect.stringContaining('did not load'));
    await user.click(deployButton());
    await user.keyboard('{Control>}k{/Control}');
    const palette = await screen.findByRole('dialog', { name: 'Command palette' });
    const deploy = within(palette).getByRole('option', { name: /^Deploy/ });
    expect(deploy).toHaveAttribute('aria-disabled', 'true');
    await user.click(deploy);
    expect(named(core, 'deploy')).toEqual([]);
  });

  it('shows why when Connect finds that the copy does not load, and loads it once it is repaired', async () => {
    const { core, user } = await start();
    await connect(user);
    act(() => core.publish({ editable: false }));
    core.padCopySetup = { ...core.padCopySetup, broken: true };
    await user.keyboard('{Control>}{Shift>}k{/Shift}{/Control}');
    const why = await screen.findByRole('alertdialog', { name: 'Pad copy' });
    expect(why).toHaveTextContent('did not load, so Connect stopped');
    await user.click(within(why).getByRole('button', { name: 'OK' }));
    await waitFor(() => expect(screen.queryByRole('alertdialog')).toBeNull());
    expect(deployButton()).toHaveAttribute('aria-disabled', 'true');

    core.padCopySetup = { ...core.padCopySetup, broken: false };
    await user.keyboard('{Control>}{Shift>}k{/Shift}{/Control}');
    await waitFor(deployIsOn);
  });

  it('skips its preview with "Show Deploy preview" off', async () => {
    const { core, user } = await start();
    const settings = (await room(user, 'Settings'))!;
    await user.click(settings.getByRole('checkbox', { name: 'Show Deploy preview' }));
    await waitFor(() => expect(named(core, 'set_deploy_preview')).toEqual([{ name: 'set_deploy_preview', on: false }]));
    expect(localStorage.getItem('duckypad.deployPreview')).toBe('off');
    await room(user, 'Edit profiles');
    await connect(user);
    await user.click(deployButton());
    await waitFor(() => expect(status()).toHaveTextContent('Done!'));
    expect(screen.queryByRole('alertdialog')).toBeNull();
    // Owner issue 17: Deploy ends in its modal, which says so until Close.
    const done = screen.getByRole('dialog', { name: /^Deployed to / });
    await user.click(within(done).getByRole('button', { name: 'Close' }));
    await waitFor(() => expect(screen.queryByRole('dialog', { name: /^Deployed to / })).toBeNull());
  });
});

describe('the pad list (F8 §6)', () => {
  it('lists the copies in the Device room and opens another one', async () => {
    const core = new FakeCore();
    core.padCopySetup = { ...core.padCopySetup, copies: [DESK] };
    const { user } = await start(core);
    await connect(user);
    const device = (await room(user, 'Device'))!;
    const list = device.getByRole('list', { name: 'Pad copies' });
    const rows = within(list).getAllByRole('listitem').map((li) => li.textContent);
    expect(rows).toEqual([expect.stringContaining('Desk'), expect.stringMatching(/duckyPad Pro \(open\).*serial DP24-4F21/)]);
    await user.click(within(list).getByRole('button', { name: 'Open Desk' }));
    await waitFor(() => expect(status()).toHaveTextContent('Desk'));
    expect(named(core, 'open_pad_copy')).toEqual([{ name: 'open_pad_copy', folder: 'new-1' }]);
  });

  it('lists the copies in the Pad copies dialog of the command palette', async () => {
    const core = new FakeCore();
    core.padCopySetup = { ...core.padCopySetup, copies: [DESK] };
    const { user } = await start(core);
    await connect(user);
    await user.keyboard('{Control>}k{/Control}');
    await user.keyboard('Pad copies');
    await user.click(await within(await screen.findByRole('dialog', { name: 'Command palette' })).findByRole('option', { name: /^Pad copies\.\.\./ }));
    const dialog = await screen.findByRole('dialog', { name: 'Pad copies' });
    await user.click(within(dialog).getByRole('button', { name: 'Open Desk' }));
    await waitFor(() => expect(status()).toHaveTextContent('Desk'));
    expect(screen.queryByRole('dialog', { name: 'Pad copies' })).toBeNull();
  });

  it('New pad copy starts on the connected pad\'s model (owner issue 6)', async () => {
    const { user } = await start();
    await connect(user);
    const device = (await room(user, 'Device'))!;
    await user.click(device.getByRole('button', { name: 'New pad copy...' }));
    const dialog = await screen.findByRole('dialog', { name: 'New pad copy' });
    expect(within(dialog).getByRole('radio', { name: 'duckyPad Pro' })).toBeChecked();
  });

  it('makes a new copy of the model chosen and renames the open one', async () => {
    const { core, user } = await start();
    const device = (await room(user, 'Device'))!;
    await user.click(device.getByRole('button', { name: 'New pad copy...' }));
    let dialog = await screen.findByRole('dialog', { name: 'New pad copy' });
    expect(within(dialog).getByRole('button', { name: 'Make the copy' })).toBeDisabled();
    await user.type(within(dialog).getByRole('textbox', { name: 'Name' }), 'Spare');
    // Owner issue 6: no pad is connected, so neither model is picked and the copy waits for one.
    const model = within(within(dialog).getByRole('group', { name: 'Model' }));
    expect(model.getAllByRole('radio').map((radio) => (radio as HTMLInputElement).checked)).toEqual([false, false]);
    expect(within(dialog).getByRole('button', { name: 'Make the copy' })).toBeDisabled();
    expect(within(dialog).getByText('Pick the model the copy is for: Pro or 2020.')).toBeInTheDocument();
    await user.click(model.getByRole('radio', { name: 'duckyPad 2020' }));
    await user.click(within(dialog).getByRole('button', { name: 'Make the copy' }));
    await waitFor(() => expect(named(core, 'new_pad_copy')).toEqual([{ name: 'new_pad_copy', model: '2020', pad_name: 'Spare' }]));
    await waitFor(() => expect(status()).toHaveTextContent('Spare'));

    await user.click(device.getByRole('button', { name: 'Rename pad copy...' }));
    dialog = await screen.findByRole('dialog', { name: 'Rename pad copy' });
    const name = within(dialog).getByRole('textbox', { name: 'Name' });
    expect(name).toHaveValue('Spare');
    await user.clear(name);
    await user.type(name, 'Office{Enter}');
    await waitFor(() => expect(status()).toHaveTextContent('Office'));
    expect(named(core, 'rename_pad_copy')).toEqual([{ name: 'rename_pad_copy', pad_name: 'Office' }]);
  });

  it('shows on the empty screen, where Open opens a copy', async () => {
    const core = new FakeCore();
    core.padCopySetup = { ...core.padCopySetup, copies: [DESK] };
    const { user } = await start(core);
    const list = await screen.findByRole('list', { name: 'Pad copies' });
    expect(list).toHaveTextContent('not linked to a duckyPad yet, never deployed');
    await user.click(within(list).getByRole('button', { name: 'Open Desk' }));
    await waitFor(() => expect(status()).toHaveTextContent('Desk'));
  });

  it('offers each other copy in the command palette', async () => {
    const core = new FakeCore();
    core.padCopySetup = { ...core.padCopySetup, copies: [DESK] };
    const { user } = await start(core);
    await user.keyboard('{Control>}k{/Control}');
    const palette = await screen.findByRole('dialog');
    await user.keyboard('Open pad copy');
    expect(await within(palette).findByRole('option', { name: /Open pad copy: Desk/ })).toBeInTheDocument();
  });
});

describe('Device: Profile library folder (F8 §1)', () => {
  it('shows the folder, changes it with the folder picker and goes back to the default', async () => {
    const { core, user } = await start();
    const dialog = (await room(user, 'Device'))!.getByRole('region', { name: 'Profile library folder' });
    expect(within(dialog).getByLabelText('Library folder')).toHaveTextContent('/home/user/.duckypad_config');
    await user.click(within(dialog).getByRole('button', { name: 'Change...' }));
    await waitFor(() => expect(within(dialog).getByLabelText('Library folder')).toHaveTextContent('/example/profiles'));
    expect(localStorage.getItem('duckypad.libraryRoot')).toBe('/example/profiles');
    await user.click(within(dialog).getByRole('button', { name: 'Use ~/.duckypad_config' }));
    await waitFor(() => expect(within(dialog).getByLabelText('Library folder')).toHaveTextContent('/home/user/.duckypad_config'));
    expect(named(core, 'set_library_root').map((c) => c.name === 'set_library_root' && c.path)).toEqual([null, '/example/profiles', null]);
    expect(localStorage.getItem('duckypad.libraryRoot')).toBeNull();
    vi.restoreAllMocks();
  });

  it('is in the command palette too: change it, then go back to the default', async () => {
    const { core, user } = await start();
    const run = async (name: RegExp) => {
      await user.keyboard('{Control>}k{/Control}');
      const palette = await screen.findByRole('dialog', { name: 'Command palette' });
      await user.keyboard('library folder');
      await user.click(await within(palette).findByRole('option', { name }));
    };
    await waitFor(() => expect(named(core, 'set_library_root')).toHaveLength(1)); // the start's
    await run(/Change profile library folder/);
    await waitFor(() => expect(localStorage.getItem('duckypad.libraryRoot')).toBe('/example/profiles'));
    await run(/Use the default profile library folder/);
    await waitFor(() => expect(localStorage.getItem('duckypad.libraryRoot')).toBeNull());
    expect(named(core, 'set_library_root').map((c) => c.name === 'set_library_root' && c.path)).toEqual([null, '/example/profiles', null]);
  });
});

describe('every pad copy action is in the command palette (owner rule 2026-12-16)', () => {
  it('lists the pad list, New and Rename pad copy, Save, Deploy and the library folder', async () => {
    const { user } = await start();
    await connect(user);
    await user.keyboard('{Control>}k{/Control}');
    const palette = await screen.findByRole('dialog', { name: 'Command palette' });
    for (const name of ['Pad copies...', 'New pad copy...', 'Rename pad copy...', 'Save', 'Deploy',
      'Change profile library folder...', 'Use the default profile library folder (~/.duckypad_config)']) {
      expect(within(palette).getByRole('option', { name: new RegExp(`^${name.replace(/[.()~]/g, '\\$&')}`) })).toBeInTheDocument();
    }
  });
});
