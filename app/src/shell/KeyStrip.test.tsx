// The key strip over the script (F24 B2, from the key settings K1 to K10) against the fake core.
import { act, fireEvent, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it, vi } from 'vitest';
import { App } from '../App';
import { TEXT_PAUSE_MS as NAME_PAUSE_MS } from '../editor/textSender';
import type { Command } from '../generated/core-protocol';
import { FakeCore } from '../transport/fake';

async function openKey(slot: number) {
  const core = new FakeCore();
  const user = userEvent.setup();
  render(<App transport={core} />);
  const open = await screen.findByRole('button', { name: 'Open folder' });
  await vi.waitFor(() => expect(open).toBeEnabled());
  await user.click(open);
  for (const [text, name] of [[/made from/, 'Open as Pro'], [/use this backup on/, 'Use on Pro']] as const) {
    await screen.findByText(text);
    await user.click(within(screen.getByRole('alertdialog')).getByRole('button', { name }));
  }
  await screen.findByRole('heading', { name: 'Shortcuts' });
  await vi.waitFor(() => expect(open).toBeEnabled());
  await act(() => core.send({ type: 'cmd', id: 9_000_001, command: { name: 'select_key', slot } }));
  await screen.findByRole('group', { name: 'Key' });
  return { core, user };
}

/** The fake's profile colour (`fake-tree.ts`). */
const PROFILE_COLOR = '#355486';
const strip = () => within(screen.getByRole('group', { name: 'Key' }));
const commands = (core: FakeCore): Command[] => core.sent.flatMap((m) => (m.type === 'cmd' ? [m.command] : []));
const keys = () => within(screen.getByRole('list', { name: 'Keys' }));

async function keyMenu(user: ReturnType<typeof userEvent.setup>, item: string | RegExp) {
  await user.click(strip().getByRole('button', { name: 'Key menu' }));
  return screen.findByRole('menuitem', { name: item });
}

it('shows the selected key and sends its option and colour edits', async () => {
  const { core, user } = await openKey(0);
  expect(strip().getByRole('textbox', { name: 'Key name' })).toHaveValue('Copy');
  expect(strip().getByRole('switch', { name: 'Allow abort' })).not.toBeChecked();
  await user.click(strip().getByRole('switch', { name: "Don't repeat" }));
  await vi.waitFor(() => expect(commands(core).at(-1)).toEqual({ name: 'set_dont_repeat', value: true }));
  await vi.waitFor(() => expect(strip().getByRole('switch', { name: "Don't repeat" })).toBeChecked());
  await user.click(strip().getByRole('switch', { name: 'Allow abort' }));
  await vi.waitFor(() => expect(commands(core).at(-1)).toEqual({ name: 'set_allow_abort', value: true }));
  await vi.waitFor(() => expect(strip().getByRole('switch', { name: 'Allow abort' })).toBeChecked());
  // The key menu has the same options.
  await user.click(await keyMenu(user, 'Allow abort: on'));
  await vi.waitFor(() => expect(commands(core).at(-1)).toEqual({ name: 'set_allow_abort', value: false }));
  await user.click(await keyMenu(user, 'Use a color of its own'));
  await vi.waitFor(() => expect(commands(core).at(-1)).toEqual({ name: 'set_key_custom_color', enabled: true }));
  await user.click(await keyMenu(user, "Use the profile's color"));
  await vi.waitFor(() => expect(commands(core).at(-1)).toEqual({ name: 'set_key_custom_color', enabled: false }));
});

it('opens the key colour picker on the key colour, titled with the key name, at the profile colour', async () => {
  const { core, user } = await openKey(0);
  await user.click(strip().getByRole('button', { name: 'Key color' }));
  const dialog = within(await screen.findByRole('dialog', { name: 'Key color for Copy' }));
  const hex = dialog.getByRole('textbox', { name: 'Hex color' });
  expect(hex).toHaveValue(PROFILE_COLOR);
  await user.clear(hex);
  await user.type(hex, '#00ff00');
  await user.click(dialog.getByRole('button', { name: 'Apply' }));
  await vi.waitFor(() => expect(commands(core)).toContainEqual({ name: 'set_key_color', color: '#00ff00' }));
});

it('turns the options off on an empty slot and lets a name make a key, then removes it again', async () => {
  const { user } = await openKey(1);
  for (const name of ['Allow abort', "Don't repeat"]) expect(strip().getByRole('switch', { name })).toBeDisabled();
  expect(strip().getByRole('button', { name: 'Key color' })).toBeDisabled();
  expect(await keyMenu(user, 'Remove key')).toHaveAttribute('aria-disabled', 'true');
  await user.keyboard('{Escape}');
  await user.type(strip().getByRole('textbox', { name: 'Key name' }), 'Cut');
  await vi.waitFor(() => expect(keys().getByText('Cut')).toBeInTheDocument(), { timeout: NAME_PAUSE_MS * 4 });
  await vi.waitFor(() => expect(strip().getByRole('switch', { name: 'Allow abort' })).toBeEnabled());
  await user.click(await keyMenu(user, 'Remove key'));
  await vi.waitFor(() => expect(keys().queryByText('Cut')).toBeNull());
  expect(strip().getByRole('textbox', { name: 'Key name' })).toHaveValue('');
});

