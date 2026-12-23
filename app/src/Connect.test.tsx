// Slice 4.9 and F8: Connect and Deploy. The core (here the fake, `transport/fake-connect.ts`, `fake-pad-copies.ts`
// and `fake-save.ts`) scans, picks, gates the firmware, opens the pad's copy and asks every question; these tests
// check that the page sends Connect, shows each question and the picker, sends the answer picked, and shows the
// firmware label, the copy and the status texts of a Deploy. The dialog order is pinned in Python.
import { act, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { App } from './App';
import { PICKER_HEADING } from './DevicePicker';
import { FakeCore } from './transport/fake';
import type { FakeConnectSetup } from './transport/fake-connect';

type User = ReturnType<typeof userEvent.setup>;

const status = () => screen.getByTestId('status');
const connectButton = () => screen.getByRole('button', { name: /^(Connect|Connecting\.\.\.|Connected)$/ });
/** Connect while the pad is connected: the status bar's button reads Connected and is off; Ctrl+Shift+K still runs it. */
const connectAgain = async (user: ReturnType<typeof userEvent.setup>) => {
  await vi.waitFor(() => expect(connectButton()).toHaveTextContent(/^Connect(ed)?$/));
  await user.keyboard('{Control>}{Shift>}K{/Shift}{/Control}');
};
const saveButton = () => screen.getByRole('button', { name: /^(Save|Saving\.\.\.)$/ });
const deployButton = () => screen.getByRole('button', { name: /^(Deploy|Deploying\.\.\.)$/ });
const answers = (core: FakeCore) => core.sent.filter((m) => m.type === 'answer').map((m) => m.value);
const PRO = { model: 'pro', serial: 'DP24-4F21', firmware: '3.2.0' } as const;
const DP20 = { model: 'dp20', serial: 'D20-7', firmware: '3.1.0' } as const;

async function start(setup: Partial<FakeConnectSetup> = {}) {
  const core = new FakeCore();
  core.connectSetup = { ...core.connectSetup, ...setup };
  const user = userEvent.setup();
  render(<App transport={core} />);
  await vi.waitFor(() => expect(connectButton()).toBeEnabled());
  return { core, user };
}

async function question(title: string) {
  return screen.findByRole('alertdialog', { name: title });
}

async function answer(user: User, title: string, button: string) {
  await user.click(within(await question(title)).getByRole('button', { name: button }));
}

describe('Connect', () => {
  it('opens a Pro\'s copy: busy while connecting, then the copy, the profiles and the firmware label', async () => {
    const { core, user } = await start();
    expect(status()).toHaveTextContent('Firmware: Unknown');
    act(() => core.startOperation('connect'));
    await vi.waitFor(() => expect(connectButton()).toHaveTextContent('Connecting...'));
    expect(connectButton()).toBeDisabled();
    act(() => core.status('duckyPad detected! Waiting for storage... 19'));
    await vi.waitFor(() => expect(status()).toHaveTextContent('duckyPad detected! Waiting for storage... 19'));
    expect(status()).toHaveTextContent('Connecting...');
    act(() => core.endOperation());

    await user.click(await vi.waitFor(() => { expect(connectButton()).toBeEnabled(); return connectButton(); }));
    await screen.findByRole('heading', { name: 'Shortcuts' });
    expect(status()).toHaveTextContent('duckyPad Pro connected'); // F8: the editor holds the pad's copy, not its drive
    expect(screen.getByText('On the pad')).toBeInTheDocument();
    expect(status()).toHaveTextContent('Firmware (3.2.0): Up to date');
    expect(screen.queryByRole('button', { name: /Firmware/ })).toBeNull();
    await vi.waitFor(() => expect(saveButton()).toBeEnabled());
    // The core asked for the pending text after accepting Connect, and the page answered.
    const kinds = core.sent.map((m) => (m.type === 'cmd' ? m.command.name : m.type));
    expect(kinds.slice(kinds.indexOf('connect'))).toContain('flushed');
  });

  it('loads a 2020 over HID and offers its firmware update as a link the core opens', async () => {
    const { core, user } = await start({ devices: [DP20], fwUpdate: 'update_available' });
    await user.click(connectButton());
    const update = await screen.findByRole('button', { name: 'Firmware (3.1.0): Update available! Click me!' });
    expect(status()).toHaveTextContent('duckyPad 2020 connected');
    expect(core.emitted).toContainEqual({ type: 'progress', text: 'Loading /profile_info.txt' });
    await user.click(update);
    await vi.waitFor(() => expect(core.opened).toEqual(['link:firmware_update']));
  });

  it('shows "not found" with its tips: Cancel keeps the empty page, OK opens a folder', async () => {
    const { user } = await start({ devices: [] });
    await user.click(connectButton());
    const notFound = await question('Info');
    expect(notFound).toHaveTextContent('duckyPad not found!');
    expect(notFound).toHaveTextContent('Try Another Cable');
    await user.click(within(notFound).getByRole('button', { name: 'Cancel' }));
    await vi.waitFor(() => expect(connectButton()).toBeEnabled());
    expect(screen.getByText('No duckyPad loaded')).toBeInTheDocument();

    await user.click(connectButton());
    await answer(user, 'Info', 'OK');
    for (const name of ['Open as Pro', 'Use on Pro']) await user.click(within(await screen.findByRole('alertdialog')).getByRole('button', { name }));
    await vi.waitFor(() => expect(status()).toHaveTextContent('Local folder (duckyPad Pro)'));
    expect(status()).toHaveTextContent('Firmware: Unknown');
  });

  it('shows the failed scan text the core sends, and its OK opens a folder', async () => {
    const { core, user } = await start({ devices: null });
    await user.click(connectButton());
    const failed = await question('Info');
    expect(failed).toHaveTextContent("duckyPad detected, but I couldn't talk to it!");
    await user.click(within(failed).getByRole('button', { name: 'OK' }));
    await vi.waitFor(() => expect(core.sent.at(-1)).toMatchObject({ type: 'answer', value: '/example/profiles' }));
  });

  it('picks one of several duckyPads in a picker with columns; Select needs a row, Enter picks', async () => {
    const { core, user } = await start({ devices: [PRO, DP20] });
    await user.click(connectButton());
    const picker = await screen.findByRole('dialog', { name: 'Select a duckyPad' });
    expect(picker).toHaveTextContent(PICKER_HEADING);
    expect(picker).toHaveTextContent('ModelSerialFirmware');
    const rows = within(picker).getAllByRole('option');
    expect(rows.map((row) => row.textContent)).toEqual(['duckyPad ProDP24-4F213.2.0', 'duckyPad(2020)D20-73.1.0']);
    await user.click(within(picker).getByRole('button', { name: 'Select' }));
    expect(screen.getByRole('dialog', { name: 'Select a duckyPad' })).toBeInTheDocument(); // no row picked: nothing

    rows[1].focus();
    await user.keyboard('{Enter}');
    await vi.waitFor(() => expect(status()).toHaveTextContent('duckyPad 2020 connected'));
    expect(answers(core)).toEqual([1]);
  });

  it('picks a duckyPad by double click or Select, and Escape cancels Connect', async () => {
    const { core, user } = await start({ devices: [PRO, DP20] });
    await user.click(connectButton());
    let picker = await screen.findByRole('dialog', { name: 'Select a duckyPad' });
    await user.keyboard('{Escape}');
    await vi.waitFor(() => expect(answers(core)).toEqual([-1]));
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(status()).toHaveTextContent('Not connected');

    await user.click(await vi.waitFor(() => { expect(connectButton()).toBeEnabled(); return connectButton(); }));
    picker = await screen.findByRole('dialog', { name: 'Select a duckyPad' });
    await user.dblClick(within(picker).getAllByRole('option')[0]);
    await vi.waitFor(() => expect(status()).toHaveTextContent('duckyPad Pro connected'));
    expect(answers(core)).toEqual([-1, 0]);
    expect(connectButton()).toHaveTextContent('Connected');
    expect(connectButton()).toHaveAttribute('aria-disabled', 'true');

    await connectAgain(user);
    picker = await screen.findByRole('dialog', { name: 'Select a duckyPad' });
    await user.click(within(picker).getAllByRole('option')[1]);
    await user.click(within(picker).getByRole('button', { name: 'Select' }));
    await vi.waitFor(() => expect(status()).toHaveTextContent('duckyPad 2020 connected'));
    expect(answers(core)).toEqual([-1, 0, 1]);
  });

  it('shows the firmware gate: OK opens the guide, Connect stops and the previous target stays', async () => {
    const { core, user } = await start();
    await user.click(connectButton());
    await vi.waitFor(() => expect(status()).toHaveTextContent('Firmware (3.2.0): Up to date'));
    core.connectSetup = { ...core.connectSetup, devices: [{ ...PRO, firmware: '2.9.0' }] };

    await connectAgain(user);
    const gate = await question('Info');
    expect(gate).toHaveTextContent('duckyPad firmware too old!');
    expect(gate).toHaveTextContent('Supported: Between 3.0.0 and 3.10.0.');
    await user.click(within(gate).getByRole('button', { name: 'OK' }));
    await vi.waitFor(() => expect(core.opened).toEqual(['link:firmware_guide']));
    await vi.waitFor(() => expect(connectButton()).toHaveTextContent('Connected'));
    expect(status()).toHaveTextContent('duckyPad Pro connected');
    expect(status()).toHaveTextContent('Firmware (3.2.0): Up to date');
    expect(saveButton()).toBeEnabled();
  });

  it('says so for a model the app does not know (DV-9)', async () => {
    const { user } = await start({ devices: [{ model: 'unknown', serial: 'X1', firmware: '4.0.0' }] });
    await user.click(connectButton());
    const error = await question('Unknown duckyPad');
    expect(error).toHaveTextContent('This duckyPad reports a model this app does not know (firmware 4.0.0).');
    await user.click(within(error).getByRole('button', { name: 'OK' }));
    await vi.waitFor(() => expect(status()).toHaveTextContent('Not connected'));
  });

  it('keeps the unsaved edits of the open copy when Connect opens that copy again, and asks nothing', async () => {
    const { core, user } = await start();
    await user.click(connectButton());
    await vi.waitFor(() => expect(saveButton()).toBeEnabled());
    act(() => core.publish({ unsaved: true }));
    await connectAgain(user);
    await vi.waitFor(() => expect(connectButton()).toHaveTextContent('Connected'));
    expect(screen.queryByRole('alertdialog')).toBeNull();
    expect(answers(core)).toEqual([]);
    expect(screen.getByText(/^(\d+ )?[Uu]nsaved$/)).toBeInTheDocument();
  });

  it('asks before replacing the unsaved edits of an opened folder, No by default, and No keeps them', async () => {
    const { core, user } = await start();
    act(() => core.publish({ unsaved: true }));
    await user.click(connectButton());
    const ask = await question('Unsaved changes');
    expect(ask).toHaveTextContent('Connect without saving?');
    expect(within(ask).getByRole('button', { name: 'No' })).toHaveFocus();
    await user.keyboard('{Enter}');
    await vi.waitFor(() => expect(answers(core)).toEqual([false]));
    expect(screen.getByText(/^(\d+ )?[Uu]nsaved$/)).toBeInTheDocument();
  });

  it('keeps the edits on when the duckyPad does not load', async () => {
    const { core, user } = await start();
    await user.click(connectButton());
    await vi.waitFor(() => expect(saveButton()).toBeEnabled());
    core.connectSetup = { ...core.connectSetup, driveTimeout: true };
    await connectAgain(user);
    const oops = await question('Oops');
    expect(oops).toHaveTextContent("duckyPad didn't show up in time!");
    await user.click(within(oops).getByRole('button', { name: 'OK' }));
    await vi.waitFor(() => expect(connectButton()).not.toHaveTextContent('Connecting...'));
    await vi.waitFor(() => expect(saveButton()).not.toHaveAttribute('aria-disabled', 'true'));
    expect(saveButton()).toBeEnabled();
  });

  it('shows the profiles read-only while the core has the edits off (DV-15)', async () => {
    const { core, user } = await start();
    await user.click(connectButton());
    await vi.waitFor(() => expect(saveButton()).toBeEnabled());
    act(() => core.publish({ editable: false }));
    await vi.waitFor(() => expect(status()).toHaveTextContent('Editing is off until a load: press Connect or Open folder.'));
    expect(saveButton()).toBeDisabled();
    expect(screen.getByRole('tab', { name: 'Shortcuts' })).toHaveAttribute('aria-disabled', 'true');
    expect(connectButton()).toBeEnabled();
  });
});

describe('Deploy to a device (F8)', () => {
  async function connected(setup: Partial<FakeConnectSetup> = {}) {
    const started = await start(setup);
    await started.user.click(connectButton());
    await vi.waitFor(() => expect(deployButton()).toBeEnabled());
    return started;
  }

  /** Edit the shown profile's name and Save it into the copy: the copy is then not on the pad. */
  async function savedEdit(core: FakeCore, user: User) {
    act(() => core.publish({ unsaved: true }));
    await user.click(saveButton());
    await vi.waitFor(() => expect(saveButton()).toBeEnabled());
  }

  it('Save writes the copy: no preview, no eject, and Deploy stays quiet while the pad has the copy', async () => {
    const { core, user } = await connected();
    expect(deployButton()).not.toHaveClass('primary');
    await savedEdit(core, user);
    expect(screen.queryByRole('alertdialog')).toBeNull();
    expect(core.emitted.some((m) => m.type === 'status' && m.text === 'Ejecting...')).toBe(false);
  });

  it('ejects a Pro, opens the selected profile on it and says "Done!"', async () => {
    const { core, user } = await connected();
    await user.click(deployButton());
    await answer(user, 'Deploy these changes?', 'Deploy');
    await vi.waitFor(() => expect(status()).toHaveTextContent('Done!'));
    const lines = core.emitted.filter((m) => m.type === 'status').map((m) => m.type === 'status' && m.text);
    expect(lines.slice(lines.indexOf('Ejecting...'))).toEqual(['Ejecting...', 'Opening Shortcuts on the duckyPad...', 'Done!']);
    expect(status().querySelector('.dot')).toHaveClass('ok');
    expect(screen.getByText('On the pad')).toBeInTheDocument();
  });

  it('saves unsaved edits into the copy first, then deploys them', async () => {
    const { core, user } = await connected();
    act(() => core.publish({ unsaved: true }));
    await user.click(deployButton());
    await answer(user, 'Deploy these changes?', 'Deploy');
    await vi.waitFor(() => expect(status()).toHaveTextContent('Done!'));
    expect(screen.queryByText(/^(\d+ )?[Uu]nsaved$/)).toBeNull();
  });

  it('warns "Do not unplug yet" when the eject times out, and keeps an amber "Saved, but not ejected"', async () => {
    const { core, user } = await connected();
    core.saveSetup = { ...core.saveSetup, eject: 'timeout' };
    await user.click(deployButton());
    await answer(user, 'Deploy these changes?', 'Deploy');
    const warning = await question('Do not unplug yet');
    expect(warning).toHaveTextContent('still ejecting after 30 seconds');
    await user.click(within(warning).getByRole('button', { name: 'OK' }));
    await vi.waitFor(() => expect(status()).toHaveTextContent('Saved, but not ejected'));
    expect(status().querySelector('.dot')).toHaveClass('warn');
  });

  it('an eject that is not confirmed leaves the pad unknown: the Deploy line says the pad changed (B76)', async () => {
    const { core, user } = await connected();
    core.saveSetup = { ...core.saveSetup, eject: 'unconfirmed' };
    await user.click(deployButton());
    await answer(user, 'Deploy these changes?', 'Deploy');
    await answer(user, 'Do not unplug yet', 'OK');
    await vi.waitFor(() => expect(screen.getByText('Pad changed since last Deploy')).toBeInTheDocument());
    expect(deployButton()).toHaveClass('primary');
  });

  it('deploys a 2020 over HID with the sync progress, then "Done!"', async () => {
    const { core, user } = await connected({ devices: [DP20] });
    await user.click(deployButton());
    await answer(user, 'Deploy these changes?', 'Deploy');
    await vi.waitFor(() => expect(status()).toHaveTextContent('Done!'));
    expect(core.emitted).toContainEqual({ type: 'progress', text: 'Saving: profile_Shortcuts/config.txt' });
    expect(core.emitted.some((m) => m.type === 'status' && m.text === 'Ejecting...')).toBe(false);
    expect(status()).toHaveTextContent('duckyPad 2020 connected');
  });

  it('asks when the pad changed since the last Deploy; Keep my copy marks it', async () => {
    const { core, user } = await connected();
    core.padCopySetup = { ...core.padCopySetup, padChanged: true };
    await connectAgain(user);
    const ask = await question('The duckyPad was changed since your last Deploy');
    expect(within(ask).getByRole('region', { name: 'Changed on the duckyPad' })).toHaveTextContent('Shortcuts');
    expect(within(ask).getAllByRole('button').map((b) => b.textContent)).toEqual(['Cancel', "Use the duckyPad's profiles", 'Keep my copy']);
    expect(within(ask).getByRole('button', { name: 'Cancel' })).toHaveFocus();
    await user.click(within(ask).getByRole('button', { name: 'Keep my copy' }));
    await vi.waitFor(() => expect(screen.getByText('Pad changed since last Deploy')).toBeInTheDocument());
    expect(answers(core)).toEqual([1]);
  });
});
