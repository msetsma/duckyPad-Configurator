// Slice 4.10 (A4: UI scale as the webview zoom), the open part of 4.8 (B23: the kept backup count) and F21's
// Show Save preview setting.
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { App } from './App';
import { parseBackupKeep } from './backupKeep';
import type { Command } from './generated/core-protocol';
import { FakeCore } from './transport/fake';
import { clampZoom, stepZoom, zoomKey } from './zoom';

const keeps = (core: FakeCore) =>
  core.sent.flatMap((m) => (m.type === 'cmd' && m.command.name === 'set_backup_keep' ? [m.command.keep] : []));
const commands = (core: FakeCore): Command[] => core.sent.flatMap((m) => (m.type === 'cmd' ? [m.command] : []));

/** A fake core started with these settings, as the real one with DUCKYPAD_UI_SCALE or DUCKYPAD_BACKUP_KEEP set. */
function coreWith(ui_scale = 1, backup_keep = 20) {
  const core = new FakeCore();
  core.publish({ settings: { backup_keep, ui_scale, save_preview: true, deploy_preview: true, library_root: '' } });
  return core;
}

async function start(core = new FakeCore()) {
  const user = userEvent.setup();
  render(<App transport={core} />);
  await waitFor(() => expect(screen.getByRole('button', { name: 'Open folder' })).toBeEnabled());
  return { core, user };
}

type User = ReturnType<typeof userEvent.setup>;

/** The Settings room (F24 B3), from the rooms rail. */
async function openSettings(user: User) {
  await user.click(within(screen.getByRole('navigation', { name: 'Rooms' })).getByRole('button', { name: 'Settings' }));
  return screen.findByRole('main', { name: 'Settings' });
}

/** Leaves the Settings room for the Edit room. */
async function leaveSettings(user: User) {
  await user.click(within(screen.getByRole('navigation', { name: 'Rooms' })).getByRole('button', { name: 'Edit profiles' }));
  await waitFor(() => expect(screen.queryByRole('main', { name: 'Settings' })).toBeNull());
}

describe('the Settings room (F18 R10, F24 B3)', () => {
  it('opens from the rail and the palette and holds the theme, with no environment variable names and no shortcut list', async () => {
    const { user } = await start();
    expect(screen.queryByLabelText('Theme')).toBeNull();
    const room = await openSettings(user);
    expect(room.textContent).not.toMatch(/DUCKYPAD_/);
    expect(within(room).queryByText('Save')).toBeNull();
    await user.click(within(within(room).getByRole('radiogroup', { name: 'Light or dark' })).getByRole('radio', { name: 'Light' }));
    expect(document.documentElement.dataset.theme).toBe('light');
    expect(localStorage.getItem('duckypad.theme')).toBe('light');
    await user.click(within(room).getByRole('radio', { name: 'Gruvbox' }));
    expect(document.documentElement.dataset.palette).toBe('gruvbox');

    await leaveSettings(user);
    await user.keyboard('{Control>}k{/Control}');
    await user.keyboard('settings');
    await user.click(within(await screen.findByRole('dialog', { name: 'Command palette' })).getByRole('option', { name: /^Settings/ }));
    expect(await screen.findByRole('main', { name: 'Settings' })).toBeInTheDocument();
  });
});

describe('zoom steps and keys', () => {
  it('steps through the browser zoom steps, from between steps to the nearest one that way', () => {
    expect(stepZoom(1, 1)).toBe(1.1);
    expect(stepZoom(1, -1)).toBe(0.9);
    expect(stepZoom(1.3, 1)).toBe(1.5);
    expect(stepZoom(1.3, -1)).toBe(1.25);
    expect(stepZoom(2, 1)).toBe(2);
    expect(stepZoom(0.5, -1)).toBe(0.5);
  });

  it('keeps a scale inside 50 to 200 % and refuses one that is no zoom', () => {
    expect(clampZoom(1.3)).toBe(1.3);
    expect(clampZoom(5)).toBe(2);
    expect(clampZoom(0.1)).toBe(0.5);
    expect([clampZoom(0), clampZoom(-1), clampZoom(Number.NaN), clampZoom(Infinity)]).toEqual([null, null, null, null]);
  });

  it('reads Ctrl or Cmd with =, +, -, _ and 0', () => {
    const mod = { ctrlKey: true, metaKey: false, altKey: false };
    expect(['=', '+', '-', '_', '0', '1'].map((key) => zoomKey({ ...mod, key }))).toEqual([1, 1, -1, -1, 0, null]);
    expect(zoomKey({ key: '=', ctrlKey: false, metaKey: true, altKey: false })).toBe(1);
    expect(zoomKey({ key: '=', ctrlKey: false, metaKey: false, altKey: false })).toBeNull();
    expect(zoomKey({ key: '=', ctrlKey: true, metaKey: false, altKey: true })).toBeNull();
  });
});

