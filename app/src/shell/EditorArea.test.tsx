import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it } from 'vitest';
import { App } from '../App';
import { FakeCore } from '../transport/fake';

async function openFolder() {
  const user = userEvent.setup();
  render(<App transport={new FakeCore()} />);
  const open = await screen.findByRole('button', { name: 'Open folder' });
  await waitFor(() => expect(open).toBeEnabled());
  await user.click(open);
  await screen.findByText(/made from/);
  await user.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Open as Pro' }));
  await screen.findByRole('heading', { name: 'Shortcuts' });
  return user;
}

const editor = () => screen.getByRole('region', { name: 'Editor' });
const editorTabs = () => within(screen.getByRole('tablist', { name: 'Editor tabs' })).queryAllByRole('tab');

it('follows the selection: a hint with no key, the path row, strip and script for a picked key, the strip for an empty slot', async () => {
  const user = await openFolder();
  expect(editorTabs()).toEqual([]);
  expect(within(editor()).getByText('Select a key on the pad, or open the user header.')).toBeVisible();

  await user.click(screen.getByRole('button', { name: 'Key 1, Copy' }));
  await waitFor(() => expect(editorTabs()).toHaveLength(1));
  expect(editorTabs()[0]).toHaveAttribute('aria-selected', 'true');
  expect(editorTabs()[0]).toHaveTextContent('Copy');
  // One pane holds the path row, the key's name, colour and options, and its scripts (UA-5).
  expect(within(editor()).getByText('Shortcuts', { selector: '.crumb-profile' })).toBeVisible();
  expect(within(editor()).getByRole('button', { name: 'Profile settings' })).toBeVisible();
  const strip = within(editor()).getByRole('group', { name: 'Key' });
  expect(within(strip).getByRole('textbox', { name: 'Key name' })).toBeVisible();
  expect(within(strip).getByRole('button', { name: 'Key color' })).toBeVisible();
  expect(within(strip).getByRole('switch', { name: 'Allow abort' })).toBeVisible();
  // CodeEditor makes its text box in an effect, after the tab and the strip are in the page.
  await waitFor(() => expect(within(editor()).getByRole('textbox', { name: 'On Press script' })).toBeVisible());

  // An empty slot shows the strip and an empty script box at once (owner issue 13); its preview tab replaces the last one.
  await user.click(screen.getByRole('button', { name: 'Key 2, empty' }));
  await waitFor(() => expect(screen.getByRole('button', { name: 'Key 2, empty' })).toHaveAttribute('aria-pressed', 'true'));
  await waitFor(() => expect(within(editor()).getByText(/^Empty slot: type a script to make key K2/)).toBeVisible());
  expect(editorTabs()).toHaveLength(1);
  expect(within(editor()).getByRole('textbox', { name: 'Key name' })).toBeVisible();
  expect(within(editor()).getByRole('switch', { name: 'Allow abort' })).toBeDisabled();
  await waitFor(() => expect(within(editor()).getByRole('textbox', { name: 'On Press script' })).toHaveTextContent(''));
});

it('opens the profile settings from the path row; Dim unused keys clears the key selection there', async () => {
  const user = await openFolder();
  await user.click(screen.getByRole('button', { name: 'Key 1, Copy' }));
  await user.click(await within(editor()).findByRole('button', { name: 'Profile settings' }));
  const dialog = await screen.findByRole('dialog', { name: 'Shortcuts: profile settings' });
  expect(within(dialog).getByRole('group', { name: 'Profile settings' })).toBeVisible();
  expect(within(dialog).getByRole('button', { name: 'Background color' })).toBeVisible();
  await user.click(within(dialog).getByRole('checkbox', { name: 'Dim unused keys' }));
  await waitFor(() => expect(screen.getByRole('button', { name: 'Key 1, Copy' })).toHaveAttribute('aria-pressed', 'false'));
});

it('shows a knob action with its own fields', async () => {
  const user = await openFolder();
  await user.click(screen.getByRole('button', { name: /^Encoder 1 turn left/ }));
  const strip = await within(editor()).findByRole('group', { name: 'Key' });
  expect(within(strip).getByRole('switch', { name: 'Sensitive' })).toBeVisible();
  expect(within(strip).queryByRole('button', { name: 'Key color' })).toBeNull();
  expect(within(strip).queryByRole('textbox', { name: 'Key name line 2' })).toBeNull();
});

it('splits the editor with Ctrl+\\ up to four groups, and toggles Problems with Ctrl+Shift+M', async () => {
  const user = await openFolder();
  await user.click(screen.getByRole('button', { name: 'Key 1, Copy' }));
  await screen.findByRole('textbox', { name: 'On Press script' });
  document.body.focus();
  for (const count of [2, 3, 4, 4]) {
    await user.keyboard('{Control>}\\{/Control}');
    await waitFor(() => expect(screen.getAllByRole('region', { name: /^Editor group \d$/ })).toHaveLength(count));
  }
  // Only the focused group, the last one opened, edits the key; the others show its script read-only, in the same
  // code editor and key strip (owner issue 3).
  expect(screen.getAllByRole('textbox', { name: 'On Press script' })).toHaveLength(1);
  expect(screen.getAllByRole('textbox', { name: 'On Press script of Copy, not focused' })).toHaveLength(3);
  expect(screen.getAllByRole('group', { name: 'Key Copy, not focused' })).toHaveLength(3);
  await user.click(screen.getByRole('button', { name: 'Close Editor group 4' }));
  await waitFor(() => expect(screen.getAllByRole('region', { name: /^Editor group \d$/ })).toHaveLength(3));

  const toggle = screen.getByRole('button', { name: /^Problems/ });
  expect(toggle).toHaveAttribute('aria-expanded', 'false');
  await user.keyboard('{Control>}{Shift>}M{/Shift}{/Control}');
  expect(toggle).toHaveAttribute('aria-expanded', 'true');
  expect(screen.getByText('No problems found in the checked scripts.')).toBeVisible();
  await user.click(toggle);
  expect(toggle).toHaveAttribute('aria-expanded', 'false');
});
