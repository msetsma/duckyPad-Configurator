// The key grid against the fake core: the commands go out and the core's state comes back (slices 4.4, 4.10).
import { EditorView } from '@codemirror/view';
import { fireEvent, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it, vi } from 'vitest';
import { App } from './App';
import { FakeCore } from './transport/fake';

/**
 * The page takes commands again. A command's state arrives before its reply (core-protocol.md, client rule 4), and
 * until the reply the page ignores the pad, Undo and the tabs: seeing the new state is not enough to go on.
 * Reads `aria-disabled`, which `toBeEnabled` does not look at.
 */
const ready = () => vi.waitFor(() => expect(screen.getByRole('button', { name: /Rotate/ })).not.toHaveAttribute('aria-disabled', 'true'));

async function openPro() {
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
  await ready();
  return { core, user };
}

const unsaved = () => screen.queryByText(/^(\d+ )?[Uu]nsaved$/);

it('selects, drags to swap, undoes and rotates through the core', async () => {
  const { core, user } = await openPro();
  await user.click(screen.getByRole('button', { name: 'Key 1, Copy' }));
  await vi.waitFor(() => expect(screen.getByRole('button', { name: 'Key 1, Copy' })).toHaveAttribute('aria-pressed', 'true'));
  expect(core.sent.at(-1)).toMatchObject({ command: { name: 'select_key', slot: 0 } });

  await ready();
  const source = screen.getByRole('button', { name: 'Key 1, Copy' });
  const target = screen.getByRole('button', { name: /^Encoder 2 push/ });
  fireEvent.pointerDown(source, { button: 0, clientX: 0, clientY: 0 });
  fireEvent.pointerMove(target, { buttons: 1, clientX: 90, clientY: 90 });
  fireEvent.pointerUp(target, { clientX: 90, clientY: 90 });
  await vi.waitFor(() => expect(screen.getByRole('button', { name: 'Encoder 2 push, Copy' })).toHaveAttribute('aria-pressed', 'true'));
  expect(screen.getByRole('button', { name: 'Key 1, empty' })).toBeInTheDocument();
  expect(unsaved()).toBeInTheDocument();

  await ready();
  await user.click(screen.getByRole('button', { name: 'Undo move key' }));
  await vi.waitFor(() => expect(screen.getByRole('button', { name: 'Key 1, Copy' })).toHaveAttribute('aria-pressed', 'true'));
  await vi.waitFor(() => expect(unsaved()).toBeNull());

  await ready();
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
  await ready();
  await user.click(screen.getByRole('button', { name: 'Next module' }));
  await screen.findByRole('heading', { name: 'Expansion module 2' });
  expect(screen.getByRole('button', { name: 'Key 1, Copy' })).toHaveAttribute('aria-pressed', 'false');
  expect(screen.getByRole('button', { name: /^Module 2 CH1/ })).toBeInTheDocument();
});

it('Ctrl+Z on a key swaps the last swap back (G18)', async () => {
  const { core, user } = await openPro();
  screen.getByRole('button', { name: 'Key 1, Copy' }).focus();
  await user.keyboard('m{ArrowDown}{Enter}');
  await vi.waitFor(() => expect(screen.getByRole('button', { name: 'Key 5, Copy' })).toHaveAttribute('aria-pressed', 'true'));
  await vi.waitFor(() => expect(screen.getByRole('button', { name: 'Undo move key' })).toBeEnabled());
  await user.keyboard('{Control>}z{/Control}');
  await vi.waitFor(() => expect(screen.getByRole('button', { name: 'Key 1, Copy' })).toHaveAttribute('aria-pressed', 'true'));
  expect(core.sent.at(-1)).toMatchObject({ command: { name: 'undo' } });
  await vi.waitFor(() => expect(unsaved()).toBeNull());
});

/** Remove key, from the key strip's menu. */
async function removeKey(user: ReturnType<typeof userEvent.setup>) {
  await vi.waitFor(() => expect(screen.getByRole('switch', { name: 'Allow abort' })).toBeEnabled());
  await user.click(screen.getByRole('button', { name: 'Key menu' }));
  const remove = await screen.findByRole('menuitem', { name: 'Remove key' });
  expect(remove).not.toHaveAttribute('aria-disabled');
  await user.click(remove);
}

it('Ctrl+Z after Remove key puts the key back with its script (K10)', async () => {
  const { core, user } = await openPro();
  await user.click(screen.getByRole('button', { name: 'Key 1, Copy' }));
  await removeKey(user);
  await vi.waitFor(() => expect(screen.getByRole('button', { name: 'Key 1, empty' })).toBeInTheDocument());
  await vi.waitFor(() => expect(screen.getByRole('button', { name: 'Undo remove key' })).toBeEnabled());
  // The menu hands the focus back to its button in the key strip (a browser does; jsdom does not move it back from a
  // clicked item, so the test puts it there); Ctrl+Z works from there.
  screen.getByRole('button', { name: 'Key menu' }).focus();
  await user.keyboard('{Control>}z{/Control}');
  await vi.waitFor(() => expect(screen.getByRole('button', { name: 'Key 1, Copy' })).toHaveAttribute('aria-pressed', 'true'));
  expect(core.sent.at(-1)).toMatchObject({ command: { name: 'undo' } });
  const box = await screen.findByRole('textbox', { name: 'On Press script', hidden: true });
  expect(EditorView.findFromDOM(box)!.state.doc.toString()).toBe('CONTROL c');
  await vi.waitFor(() => expect(unsaved()).toBeNull());
  await ready();
  expect(screen.getByRole('button', { name: 'Undo' })).toBeDisabled();
  expect(screen.getByRole('button', { name: 'Redo remove key' })).toBeEnabled();
});

it('Undo after showing another profile brings the removed key back and shows its profile', async () => {
  const { user } = await openPro();
  await user.click(screen.getByRole('button', { name: 'Key 1, Copy' }));
  await removeKey(user);
  await vi.waitFor(() => expect(screen.getByRole('button', { name: 'Undo remove key' })).toBeEnabled());
  await user.click(screen.getByRole('tab', { name: 'Media' }));
  await screen.findByRole('heading', { name: 'Media' });
  await ready();
  await user.click(screen.getByRole('button', { name: 'Undo remove key' }));
  await screen.findByRole('heading', { name: 'Shortcuts' });
  await vi.waitFor(() => expect(screen.getByRole('button', { name: 'Key 1, Copy' })).toHaveAttribute('aria-pressed', 'true'));
});
