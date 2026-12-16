import { undo } from '@codemirror/commands';
import { EditorView } from '@codemirror/view';
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it } from 'vitest';
import { App } from '../App';
import type { Command } from '../generated/core-protocol';
import { FakeCore } from '../transport/fake';

async function openFolder() {
  const fake = new FakeCore();
  const user = userEvent.setup();
  render(<App transport={fake} />);
  const open = await screen.findByRole('button', { name: 'Open folder' });
  await waitFor(() => expect(open).toBeEnabled());
  await user.click(open);
  for (const [text, name] of [[/made from/, 'Open as Pro'], [/use this backup on/, 'Use on Pro']] as const) {
    await screen.findByText(text);
    await user.click(within(screen.getByRole('alertdialog')).getByRole('button', { name }));
  }
  await screen.findByRole('heading', { name: 'Shortcuts' });
  await waitFor(() => expect(open).toBeEnabled());
  return { fake, user };
}

const builder = () => within(screen.getByRole('dialog', { name: 'Add an action' })).getByRole('region', { name: 'Action builder' });
const tile = (name: string) => within(builder()).getByRole('button', { name });
const written = () => within(builder()).getByLabelText('duckyScript it writes');
const pressBox = () => screen.getByRole('textbox', { name: 'On Press script' });
const textOf = (box: HTMLElement) => EditorView.findFromDOM(box)!.state.doc.toString();
const commands = (fake: FakeCore): Command[] => fake.sent.flatMap((m) => (m.type === 'cmd' ? [m.command] : []));
const check = () => within(screen.getByRole('region', { name: 'Problems' })).getByRole('status');

/** Picks a key on the pad and opens the action builder from the key strip's Add action, on the tile `tile`. */
async function openBuilder(user: ReturnType<typeof userEvent.setup>, key: string, tile?: string) {
  await user.click(screen.getByRole('button', { name: key }));
  const add = await within(await screen.findByRole('group', { name: 'Key' })).findByRole('button', { name: 'Add action' });
  await waitFor(() => expect(add).toBeEnabled());
  await user.click(add);
  await screen.findByRole('dialog', { name: 'Add an action' });
  if (tile) await user.click(within(builder()).getByRole('button', { name: tile }));
}

it('adds a media key after the script as one edit of the box, which the core then checks', async () => {
  const { fake, user } = await openFolder();
  // CONTROL c is no form's script (the shortcut form writes CTRL): the builder opens on its tiles.
  await openBuilder(user, 'Key 1, Copy', 'Media key');
  expect(written()).toHaveTextContent('MK_VOLUP');
  await user.click(within(builder()).getByRole('button', { name: 'Play or pause' }));
  expect(written()).toHaveTextContent('MK_PP');
  await user.click(within(builder()).getByRole('button', { name: 'Add to On Press' }));
  expect(screen.queryByRole('dialog', { name: 'Add an action' })).toBeNull();
  expect(textOf(pressBox())).toBe('CONTROL c\nMK_PP');
  await waitFor(() => expect(commands(fake)).toContainEqual(expect.objectContaining({ name: 'store_script', text: 'CONTROL c\nMK_PP' })));
  await waitFor(() => expect(check()).toHaveTextContent('Code seems OK...'));
  // Ctrl Z in the box takes the lines back.
  act(() => void undo(EditorView.findFromDOM(pressBox())!));
  expect(textOf(pressBox())).toBe('CONTROL c');
});

it('replaces the script, and a script one form writes opens in that form', async () => {
  const { user } = await openFolder();
  await openBuilder(user, 'Key 1, Copy', 'Delay');
  const ms = within(builder()).getByRole('spinbutton', { name: 'Milliseconds' });
  await user.clear(ms);
  expect(within(builder()).getByRole('button', { name: 'Replace script' })).toBeDisabled();
  await user.type(ms, '250');
  await user.click(within(builder()).getByRole('button', { name: 'Replace script' }));
  expect(textOf(pressBox())).toBe('DELAY 250');

  await user.click(screen.getByRole('button', { name: /^Key 3/ }));
  await openBuilder(user, 'Key 1, Copy');
  await waitFor(() => expect(within(builder()).getByRole('group', { name: 'Delay' })).toBeVisible());
  expect(within(builder()).getByRole('spinbutton', { name: 'Milliseconds' })).toHaveValue(250);
});

it('makes a key in an empty slot, named for the action', async () => {
  const { fake, user } = await openFolder();
  await openBuilder(user, 'Key 2, empty', 'Type text');
  expect(within(builder()).getByRole('button', { name: 'Add to On Press' })).toBeDisabled();
  await user.type(within(builder()).getByRole('textbox', { name: 'Words to type' }), 'hello');
  await user.click(within(builder()).getByRole('checkbox', { name: 'Press Enter after' }));
  expect(written()).toHaveTextContent('STRINGLN hello');
  await user.click(within(builder()).getByRole('button', { name: 'Add to On Press' }));
  await screen.findByRole('button', { name: 'Key 2, Text' });
  expect(commands(fake)).toContainEqual({ name: 'rename_key', profile: 0, slot: 1, text: 'Text' });
  await waitFor(() => expect(textOf(pressBox())).toBe('STRINGLN hello'));
});

