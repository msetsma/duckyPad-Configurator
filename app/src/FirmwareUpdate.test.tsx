// F17: the firmware update buttons. The core (here the fake, `transport/fake-flash.ts`) runs every check and asks
// every question; these tests check that the page sends `flash_firmware`, shows the confirm, the busy state and the
// steps, sends the answers, and shows how it ended. The core's order is pinned in Python (test_flash_firmware.py).
import { act, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { App } from './App';
import { FakeCore } from './transport/fake';
import type { FakeFlashSetup } from './transport/fake-flash';

type User = ReturnType<typeof userEvent.setup>;

const status = () => screen.getByTestId('status');
const updateButton = () => screen.getByRole('button', { name: /^(Update firmware|Updating firmware\.\.\.)$/ });
const fileButton = () => screen.getByRole('button', { name: 'Flash a file...' });
const connectButton = () => screen.getByRole('button', { name: /^(Connect|Connecting\.\.\.)$/ });
const flashes = (core: FakeCore) =>
  core.sent.flatMap((m) => (m.type === 'cmd' && m.command.name === 'flash_firmware' ? [m.command] : []));

async function start(setup: Partial<FakeFlashSetup> = {}) {
  const core = new FakeCore();
  core.flashSetup = { ...core.flashSetup, ...setup };
  const user = userEvent.setup();
  render(<App transport={core} />);
  await vi.waitFor(() => expect(updateButton()).toBeEnabled());
  return { core, user };
}

async function question(title: string) {
  return screen.findByRole('alertdialog', { name: title });
}

async function answer(user: User, title: string, button: string) {
  await user.click(within(await question(title)).getByRole('button', { name: button }));
}

describe('Firmware update', () => {
  it('is on before a Connect, so a duckyPad the app refuses can be updated', async () => {
    await start();
    expect(updateButton()).toBeEnabled();
    expect(fileButton()).toBeEnabled();
    expect(status()).toHaveTextContent('Firmware: Unknown');
  });

  it('confirms, shows the busy state and the steps, then says done', async () => {
    const { core, user } = await start();
    await user.click(updateButton());
    const confirm = await question('Update firmware');
    expect(confirm).toHaveTextContent('Put firmware 3.3.6 on the duckyPad DP24-4F21');
    expect(flashes(core)).toEqual([{ name: 'flash_firmware', source: 'latest' }]);
    // Busy: both buttons off, the status line names the operation, input is locked.
    expect(updateButton()).toHaveTextContent('Updating firmware...');
    expect(updateButton()).toBeDisabled();
    expect(fileButton()).toBeDisabled();
    expect(connectButton()).toHaveAttribute('aria-disabled', 'true');
    expect(status()).toHaveTextContent('Updating the firmware...');
    expect(screen.getByTestId('busy-overlay')).toBeInTheDocument();
    await user.click(within(confirm).getByRole('button', { name: 'Yes' }));

    const done = await question('Firmware update');
    expect(done).toHaveTextContent('Done: the duckyPad runs 3.3.6.');
    expect(status()).toHaveTextContent('press any key on the duckyPad when it shows "Firmware Found"');
    expect(core.emitted).toContainEqual({ type: 'progress', text: expect.stringContaining('copy DPP_FW_3.3.6') });
    await user.click(within(done).getByRole('button', { name: 'OK' }));
    await vi.waitFor(() => expect(updateButton()).toHaveTextContent('Update firmware'));
    expect(updateButton()).toBeEnabled();
    expect(answers(core)).toEqual([true, null]);
  });

  it('No at the confirm ends it with no message', async () => {
    const { core, user } = await start();
    await user.click(updateButton());
    await answer(user, 'Update firmware', 'No');
    await vi.waitFor(() => expect(updateButton()).toBeEnabled());
    expect(screen.queryByRole('alertdialog')).toBeNull();
    expect(answers(core)).toEqual([false]);
    expect(core.emitted.filter((m) => m.type === 'progress')).toEqual([]);
  });

  it('a firmware file: the shell picks it, then the local file question and the confirm', async () => {
    const { core, user } = await start();
    await user.click(fileButton());
    await answer(user, 'Local firmware file', 'Yes');
    await answer(user, 'Update firmware', 'Yes');
    await answer(user, 'Firmware update', 'OK');
    expect(flashes(core)).toEqual([{ name: 'flash_firmware', source: 'file' }]);
    // The core's askopenfilename was answered with the shell's picker path.
    expect(answers(core)[0]).toBe('/example/profiles');
  });

  it('a 2020 shows the manual DFU steps', async () => {
    const { user } = await start({ outcome: 'dp20' });
    await user.click(updateButton());
    const info = await question('Firmware update');
    expect(info).toHaveTextContent('A duckyPad 2020 updates over USB DFU');
    expect(info).toHaveTextContent('hold its DFU button');
    await user.click(within(info).getByRole('button', { name: 'OK' }));
    await vi.waitFor(() => expect(updateButton()).toBeEnabled());
  });

  it('a flash that stops shows the error', async () => {
    const { user } = await start({ outcome: 'stopped' });
    await user.click(updateButton());
    await answer(user, 'Update firmware', 'Yes');
    const error = await question('Firmware update');
    expect(error).toHaveTextContent('did not answer within 300 s');
  });

  it('is off while another operation runs', async () => {
    const { core } = await start();
    act(() => core.startOperation('save'));
    await vi.waitFor(() => expect(updateButton()).toBeDisabled());
    expect(fileButton()).toBeDisabled();
    act(() => core.endOperation());
    await vi.waitFor(() => expect(updateButton()).toBeEnabled());
  });
});

function answers(core: FakeCore) {
  return core.sent.filter((m) => m.type === 'answer').map((m) => m.value);
}
