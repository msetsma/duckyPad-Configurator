// The key grid against the fake core: the commands go out and the core's state comes back (slice 4.4).
import { fireEvent, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it, vi } from 'vitest';
import { App } from './App';
import { FakeCore } from './transport/fake';

async function openPro() {
  const core = new FakeCore();
  const user = userEvent.setup();
  render(<App transport={core} />);
  const open = await screen.findByRole('button', { name: 'Open folder' });
  await vi.waitFor(() => expect(open).toBeEnabled());
  await user.click(open);
  for (const text of [/made from/, /use this folder/]) {
    await screen.findByText(text);
    await user.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Yes' }));
  }
  await screen.findByRole('heading', { name: 'Shortcuts' });
  await vi.waitFor(() => expect(open).toBeEnabled());
  return { core, user };
}

const unsaved = () => screen.queryByText('Unsaved');

it('selects, drags to swap, undoes and rotates through the core', async () => {
  const { core, user } = await openPro();
  await user.click(screen.getByRole('button', { name: 'Key 1, Copy' }));
  await vi.waitFor(() => expect(screen.getByRole('button', { name: 'Key 1, Copy' })).toHaveAttribute('aria-pressed', 'true'));
  expect(core.sent.at(-1)).toMatchObject({ command: { name: 'select_key', slot: 0 } });

  const source = screen.getByRole('button', { name: 'Key 1, Copy' });
  const target = screen.getByRole('button', { name: /^Encoder 2 push/ });
  fireEvent.pointerDown(source, { button: 0, clientX: 0, clientY: 0 });
  fireEvent.pointerMove(target, { buttons: 1, clientX: 90, clientY: 90 });
  fireEvent.pointerUp(target, { clientX: 90, clientY: 90 });
  await vi.waitFor(() => expect(screen.getByRole('button', { name: 'Encoder 2 push, Copy' })).toHaveAttribute('aria-pressed', 'true'));
  expect(screen.getByRole('button', { name: 'Key 1, empty' })).toBeInTheDocument();
  expect(unsaved()).toBeInTheDocument();

  await user.click(screen.getByRole('button', { name: 'Undo swap' }));
  await vi.waitFor(() => expect(screen.getByRole('button', { name: 'Key 1, Copy' })).toHaveAttribute('aria-pressed', 'true'));
  await vi.waitFor(() => expect(unsaved()).toBeNull());

  await user.click(screen.getByRole('button', { name: /Rotate/ }));
  await vi.waitFor(() => expect(screen.getByRole('button', { name: /Rotate/ })).toHaveAttribute('aria-pressed', 'true'));
  expect(core.sent.at(-1)).toMatchObject({ command: { name: 'set_landscape', value: true } });
  const first = within(screen.getByRole('list', { name: 'Keys' })).getAllByRole('button')[0];
  expect(first).toHaveAccessibleName('Key 4, empty');
  // The selection survives the rotation (key_grid_flow.rotate clicks the key again).
  expect(screen.getByRole('button', { name: 'Key 1, Copy' })).toHaveAttribute('aria-pressed', 'true');
});

it('a page turn clears the key selection (G20)', async () => {
  const { user } = await openPro();
  await user.click(screen.getByRole('button', { name: 'Key 1, Copy' }));
  await vi.waitFor(() => expect(screen.getByRole('button', { name: 'Key 1, Copy' })).toHaveAttribute('aria-pressed', 'true'));
  await user.click(screen.getByRole('button', { name: 'Next module' }));
  await screen.findByRole('heading', { name: 'Expansion module 2' });
  expect(screen.getByRole('button', { name: 'Key 1, Copy' })).toHaveAttribute('aria-pressed', 'false');
  expect(screen.getByRole('button', { name: /^Module 2 CH1/ })).toBeInTheDocument();
});