describe('zoom in the page (A4)', () => {
  it('starts at the core UI scale (DUCKYPAD_UI_SCALE), steps from it and goes back to it with Ctrl+0', async () => {
    const { core } = await start(coreWith(1.5));
    await waitFor(() => expect(core.zoom).toBe(1.5));
    expect(fireEvent.keyDown(window, { key: '=', ctrlKey: true })).toBe(false); // the webview gets no key
    await waitFor(() => expect(core.zoom).toBe(1.75));
    expect(localStorage.getItem('duckypad.zoom')).toBe('1.75');
    fireEvent.keyDown(window, { key: '0', ctrlKey: true });
    await waitFor(() => expect(core.zoom).toBe(1.5));
    expect(localStorage.getItem('duckypad.zoom')).toBeNull();
    fireEvent.keyDown(window, { key: '-', metaKey: true });
    await waitFor(() => expect(core.zoom).toBe(1.25));
  });

  it('restores a stored zoom over the core default', async () => {
    localStorage.setItem('duckypad.zoom', '0.8');
    const { core } = await start(coreWith(1.5));
    await waitFor(() => expect(core.zoom).toBe(0.8));
  });

  it('takes 100 % for a core scale that is no zoom', async () => {
    const { core } = await start(coreWith(0));
    await waitFor(() => expect(core.zoom).toBe(1));
  });

  it('zooms from the Settings room and with the keys while it is open', async () => {
    const { core, user } = await start();
    const dialog = await openSettings(user);
    const shown = () => within(dialog).getByRole('status', { name: 'Zoom' });
    expect(shown()).toHaveTextContent('100 %');
    expect(within(dialog).getByRole('button', { name: 'Default' })).toBeDisabled();
    await user.click(within(dialog).getByRole('button', { name: 'Zoom in' }));
    expect(shown()).toHaveTextContent('110 %');
    fireEvent.keyDown(window, { key: '+', ctrlKey: true, shiftKey: true });
    await waitFor(() => expect(shown()).toHaveTextContent('125 %'));
    await user.click(within(dialog).getByRole('button', { name: 'Zoom out' }));
    expect(shown()).toHaveTextContent('110 %');
    await user.click(within(dialog).getByRole('button', { name: 'Default' }));
    expect(shown()).toHaveTextContent('100 %');
    await waitFor(() => expect(core.zoom).toBe(1));
  });
});

