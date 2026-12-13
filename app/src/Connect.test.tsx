// Slice 4.9: Connect and Save with a device. The core (here the fake, `transport/fake-connect.ts` and
// `fake-save.ts`) scans, picks, gates the firmware, loads and asks every question; these tests check that
// the page sends Connect, shows each question and the picker, sends the answer picked, and shows the
// firmware label and the status texts of a device load and Save. The dialog order is pinned in Python.
import { act, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { App } from './App';
import { PICKER_HEADING } from './DevicePicker';
import { FakeCore } from './transport/fake';
import type { FakeConnectSetup } from './transport/fake-connect';

type User = ReturnType<typeof userEvent.setup>;

const status = () => screen.getByTestId('status');
const connectButton = () => screen.getByRole('button', { name: /^(Connect|Connecting\.\.\.)$/ });
const saveButton = () => screen.getByRole('button', { name: /^(Save|Saving\.\.\.)$/ });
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
  it('loads a Pro over its drive: busy while connecting, then the drive, the profiles and the firmware label', async () => {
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
    expect(status()).toHaveTextContent('duckyPad Pro drive');
    expect(status()).toHaveTextContent('E:\\');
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
    expect(status()).toHaveTextContent('duckyPad 2020 over USB');
    expect(status()).toHaveTextContent('/appdata/hid_dump');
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
    await vi.waitFor(() => expect(status()).toHaveTextContent('duckyPad 2020 over USB'));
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
    await vi.waitFor(() => expect(status()).toHaveTextContent('duckyPad Pro drive'));
    expect(answers(core)).toEqual([-1, 0]);

    await user.click(await vi.waitFor(() => { expect(connectButton()).toBeEnabled(); return connectButton(); }));
    picker = await screen.findByRole('dialog', { name: 'Select a duckyPad' });
    await user.click(within(picker).getAllByRole('option')[1]);
    await user.click(within(picker).getByRole('button', { name: 'Select' }));
    await vi.waitFor(() => expect(status()).toHaveTextContent('duckyPad 2020 over USB'));
    expect(answers(core)).toEqual([-1, 0, 1]);
  });

  it('shows the firmware gate: OK opens the guide, Connect stops and the previous target stays', async () => {
    const { core, user } = await start();
    await user.click(connectButton());
    await vi.waitFor(() => expect(status()).toHaveTextContent('Firmware (3.2.0): Up to date'));
    core.connectSetup = { ...core.connectSetup, devices: [{ ...PRO, firmware: '2.9.0' }] };

    await user.click(connectButton());
    const gate = await question('Info');
    expect(gate).toHaveTextContent('duckyPad firmware too old!');
    expect(gate).toHaveTextContent('Supported: Between 3.0.0 and 3.10.0.');
    await user.click(within(gate).getByRole('button', { name: 'OK' }));
    await vi.waitFor(() => expect(core.opened).toEqual(['link:firmware_guide']));
    await vi.waitFor(() => expect(connectButton()).toBeEnabled());
    expect(status()).toHaveTextContent('duckyPad Pro drive');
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

  it('asks before replacing unsaved edits, No by default, and No keeps them', async () => {
    const { core, user } = await start();
    await user.click(connectButton());
    await vi.waitFor(() => expect(saveButton()).toBeEnabled());
    act(() => core.publish({ unsaved: true }));
    await user.click(await vi.waitFor(() => { expect(connectButton()).toBeEnabled(); return connectButton(); }));
    const ask = await question('Unsaved changes');
    expect(ask).toHaveTextContent('Connect without saving?');
    expect(within(ask).getByRole('button', { name: 'No' })).toHaveFocus();
    await user.keyboard('{Enter}');
    await vi.waitFor(() => expect(answers(core)).toEqual([false]));
    expect(screen.getByText('Unsaved', { exact: true })).toBeInTheDocument();
  });

  it('keeps the old profiles read-only after a load that failed past the firmware gate (DV-15)', async () => {
    const { core, user } = await start();
    await user.click(connectButton());
    await vi.waitFor(() => expect(saveButton()).toBeEnabled());
    core.connectSetup = { ...core.connectSetup, driveTimeout: true };
    await user.click(connectButton());
    const oops = await question('Oops');
    expect(oops).toHaveTextContent("duckyPad didn't show up in time!");
    await user.click(within(oops).getByRole('button', { name: 'OK' }));
    await vi.waitFor(() => expect(status()).toHaveTextContent('Editing is off until a load: press Connect or Open folder.'));
    expect(saveButton()).toBeDisabled();
    expect(screen.getByRole('tab', { name: 'Shortcuts' })).toHaveAttribute('aria-disabled', 'true');
    expect(connectButton()).toBeEnabled();
  });
});

describe('Save to a device', () => {
  async function connected(setup: Partial<FakeConnectSetup> = {}) {
    const started = await start(setup);
    await started.user.click(connectButton());
    await vi.waitFor(() => expect(saveButton()).toBeEnabled());
    return started;
  }

  it('ejects a Pro, opens the selected profile on it and says "Done!"', async () => {
    const { core, user } = await connected();
    await user.click(saveButton());
    await answer(user, 'Save these changes?', 'Save');
    await vi.waitFor(() => expect(status()).toHaveTextContent('Done!'));
    const lines = core.emitted.filter((m) => m.type === 'status').map((m) => m.type === 'status' && m.text);
    expect(lines.slice(lines.indexOf('Ejecting...'))).toEqual(['Ejecting...', 'Opening Shortcuts on the duckyPad...', 'Done!']);
    expect(status().querySelector('.dot')).toHaveClass('ok');
  });

  it('warns "Do not unplug yet" when the eject times out, and keeps an amber "Saved, but not ejected"', async () => {
    const { core, user } = await connected();
    core.saveSetup = { ...core.saveSetup, eject: 'timeout' };
    act(() => core.publish({ unsaved: true }));
    await user.click(saveButton());
    await answer(user, 'Save these changes?', 'Save');
    const warning = await question('Do not unplug yet');
    expect(warning).toHaveTextContent('still ejecting after 30 seconds');
    await user.click(within(warning).getByRole('button', { name: 'OK' }));
    await vi.waitFor(() => expect(status()).toHaveTextContent('Saved, but not ejected'));
    expect(status().querySelector('.dot')).toHaveClass('warn');
    expect(screen.queryByText('Unsaved', { exact: true })).toBeNull();
  });

  it('keeps the edits unsaved and says to Save again when the eject is not confirmed (B76)', async () => {
    const { core, user } = await connected();
    core.saveSetup = { ...core.saveSetup, eject: 'unconfirmed' };
    await user.click(saveButton());
    await answer(user, 'Save these changes?', 'Save');
    await answer(user, 'Do not unplug yet', 'OK');
    await vi.waitFor(() => expect(status()).toHaveTextContent('Save did not finish'));
    expect(status()).toHaveTextContent('The duckyPad may hold old and new files. Save again.');
    expect(screen.getByText('Unsaved', { exact: true })).toBeInTheDocument();
  });

  it('saves a 2020 over HID with the sync progress, then "Done!"', async () => {
    const { core, user } = await connected({ devices: [DP20] });
    await user.click(saveButton());
    await answer(user, 'Save these changes?', 'Save');
    await vi.waitFor(() => expect(status()).toHaveTextContent('Done!'));
    expect(core.emitted).toContainEqual({ type: 'progress', text: 'Saving: profile_Shortcuts/config.txt' });
    expect(core.emitted.some((m) => m.type === 'status' && m.text === 'Ejecting...')).toBe(false);
    expect(status()).toHaveTextContent('duckyPad 2020 over USB');
  });
});
