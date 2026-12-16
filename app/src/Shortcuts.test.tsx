// Slice 4.10: keyboard shortcuts for the main actions (checklist A18, D10).
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { App } from './App';
import type { Command, State } from './generated/core-protocol';
import { shortcutCommand, type ShortcutKey } from './shortcuts';
import { FakeCore } from './transport/fake';

type User = ReturnType<typeof userEvent.setup>;

const commands = (core: FakeCore): Command[] => core.sent.flatMap((m) => (m.type === 'cmd' ? [m.command] : []));
const selected = () => within(screen.getByRole('tablist', { name: 'Profiles' })).getByRole('tab', { selected: true });

async function start() {
  const core = new FakeCore();
  const user = userEvent.setup();
  render(<App transport={core} />);
  const open = await screen.findByRole('button', { name: 'Open folder' });
  await waitFor(() => expect(open).toBeEnabled());
  return { core, user };
}

/** Ctrl+O, then the fake's two model questions; `pro` answers the second. */
async function openByKey(user: User, pro = true) {
  await user.keyboard('{Control>}o{/Control}');
  await screen.findByText(/made from/);
  await user.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Open as Pro' }));
  await screen.findByText(/use this backup on/);
  await user.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: pro ? 'Use on Pro' : 'Use on 2020' }));
  await screen.findByRole('heading', { name: 'Shortcuts' });
  await waitFor(() => expect(screen.getByRole('button', { name: 'Open folder' })).toBeEnabled());
}

const BASE = { key: '', code: '', ctrlKey: false, metaKey: false, altKey: false, shiftKey: false, target: null };
const key = (change: Partial<ShortcutKey>): ShortcutKey => ({ ...BASE, ...change });
const LOADED = {
  editable: true, profile_names: ['A', 'B', 'C'], selected_profile: 1, profile: {}, visible_slots: [0, 36, 37],
} as unknown as State;

describe('shortcutCommand', () => {
  it('maps Ctrl or Cmd with O and the digits, by key or by key position', () => {
    expect(shortcutCommand(key({ key: 'o', ctrlKey: true }), LOADED)).toEqual({ name: 'open_folder' });
    expect(shortcutCommand(key({ key: 'O', metaKey: true }), LOADED)).toEqual({ name: 'open_folder' });
    expect(shortcutCommand(key({ key: 'K', ctrlKey: true, shiftKey: true }), LOADED)).toEqual({ name: 'connect' });
    expect(shortcutCommand(key({ key: 'k', ctrlKey: true }), LOADED)).toBeNull(); // the command palette's (F20)
    expect(shortcutCommand(key({ key: 'k' }), LOADED)).toBeNull();
    // AZERTY: `-` is the Digit6 key, and Ctrl+- is the zoom's.
    expect(shortcutCommand(key({ key: '-', code: 'Digit6', ctrlKey: true }), LOADED)).toBeNull();
    expect(shortcutCommand(key({ key: 'o' }), LOADED)).toBeNull();
    expect(shortcutCommand(key({ key: '3', ctrlKey: true }), LOADED)).toEqual({ name: 'select_profile', index: 2 });
    expect(shortcutCommand(key({ key: '"', code: 'Digit3', ctrlKey: true }), LOADED)).toEqual({ name: 'select_profile', index: 2 });
    expect(shortcutCommand(key({ key: '4', ctrlKey: true }), LOADED)).toBeNull(); // no profile 4
    expect(shortcutCommand(key({ key: '1', ctrlKey: true, altKey: true }), LOADED)).toBeNull();
  });

  it('maps Page Up, Page Down, [ and ] without modifiers, within the list and on a Pro module page only', () => {
    expect(shortcutCommand(key({ key: 'PageDown' }), LOADED)).toEqual({ name: 'select_profile', index: 2 });
    expect(shortcutCommand(key({ key: 'PageUp' }), LOADED)).toEqual({ name: 'select_profile', index: 0 });
    expect(shortcutCommand(key({ key: 'PageUp' }), { ...LOADED, selected_profile: 0 })).toBeNull();
    expect(shortcutCommand(key({ key: 'PageDown', ctrlKey: true }), LOADED)).toBeNull();
    expect(shortcutCommand(key({ key: ']' }), LOADED)).toEqual({ name: 'turn_page', direction: 'next' });
    expect(shortcutCommand(key({ key: '[' }), LOADED)).toEqual({ name: 'turn_page', direction: 'previous' });
    expect(shortcutCommand(key({ key: ']' }), { ...LOADED, visible_slots: [0, 1] })).toBeNull(); // a 2020
    expect(shortcutCommand(key({ key: ']' }), { ...LOADED, editable: false })).toBeNull();
  });

  it('leaves the keys of a text box and a menu alone, but not Ctrl+digit', () => {
    const box = document.createElement('input');
    const item = document.createElement('div');
    item.setAttribute('role', 'menu');
    expect(shortcutCommand(key({ key: 'PageDown', target: box }), LOADED)).toBeNull();
    expect(shortcutCommand(key({ key: ']', target: item }), LOADED)).toBeNull();
    expect(shortcutCommand(key({ key: '1', ctrlKey: true, target: box }), LOADED)).toEqual({ name: 'select_profile', index: 0 });
  });
});

