// F17: the firmware update buttons. The core (here the fake, `transport/fake-flash.ts`) runs every check and asks
// every question; these tests check that the page sends `flash_firmware` once, shows the confirm, the busy state and
// the steps, sends the answers, and shows how it ended. Since F8 the editor holds the pad copy, never the duckyPad:
// a flash leaves Save on (it writes the copy), but asks about the copy's unsaved edits first, as the flows that leave
// unsaved edits do (owner decision 2026-12-16); Deploy checks the new firmware at its own Connect. The core's order is pinned in Python (test_flash_firmware.py).
import { act, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { App } from './App';
import { FirmwareUpdateButtons } from './DeviceControls';
import type { State } from './generated/core-protocol';
import { FakeCore, type FakeOptions } from './transport/fake';
import { COPY_UNSAVED_TEXT, RECONNECT_TEXT, UNSAVED_TITLE, fakeFlash, type FakeFlashSetup } from './transport/fake-flash';

type User = ReturnType<typeof userEvent.setup>;

const status = () => screen.getByTestId('status');
const updateButton = () => screen.getByRole('button', { name: /^(Update firmware|Updating firmware\.\.\.)$/ });
const fileButton = () => screen.getByRole('button', { name: 'Flash a file...' });
/** The status bar's Connect and Save (the Device room has a Connect of its own). */
const bar = () => within(screen.getByRole('contentinfo'));
const connectButton = () => bar().getByRole('button', { name: /^(Connect|Connecting\.\.\.)$/ });
const saveButton = () => bar().getByRole('button', { name: /^(Save|Saving\.\.\.)$/ });
const flashes = (core: FakeCore) =>
  core.sent.flatMap((m) => (m.type === 'cmd' && m.command.name === 'flash_firmware' ? [m.command] : []));

async function start(setup: Partial<FakeFlashSetup> = {}) {
  const core = new FakeCore();
  core.flashSetup = { ...core.flashSetup, ...setup };
  const user = userEvent.setup();
  render(<App transport={core} />);
  await deviceRoom(user);
  await vi.waitFor(() => expect(updateButton()).toBeEnabled());
  return { core, user };
}

/** The firmware buttons live in the Device room (F24 B3). */
async function deviceRoom(user: User) {
  await user.click(within(screen.getByRole('navigation', { name: 'Rooms' })).getByRole('button', { name: /^Device/ }));
  await screen.findByRole('heading', { level: 1, name: 'Device' });
}

/** Connect the fake's Pro: its pad copy opens and Save is on. */
async function connect(user: User) {
  await user.click(connectButton());
  await vi.waitFor(() => expect(status()).toHaveTextContent('duckyPad Pro connected'));
  await vi.waitFor(() => expect(saveButton()).toBeEnabled());
  await vi.waitFor(() => expect(updateButton()).toBeEnabled());
}

/** Off with a reply due: `aria-disabled`, still focusable (Base UI `focusableWhenDisabled`). */
function offButFocusable(button: HTMLElement) {
  expect(button).toHaveAttribute('aria-disabled', 'true');
  expect(button).not.toHaveAttribute('disabled');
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
    // Busy: both buttons off (focusable while the reply is due), the status line names the operation, input is locked.
    expect(updateButton()).toHaveTextContent('Updating firmware...');
    offButFocusable(updateButton());
    offButFocusable(fileButton());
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
    // The flush comes first, as for every operation.
    await vi.waitFor(() => expect(core.sent.some((m) => m.type === 'flushed')).toBe(true));
    await answer(user, 'Local firmware file', 'Yes');
    await answer(user, 'Update firmware', 'Yes');
    await answer(user, 'Firmware update', 'OK');
    expect(flashes(core)).toEqual([{ name: 'flash_firmware', source: 'file' }]);
    // The core's askopenfilename was answered with the shell's picker path.
    expect(answers(core)[0]).toBe('/example/profiles');
  });

  it('the fake asks the local file question for a given path too, as the core does; No writes nothing', async () => {
    const asked: (string | null)[] = [];
    const progress = vi.fn();
    const changed = vi.fn();
    await fakeFlash({
      setup: () => ({ outcome: 'done' }),
      ask: async (q) => { asked.push(q.title); return false; },
      progress, connected: () => true, unsaved: () => false, copyOpen: () => false, changed,
    }, { name: 'flash_firmware', source: 'file', path: '/fw.bin' });
    expect(asked).toEqual(['Local firmware file']);
    expect(progress).not.toHaveBeenCalled();
    expect(changed).not.toHaveBeenCalled();
  });

  it('a refusal comes before the local file question and writes nothing', async () => {
    const { core, user } = await start({ outcome: 'refused' });
    await user.click(fileButton());
    const error = await question('Firmware update');
    expect(error).toHaveTextContent('No duckyPad found.');
    expect(error).toHaveTextContent('Nothing was written.');
    expect(screen.queryByRole('alertdialog', { name: 'Local firmware file' })).toBeNull();
    await user.click(within(error).getByRole('button', { name: 'OK' }));
    expect(core.emitted.filter((m) => m.type === 'progress')).toEqual([]);
  });

  it('a 2020 asks the local file and version questions before the manual steps', async () => {
    const { user } = await start({ outcome: 'dp20', older: true });
    await user.click(fileButton());
    await answer(user, 'Local firmware file', 'Yes');
    await answer(user, 'Older firmware', 'Yes');
    const info = await question('Firmware update');
    expect(info).toHaveTextContent('A duckyPad 2020 updates over USB DFU');
    await user.click(within(info).getByRole('button', { name: 'OK' }));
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

  it('after a flash with the pad copy open, Save stays on and the firmware label goes', async () => {
    const { user } = await start();
    await connect(user);
    await user.click(updateButton());
    await answer(user, 'Update firmware', 'Yes');
    const done = await question('Firmware update');
    expect(done).not.toHaveTextContent(RECONNECT_TEXT);
    await user.click(within(done).getByRole('button', { name: 'OK' }));
    await vi.waitFor(() => expect(status()).toHaveTextContent('Firmware: Unknown'));
    expect(saveButton()).toBeEnabled();
  });

  it('asks about the unsaved edits of a pad copy first; No writes nothing', async () => {
    const { core, user } = await start();
    await connect(user);
    act(() => core.publish({ unsaved: true }));
    await user.click(updateButton());
    expect(await question(UNSAVED_TITLE)).toHaveTextContent(COPY_UNSAVED_TEXT.replace('\n\n', ' '));
    await answer(user, UNSAVED_TITLE, 'No');
    await vi.waitFor(() => expect(updateButton()).toBeEnabled());
    expect(screen.queryByRole('alertdialog', { name: 'Update firmware' })).toBeNull();
    expect(saveButton()).toBeEnabled();
  });

  it('with Yes to the unsaved edits of a pad copy, flashes and leaves the copy and Save as they were', async () => {
    const { core, user } = await start();
    await connect(user);
    act(() => core.publish({ unsaved: true }));
    await user.click(updateButton());
    await answer(user, UNSAVED_TITLE, 'Yes');
    await answer(user, 'Update firmware', 'Yes');
    await answer(user, 'Firmware update', 'OK');
    await vi.waitFor(() => expect(saveButton()).toBeEnabled());
    expect(status()).toHaveTextContent('Firmware: Unknown');
  });

  it('puts the focus on No in each firmware question, and Escape does not answer it', async () => {
    const { core, user } = await start({ older: true });
    await connect(user);
    act(() => core.publish({ unsaved: true }));
    await user.click(fileButton());
    for (const title of ['Local firmware file', 'Older firmware', UNSAVED_TITLE, 'Update firmware']) {
      const ask = await question(title);
      await vi.waitFor(() => expect(within(ask).getByRole('button', { name: 'No' })).toHaveFocus());
      const sent = answers(core).length;
      await user.keyboard('{Escape}');
      expect(ask).toBeInTheDocument();
      expect(answers(core)).toHaveLength(sent);
      await user.click(within(ask).getByRole('button', { name: 'Yes' }));
    }
    await answer(user, 'Firmware update', 'OK');
  });

  it('a double click sends one flash_firmware', async () => {
    const { core, user } = await start();
    await user.dblClick(updateButton());
    await answer(user, 'Update firmware', 'No');
    await vi.waitFor(() => expect(updateButton()).toBeEnabled());
    expect(flashes(core)).toHaveLength(1);
  });

  it('Enter on the focused button sends one flash_firmware, and the focus stays on it', async () => {
    const { core, user } = await start();
    updateButton().focus();
    await user.keyboard('{Enter}');
    await vi.waitFor(() => expect(flashes(core)).toHaveLength(1));
    await answer(user, 'Update firmware', 'No');
    await vi.waitFor(() => expect(updateButton()).toBeEnabled());
    expect(flashes(core)).toHaveLength(1);
  });

  it('is off with no core yet, on a protocol mismatch and behind the other_session gate', async () => {
    for (const [options, text] of [
      [{ delay: 10_000 }, null],
      [{ protocol: 99 }, 'Core version mismatch'],
      [{ otherSession: true }, 'Another window of this app is running'],
    ] as [FakeOptions, string | null][]) {
      const { unmount } = render(<App transport={new FakeCore(options)} />);
      await deviceRoom(userEvent.setup());
      if (text) await vi.waitFor(() => expect(status()).toHaveTextContent(text));
      expect(updateButton()).toBeDisabled();
      expect(fileButton()).toBeDisabled();
      unmount();
    }
  });

  it('is off but keeps the focus while a reply is due, and a click sends nothing', async () => {
    const send = vi.fn(async () => null);
    const state = { operation: null } as unknown as State;
    const { rerender } = render(<FirmwareUpdateButtons state={state} busy={false} pending={false} send={send} />);
    updateButton().focus();
    rerender(<FirmwareUpdateButtons state={state} busy={false} pending send={send} />);
    offButFocusable(updateButton());
    offButFocusable(fileButton());
    expect(updateButton()).toHaveFocus();
    await userEvent.click(updateButton());
    await userEvent.keyboard('{Enter}');
    expect(send).not.toHaveBeenCalled();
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
