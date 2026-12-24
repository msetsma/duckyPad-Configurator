import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it } from 'vitest';
import { App } from './App';
import { mayReplaceScript } from './editor/ScriptEditor';
import { FakeCore } from './transport/fake';

const button = (name: string) => screen.getByRole('button', { name });
/** The core's reply came in: until then the page ignores the pad and the tabs (KeyGrid.test.tsx, `ready`). */
const ready = () => waitFor(() => expect(screen.getByRole('button', { name: /Rotate/ })).not.toHaveAttribute('aria-disabled', 'true'));

it('opens the library from the palette without a folder and keeps library edits out of script undo', async () => {
  const user = userEvent.setup();
  render(<App transport={new FakeCore()} />);
  await screen.findByRole('button', { name: 'Open folder' });
  await user.keyboard('{Control>}k{/Control}');
  await user.keyboard('snippet');
  await user.click(await screen.findByRole('option', { name: /Snippet library/ }));
  expect(await screen.findByText('Select a key to save it here.')).toBeVisible();
  expect(mayReplaceScript([{ name: 'save_snippet', snippet_name: 'First', slot: null },
    { name: 'rename_snippet', id: '1', snippet_name: 'New' }, { name: 'remove_snippet', id: '1' }])).toBe(false);
  expect(mayReplaceScript([{ name: 'insert_snippet', id: '1', slot: 1 }])).toBe(true);
});

it('saves the clipboard independently of the selected key and keeps a rejected rename editable', async () => {
  const user = userEvent.setup();
  render(<App transport={new FakeCore()} />);
  await user.click(await screen.findByRole('button', { name: 'Open folder' }));
  await user.click(await within(await screen.findByRole('alertdialog')).findByRole('button', { name: 'Open as Pro' }));
  await ready();
  await user.click(button('Key 1, Copy'));
  await waitFor(() => expect(screen.getByRole('textbox', { name: 'Key name' })).toHaveValue('Copy'));
  await user.click(button('Key menu'));
  await user.click(await screen.findByRole('menuitem', { name: 'Copy key' }));
  await user.click(button('Key menu'));
  await waitFor(() => expect(screen.getByRole('menuitem', { name: 'Paste key' })).not.toHaveAttribute('aria-disabled'));
  await user.keyboard('{Escape}');
  await ready();
  await user.click(screen.getByRole('tab', { name: 'Media' }));
  await screen.findByRole('button', { name: 'Key 1, Play' });
  await ready();
  await user.click(button('Key 1, Play'));
  await waitFor(() => expect(screen.getByRole('textbox', { name: 'Key name' })).toHaveValue('Play'));
  await user.click(button('Key menu'));
  await user.click(await screen.findByRole('menuitem', { name: 'Snippet library...' }));
  const library = within(await screen.findByRole('dialog', { name: 'Snippets' }));
  const input = library.getByRole('textbox', { name: 'Snippet name' });
  expect(button('Save snippet')).toBeDisabled();
  await user.type(input, 'Player');
  await user.click(button('Save snippet'));
  await screen.findByRole('listitem', { name: 'Player' });
  await waitFor(() => expect(input).toBeEnabled());
  await user.selectOptions(screen.getByRole('combobox', { name: 'Save from' }), 'clipboard');
  await user.type(input, 'Action');
  await user.click(button('Save snippet'));
  const row = within(await screen.findByRole('listitem', { name: 'Action' }));
  expect(row.getByText('Copy')).toBeVisible();
  expect(screen.getByRole('heading', { name: 'Saved snippets (2)' })).toBeVisible();
  await waitFor(() => expect(input).toBeEnabled());
  await user.click(row.getByRole('button', { name: 'Rename' }));
  const draft = row.getByRole('textbox', { name: 'New snippet name' });
  await user.clear(draft);
  await user.type(draft, 'PLAYER{Enter}');
  expect(await screen.findByRole('alert')).toHaveTextContent(/Player.*pick another name/);
  await waitFor(() => expect(draft).toBeEnabled());
  expect(draft).toHaveValue('PLAYER');
  await user.click(row.getByRole('button', { name: 'Cancel' }));
  expect(row.getByRole('button', { name: 'Rename' })).toHaveFocus();
  await user.click(row.getByRole('button', { name: 'Remove' }));
  await user.click(row.getByRole('button', { name: 'Cancel' }));
  expect(row.getByRole('button', { name: 'Insert' })).toBeEnabled();

  // The palette inserts each saved snippet too.
  await user.click(library.getByRole('button', { name: 'Close' }));
  await user.keyboard('{Control>}k{/Control}');
  await user.keyboard('insert snippet');
  expect(await screen.findByRole('option', { name: /^Insert snippet: Player/ })).toBeInTheDocument();
});