// B197: the name the user typed goes to the core before the builder's lines, whether it still waits for the pause
// in typing or the name box's blur sent it already; the builder's own name must not replace it.
it.each([
  ['still waiting for the pause in typing', (button: HTMLElement) => { fireEvent.click(button); }],
  ['sent by the name box losing focus', (button: HTMLElement, user: ReturnType<typeof userEvent.setup>) => user.click(button)],
])('keeps the name typed for an empty slot, %s (B197)', async (_, click) => {
  const { fake, user } = await openFolder();
  await user.click(screen.getByRole('button', { name: 'Key 2, empty' }));
  const strip = within(await screen.findByRole('group', { name: 'Key' }));
  await user.type(strip.getByRole('textbox', { name: 'Key name' }), 'Mine');
  await click(strip.getByRole('button', { name: 'Add action' }), user);
  await click(await within(await screen.findByRole('dialog', { name: 'Add an action' })).findByRole('button', { name: 'Media key' }), user);
  await click(within(builder()).getByRole('button', { name: 'Add to On Press' }), user);
  await waitFor(() => expect(commands(fake)).toContainEqual(expect.objectContaining({ name: 'check_script' })));
  expect(commands(fake).flatMap((c) => (c.name === 'rename_key' ? [c.text] : [])).at(-1)).toBe('Mine');
  await screen.findByRole('button', { name: 'Key 2, Mine' });
  await waitFor(() => expect(textOf(pressBox())).toBe('MK_VOLUP'));
});

it('cancels recording on Escape and leaves it on Tab, keeping the key (B198)', async () => {
  const { user } = await openFolder();
  await openBuilder(user, 'Key 1, Copy', 'Keyboard shortcut');
  await user.click(within(builder()).getByRole('button', { name: 'Key to press: none' }));
  await user.keyboard('{Control>}x{/Control}');
  expect(written()).toHaveTextContent('CTRL x');

  const well = within(builder()).getByRole('button', { name: 'Key to press: x' });
  await user.click(well);
  expect(well).toHaveAccessibleName('Key to press: waiting for a key');
  await user.keyboard('{Escape}');
  expect(well).toHaveAccessibleName('Key to press: x');
  expect(well).toHaveFocus();
  expect(written()).toHaveTextContent('CTRL x');

  await user.click(well);
  await user.keyboard('{Tab}');
  expect(well).toHaveAccessibleName('Key to press: x');
  expect(well).not.toHaveFocus();
  expect(written()).toHaveTextContent('CTRL x');
  // TAB and ESC stay reachable as named keys.
  const named = within(builder()).getByRole('combobox', { name: 'Named key' });
  for (const key of ['TAB', 'ESC']) expect(within(named).getByRole('option', { name: key })).toBeInTheDocument();
});

it('refuses a delay the compiler would wrap (B199)', async () => {
  const { user } = await openFolder();
  await openBuilder(user, 'Key 1, Copy', 'Delay');
  const ms = within(builder()).getByRole('spinbutton', { name: 'Milliseconds' });
  await user.clear(ms);
  await user.type(ms, '4294967296');
  expect(within(builder()).getByRole('button', { name: 'Add to On Press' })).toBeDisabled();
  await user.clear(ms);
  await user.type(ms, '4294967295');
  expect(written()).toHaveTextContent('DELAY 4294967295');
});

it('records a shortcut from the keyboard', async () => {
  const { user } = await openFolder();
  await openBuilder(user, 'Key 1, Copy', 'Keyboard shortcut');
  expect(within(builder()).getByRole('button', { name: 'Add to On Press' })).toBeDisabled();
  await user.click(within(builder()).getByRole('button', { name: 'Key to press: none' }));
  await user.keyboard('{Control>}{Shift>}{Escape}{/Shift}{/Control}');
  expect(written()).toHaveTextContent('CTRL SHIFT ESC');
  await user.click(within(builder()).getByRole('button', { name: 'Shift' }));
  expect(written()).toHaveTextContent('CTRL ESC');
  await user.selectOptions(within(builder()).getByRole('combobox', { name: 'Named key' }), 'F13');
  expect(written()).toHaveTextContent('CTRL F13');
});

it('opens the script from the duckyScript tile', async () => {
  const { user } = await openFolder();
  await openBuilder(user, 'Key 1, Copy', 'duckyScript');
  expect(screen.queryByRole('dialog', { name: 'Add an action' })).toBeNull();
  await waitFor(() => expect(pressBox()).toHaveFocus());
});

it('offers another profile to switch to', async () => {
  const { user } = await openFolder();
  await openBuilder(user, 'Key 1, Copy', 'Switch profile');
  const select = within(builder()).getByRole('combobox', { name: 'Profile to go to' });
  expect(within(select).queryByRole('option', { name: 'Shortcuts' })).toBeNull();
  await user.selectOptions(select, 'Next profile');
  expect(written()).toHaveTextContent('NEXT_PROFILE');
  expect(tile('Switch profile')).toHaveAttribute('aria-pressed', 'true');
});

it('opens on an action from the command palette, and Add action... opens it on its tiles', async () => {
  const { user } = await openFolder();
  await user.click(screen.getByRole('button', { name: 'Key 1, Copy' }));
  await screen.findByRole('textbox', { name: 'On Press script' });
  await user.keyboard('{Control>}k{/Control}');
  await user.keyboard('Add action: Delay');
  await user.click(within(await screen.findByRole('dialog', { name: 'Command palette' })).getByRole('option', { name: /^Add action: Delay/ }));
  await waitFor(() => expect(within(builder()).getByRole('group', { name: 'Delay' })).toBeVisible());
  await user.click(within(screen.getByRole('dialog', { name: 'Add an action' })).getByRole('button', { name: 'Close' }));
  await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Add an action' })).toBeNull());

  await user.keyboard('{Control>}k{/Control}');
  await user.keyboard('Add action...');
  await user.click(within(await screen.findByRole('dialog', { name: 'Command palette' })).getByRole('option', { name: /^Add action\.\.\./ }));
  expect(within(builder()).getByRole('button', { name: 'Media key' })).toBeVisible();
});