it('keeps the name box and its focus while a name typed in an empty slot makes the key (KY-6)', async () => {
  const { user } = await openKey(1);
  const box = strip().getByRole('textbox', { name: 'Key name' });
  await user.type(box, 'Cut');
  await vi.waitFor(() => expect(keys().getByText('Cut')).toBeInTheDocument(), { timeout: NAME_PAUSE_MS * 4 });
  expect(strip().getByRole('textbox', { name: 'Key name' })).toBe(box);
  expect(box).toHaveFocus();
});

it('gives a knob action one line, its knob sensitivity and no colour', async () => {
  const { core, user } = await openKey(23);
  expect(strip().queryByRole('textbox', { name: 'Key name line 2' })).toBeNull();
  expect(strip().queryByRole('button', { name: 'Key color' })).toBeNull();
  await user.click(strip().getByRole('switch', { name: 'Sensitive' }));
  await vi.waitFor(() => expect(commands(core).at(-1)).toEqual({ name: 'set_halfstep', upper: false, lower: true }));
});

it('sends a held name before the next key command', async () => {
  const { core, user } = await openKey(0);
  const box = strip().getByRole('textbox', { name: 'Key name' });
  await user.clear(box);
  await user.type(box, 'Paste');
  await user.click(strip().getByRole('switch', { name: 'Allow abort' }));
  await vi.waitFor(() => {
    const names = commands(core);
    const rename = names.findIndex((c) => c.name === 'rename_key');
    expect(names[rename]).toEqual({ name: 'rename_key', profile: 0, slot: 0, text: 'Paste' });
    expect(names.findIndex((c) => c.name === 'set_allow_abort')).toBeGreaterThan(rename);
  });
  await vi.waitFor(() => expect(keys().getByText('Paste')).toBeInTheDocument());
  expect(strip().getByRole('switch', { name: 'Allow abort' })).toBeChecked();
  expect(screen.getByText(/^(\d+ )?[Uu]nsaved$/)).toBeInTheDocument();
});

it('sends a held name before a command even when the box keeps the focus', async () => {
  const { core } = await openKey(0);
  const box = strip().getByRole('textbox', { name: 'Key name' });
  box.focus();
  fireEvent.change(box, { target: { value: 'Mute' } });
  fireEvent.click(strip().getByRole('switch', { name: "Don't repeat" }));
  expect(box).toHaveFocus();
  await vi.waitFor(() => expect(commands(core).map((c) => c.name).slice(-2)).toEqual(['rename_key', 'set_dont_repeat']));
  await vi.waitFor(() => expect(keys().getByText('Mute')).toBeInTheDocument());
  await new Promise((r) => setTimeout(r, NAME_PAUSE_MS * 2));
  expect(commands(core).filter((c) => c.name === 'rename_key')).toHaveLength(1);
});

it('closes the strip when a profile setting clears the key selection, as the core does', async () => {
  const { user } = await openKey(0);
  await user.click(within(screen.getByRole('region', { name: 'Editor' })).getByRole('button', { name: 'Profile settings' }));
  const dialog = await screen.findByRole('dialog', { name: 'Shortcuts: profile settings' });
  await user.click(within(dialog).getByRole('checkbox', { name: 'Dim unused keys' }));
  await vi.waitFor(() => expect(screen.queryByRole('group', { name: 'Key', hidden: true })).toBeNull());
});

it('gives a held name to the flush of an operation', async () => {
  const { core, user } = await openKey(0);
  const box = strip().getByRole('textbox', { name: 'Key name' });
  await user.clear(box);
  await user.type(box, 'Held');
  act(() => void core.requestFlush());
  await vi.waitFor(() => expect(core.flushed).toEqual([{ name: 'rename_key', profile: 0, slot: 0, text: 'Held' }]));
});

it('names an expansion channel by its module in the path row', async () => {
  const { user } = await openKey(0);
  await user.click(screen.getByRole('button', { name: 'Next module' }));
  await user.click(await screen.findByRole('button', { name: /^Module 2 CH3/ }));
  const editor = within(screen.getByRole('tablist', { name: 'Editor tabs' }));
  await vi.waitFor(() => expect(editor.getByRole('tab', { selected: true })).toHaveTextContent('Module 2 CH3'));
  expect(strip().getByRole('textbox', { name: 'Key name' })).toBeEnabled();
});