describe('shortcuts in the page', () => {
  it('opens a folder with Ctrl+O, and switches profiles with Ctrl+digit and Page Up or Down', async () => {
    const { core, user } = await start();
    await openByKey(user);
    expect(commands(core)).toContainEqual({ name: 'open_folder' });
    expect(selected()).toHaveAccessibleName('Shortcuts');
    await user.keyboard('{Control>}2{/Control}');
    await waitFor(() => expect(selected()).toHaveAccessibleName('Media'));
    await user.keyboard('{PageUp}');
    await waitFor(() => expect(selected()).toHaveAccessibleName('Shortcuts'));
    await user.keyboard('{PageDown}');
    await waitFor(() => expect(selected()).toHaveAccessibleName('Media'));
    const before = commands(core).length;
    await user.keyboard('{Control>}2{/Control}'); // the shown profile: nothing to send
    expect(commands(core)).toHaveLength(before);
  });

  it('starts Connect with Ctrl+Shift+K, and Ctrl+K opens the command palette instead', async () => {
    const { core, user } = await start();
    expect(fireEvent.keyDown(window, { key: 'k', ctrlKey: true })).toBe(false); // the palette's, never the webview's
    await screen.findByRole('dialog', { name: 'Command palette' });
    await user.keyboard('{Escape}');
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    await user.keyboard('{Control>}{Shift>}K{/Shift}{/Control}');
    await waitFor(() => expect(commands(core)).toContainEqual({ name: 'connect' }));
    expect(commands(core).filter((c) => c.name === 'connect')).toHaveLength(1);
  });

  it('shows the shortcut sheet from the Settings room and with ?, but not from a text box', async () => {
    const { user } = await start();
    await user.click(within(screen.getByRole('navigation', { name: 'Rooms' })).getByRole('button', { name: 'Settings' }));
    await user.click(await within(await screen.findByRole('main', { name: 'Settings' })).findByRole('button', { name: 'Keyboard shortcuts' }));
    const sheet = await screen.findByRole('dialog', { name: 'Keyboard shortcuts' });
    expect(within(sheet).getByText('Ctrl+Shift+K')).toBeInTheDocument();
    expect(within(sheet).getByText('Connect to a duckyPad')).toBeInTheDocument();
    expect(within(sheet).getByText('Find a command, profile or key')).toBeInTheDocument();
    await user.click(within(sheet).getByRole('button', { name: 'Close' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    await user.keyboard('?');
    await screen.findByRole('dialog', { name: 'Keyboard shortcuts' });
    await user.keyboard('{Escape}');
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    const box = document.createElement('input');
    document.body.append(box);
    fireEvent.keyDown(box, { key: '?' });
    await new Promise((r) => setTimeout(r, 20));
    expect(screen.queryByRole('dialog')).toBeNull();
    box.remove();
  });

  it('turns the expansion module page with [ and ] on a Pro', async () => {
    const { user } = await start();
    await openByKey(user);
    await screen.findByRole('heading', { name: 'Expansion module 1' });
    await user.keyboard(']');
    await screen.findByRole('heading', { name: 'Expansion module 2' });
    await user.keyboard('[['); // user-event: "[[" is one "["
    await screen.findByRole('heading', { name: 'Expansion module 1' });
    await user.keyboard('[[');
    await screen.findByRole('heading', { name: 'Expansion module 4' });
  });

  it('does nothing while a dialog of the page is open or an operation runs, and keeps Ctrl+O from the webview', async () => {
    const { core, user } = await start();
    await openByKey(user);
    const before = commands(core).length;
    act(() => core.startOperation('save'));
    await screen.findByTestId('busy-overlay');
    expect(fireEvent.keyDown(window, { key: 'o', ctrlKey: true })).toBe(false); // default prevented
    expect(fireEvent.keyDown(window, { key: '2', ctrlKey: true })).toBe(false);
    act(() => core.endOperation());
    await waitFor(() => expect(screen.queryByTestId('busy-overlay')).toBeNull());
    await user.keyboard('?');
    await screen.findByRole('dialog', { name: 'Keyboard shortcuts' });
    const sentBefore = commands(core).filter((c) => c.name === 'select_profile' || c.name === 'open_folder').length;
    fireEvent.keyDown(window, { key: '2', ctrlKey: true });
    fireEvent.keyDown(window, { key: 'o', ctrlKey: true });
    expect(commands(core).filter((c) => c.name === 'select_profile' || c.name === 'open_folder')).toHaveLength(sentBefore);
    expect(commands(core).slice(before).some((c) => c.name === 'select_profile')).toBe(false);
  });

  it('leaves Page Down in the script box to the editor', async () => {
    const { core, user } = await start();
    await openByKey(user);
    await act(() => core.send({ type: 'cmd', id: 1, command: { name: 'select_key', slot: 0 } }));
    const box = await screen.findByRole('textbox', { name: 'On Press script' });
    fireEvent.keyDown(box, { key: 'PageDown' });
    fireEvent.keyDown(box, { key: ']' });
    await new Promise((r) => setTimeout(r, 20));
    expect(commands(core).some((c) => c.name === 'select_profile' || c.name === 'turn_page')).toBe(false);
    expect(selected()).toHaveAccessibleName('Shortcuts');
  });
});
