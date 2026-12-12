import { EditorView } from '@codemirror/view';
import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it } from 'vitest';
import { App } from '../App';
import type { Command } from '../generated/core-protocol';
import { FakeCore } from '../transport/fake';
import { headerInUse } from './HeaderEditor';

async function openFolder(fake = new FakeCore()) {
  const user = userEvent.setup();
  render(<App transport={fake} />);
  const open = await screen.findByRole('button', { name: 'Open folder' });
  await waitFor(() => expect(open).toBeEnabled());
  expect(screen.getByRole('button', { name: 'Edit headers' })).toBeDisabled(); // H1: off until a load
  await user.click(open);
  for (const [text, name] of [[/made from/, 'Open as Pro'], [/use this backup on/, 'Use on Pro']] as const) {
    await screen.findByText(text);
    await user.click(within(screen.getByRole('alertdialog')).getByRole('button', { name }));
  }
  await screen.findByRole('heading', { name: 'Shortcuts' });
  await waitFor(() => expect(open).toBeEnabled());
  return { fake, user };
}

const commands = (fake: FakeCore): Command[] => fake.sent.flatMap((m) => (m.type === 'cmd' ? [m.command] : []));

it('stores and checks the header on open, after a pause and on Save & Close, then re-checks the script', async () => {
  const { fake, user } = await openFolder();
  act(() => fake.publish({ user_header: 'REM shared\n' }));
  const button = screen.getByRole('button', { name: 'Edit headers' });
  await waitFor(() => expect(button).toHaveAttribute('data-in-use')); // H2
  await user.click(button);
  const dialog = await screen.findByRole('dialog', { name: 'Edit Headers' });
  expect(dialog).toHaveTextContent('To include this header, add "USE_UH" to your script.');
  expect(dialog).toHaveTextContent('To include, add "USE_STDLIB" to your script.');
  const box = within(dialog).getByRole('textbox', { name: 'User header' });
  await waitFor(() => expect(box).toHaveFocus()); // H12
  await waitFor(() => expect(commands(fake).at(-1)).toEqual({ name: 'store_header', text: 'REM shared\n' }));
  await waitFor(() => expect(within(dialog).getByRole('status')).toHaveTextContent('Code seems OK...'));

  const view = EditorView.findFromDOM(box)!;
  act(() => view.dispatch({ changes: { from: 0, to: view.state.doc.length, insert: 'REM ok\nBROKEN' } }));
  await waitFor(() => expect(within(dialog).getByRole('status')).toHaveTextContent('Unknown command: BROKEN'), { timeout: 2000 });
  expect(box.querySelectorAll('.cm-line')[1]).toHaveClass('cm-error-line');

  act(() => view.dispatch({ changes: { from: 0, to: view.state.doc.length, insert: 'REM last' } }));
  await user.click(within(dialog).getByRole('button', { name: 'Save & Close' }));
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
  await waitFor(() => expect(commands(fake).slice(-2)).toEqual([
    { name: 'store_header', text: 'REM last' },
    { name: 'check_script', force: true },
  ]));
});

it('Escape stores the text and closes (H5)', async () => {
  const { fake, user } = await openFolder();
  await user.click(screen.getByRole('button', { name: 'Edit headers' }));
  const dialog = await screen.findByRole('dialog', { name: 'Edit Headers' });
  const box = within(dialog).getByRole('textbox', { name: 'User header' });
  await waitFor(() => expect(box).toHaveFocus());
  const view = EditorView.findFromDOM(box)!;
  act(() => view.dispatch({ changes: { from: 0, insert: 'USE_STDLIB' } }));
  await user.keyboard('{Escape}');
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
  await waitFor(() => expect(commands(fake).slice(-2)).toEqual([
    { name: 'store_header', text: 'USE_STDLIB' },
    { name: 'check_script', force: true },
  ]));
  expect(screen.getByRole('button', { name: 'Edit headers' })).toHaveAttribute('data-in-use');
});

it('closes during an operation and hands the text to the flush request', async () => {
  const { fake, user } = await openFolder();
  await user.click(screen.getByRole('button', { name: 'Edit headers' }));
  const dialog = await screen.findByRole('dialog', { name: 'Edit Headers' });
  const box = within(dialog).getByRole('textbox', { name: 'User header' });
  await waitFor(() => expect(commands(fake).at(-1)?.name).toBe('store_header'));
  const view = EditorView.findFromDOM(box)!;
  act(() => view.dispatch({ changes: { from: 0, insert: 'REM typed' } }));
  act(() => fake.startOperation('save'));
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
  await act(async () => {
    await fake.requestFlush();
  });
  expect(fake.flushed).toEqual([{ name: 'store_header', text: 'REM typed' }]);
  expect(commands(fake).filter((c) => c.name === 'check_script')).toEqual([]);
  // The forced re-check of the script (H5) waits for the operation's end.
  act(() => fake.endOperation());
  await waitFor(() => expect(commands(fake).at(-1)).toEqual({ name: 'check_script', force: true }));
});

it('counts a header with only blank lines as not in use', () => {
  expect(headerInUse('')).toBe(false);
  expect(headerInUse(' \n\t\n')).toBe(false);
  expect(headerInUse('\nREM x')).toBe(true);
});