describe('backups to keep (B23)', () => {
  it('accepts only a whole number from 1 to 9999', () => {
    expect(['20', ' 7 ', '9999'].map(parseBackupKeep)).toEqual([20, 7, 9999]);
    expect(['0', '-3', '2.5', '1e3', 'abc', '', '10000'].map(parseBackupKeep)).toEqual([null, null, null, null, null, null, null]);
  });

  it('shows the core count and sends nothing while the user has chosen none', async () => {
    const { core, user } = await start(coreWith(1, 35));
    const dialog = await openSettings(user);
    expect(within(dialog).getByRole('textbox', { name: 'Backups to keep' })).toHaveValue('35');
    expect(keeps(core)).toEqual([]);
  });

  it('sends a new count on Enter and stores it; a count that is no whole number from 1 changes nothing', async () => {
    const { core, user } = await start();
    const dialog = await openSettings(user);
    const box = within(dialog).getByRole('textbox', { name: 'Backups to keep' });
    await user.clear(box);
    await user.type(box, '0');
    expect(dialog).toHaveTextContent('Enter a whole number from 1 to 9999.');
    await user.keyboard('{Enter}');
    await user.clear(box);
    await user.type(box, '50{Enter}');
    await waitFor(() => expect(keeps(core)).toEqual([50]));
    expect(localStorage.getItem('duckypad.backupKeep')).toBe('50');
    await leaveSettings(user);
    expect(keeps(core)).toEqual([50]); // the count the core already holds is not sent again
  });

  it('drops the count typed on Escape, and sends it when the box loses the focus', async () => {
    const { core, user } = await start();
    const room = await openSettings(user);
    const box = within(room).getByRole('textbox', { name: 'Backups to keep' });
    await user.clear(box);
    await user.type(box, '8');
    await user.keyboard('{Escape}');
    await leaveSettings(user);
    expect(keeps(core)).toEqual([]);
    expect(localStorage.getItem('duckypad.backupKeep')).toBeNull();
    const again = await openSettings(user);
    const boxAgain = within(again).getByRole('textbox', { name: 'Backups to keep' });
    await user.clear(boxAgain);
    await user.type(boxAgain, '8');
    await leaveSettings(user);
    await waitFor(() => expect(keeps(core)).toEqual([8]));
  });

  it('turns the count box off while an operation runs', async () => {
    const core = coreWith();
    const { user } = await start(core);
    const dialog = await openSettings(user);
    act(() => core.startOperation('save'));
    await waitFor(() => expect(within(dialog).getByRole('textbox', { name: 'Backups to keep' })).toBeDisabled());
    expect(dialog).toHaveTextContent('Wait for the running operation to end');
  });

  it('gives a core that starts again the stored count, once no operation runs', async () => {
    localStorage.setItem('duckypad.backupKeep', '50');
    const core = coreWith();
    core.startOperation('save'); // a page reloaded during a Save: the core refuses edits until it ends
    render(<App transport={core} />);
    await waitFor(() => expect(screen.getByTestId('status')).toHaveTextContent('Saving...'));
    expect(keeps(core)).toEqual([]);
    act(() => core.endOperation());
    await waitFor(() => expect(keeps(core)).toEqual([50]));
    await waitFor(() => expect(screen.getByRole('button', { name: 'Open folder' })).toBeEnabled());
    expect(commands(core).filter((c) => c.name === 'set_backup_keep')).toHaveLength(1);
  });
});

describe('Show Save preview (F21)', () => {
  const previews = (core: FakeCore) =>
    core.sent.flatMap((m) => (m.type === 'cmd' && m.command.name === 'set_save_preview' ? [m.command.on] : []));
  const toggle = (dialog: HTMLElement) => within(dialog).getByRole('checkbox', { name: 'Show Save preview' });

  it('is on by default and sends nothing while the user has chosen nothing', async () => {
    const { core, user } = await start();
    const dialog = await openSettings(user);
    expect(toggle(dialog)).toBeChecked();
    expect(previews(core)).toEqual([]);
  });

  it('turns off in the core and stays off after a reload', async () => {
    const { core, user } = await start();
    await user.click(toggle(await openSettings(user)));
    await waitFor(() => expect(previews(core)).toEqual([false]));
    const last = core.emitted.filter((m) => m.type === 'state').at(-1);
    expect(last?.type === 'state' && last.settings.save_preview).toBe(false);
    expect(localStorage.getItem('duckypad.savePreview')).toBe('off');
    cleanup();

    const again = new FakeCore(); // a new page and a new core, which starts with the preview on
    const { user: user2 } = await start(again);
    await waitFor(() => expect(previews(again)).toEqual([false]));
    expect(toggle(await openSettings(user2))).not.toBeChecked();
    await user2.click(toggle(screen.getByRole('main', { name: 'Settings' })));
    await waitFor(() => expect(previews(again)).toEqual([false, true]));
    expect(localStorage.getItem('duckypad.savePreview')).toBe('on');
  });

  it('is off while an operation runs', async () => {
    const core = coreWith();
    const { user } = await start(core);
    const dialog = await openSettings(user);
    act(() => core.startOperation('save'));
    await waitFor(() => expect(toggle(dialog)).toBeDisabled());
  });
});
