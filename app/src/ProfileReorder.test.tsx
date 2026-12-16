import { act, fireEvent, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { App } from './App';
import { keyTarget } from './profileReorder';
import { FakeCore } from './transport/fake';

/** Opens the fake folder (Shortcuts, Media) and adds "Games" after Media. */
async function openThree() {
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
  await user.click(await screen.findByRole('tab', { name: 'Media' }));
  await screen.findByRole('heading', { name: 'Media' });
  await user.click(screen.getByRole('button', { name: 'New profile' }));
  await user.type(screen.getByRole('textbox', { name: 'New profile name?' }), 'Games');
  await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'New profile' }));
  await screen.findByRole('heading', { name: 'Games' });
  await vi.waitFor(() => expect(screen.getByRole('button', { name: 'Profile actions' })).toBeEnabled());
  return { core, user };
}

const order = () => within(screen.getByRole('tablist', { name: 'Profiles' })).getAllByRole('tab').map((tab) => tab.querySelector('.name')!.textContent);
const moves = (core: FakeCore) => core.sent.flatMap((m) => (m.type === 'cmd' && m.command.name === 'move_profile_to' ? [m.command] : []));

describe('profile reorder', () => {
  it('drags a profile onto another tab and selects it at its new row', async () => {
    const { core } = await openThree();
    const [shortcuts, , games] = within(screen.getByRole('tablist', { name: 'Profiles' })).getAllByRole('tab');
    fireEvent.pointerDown(shortcuts, { button: 0, clientX: 10, clientY: 10 });
    fireEvent.pointerMove(games, { clientX: 200, clientY: 10 });
    expect(games).toHaveAttribute('data-drop', 'after');
    expect(shortcuts).toHaveAttribute('data-dragging');
    fireEvent.pointerUp(games, { clientX: 200, clientY: 10 });
    await vi.waitFor(() => expect(order()).toEqual(['Media', 'Games', 'Shortcuts']));
    expect(moves(core)).toEqual([{ name: 'move_profile_to', source: 0, target: 2 }]);
    expect(await screen.findByRole('heading', { name: 'Shortcuts' })).toBeVisible();
    expect(screen.getByRole('tab', { name: 'Shortcuts' })).toHaveAttribute('aria-selected', 'true');
    expect(document.querySelector('[data-drop]')).toBeNull();
  });

  it('treats a press without movement as a click and cancels a drag on Escape or off the tabs', async () => {
    const { core } = await openThree();
    const [shortcuts, media] = within(screen.getByRole('tablist', { name: 'Profiles' })).getAllByRole('tab');
    fireEvent.pointerDown(media, { button: 0, clientX: 10, clientY: 10 });
    fireEvent.pointerMove(media, { clientX: 12, clientY: 11 });
    fireEvent.pointerUp(media, { clientX: 12, clientY: 11 });
    expect(media).not.toHaveAttribute('data-dragging');

    fireEvent.pointerDown(media, { button: 0, clientX: 10, clientY: 10 });
    fireEvent.pointerMove(shortcuts, { clientX: -100, clientY: 10 });
    expect(shortcuts).toHaveAttribute('data-drop', 'before');
    fireEvent.keyDown(window, { key: 'Escape' });
    fireEvent.pointerUp(shortcuts, { clientX: -100, clientY: 10 });

    fireEvent.pointerDown(media, { button: 0, clientX: 10, clientY: 10 });
    fireEvent.pointerMove(document.body, { clientX: 10, clientY: 300 });
    fireEvent.pointerUp(document.body, { clientX: 10, clientY: 300 });
    await new Promise((resolve) => setTimeout(resolve, 20));
    expect(moves(core)).toEqual([]);
    expect(order()).toEqual(['Shortcuts', 'Media', 'Games']);
  });

  it('moves the focused tab with Alt+arrow keys and keeps the focus on it', async () => {
    const { core, user } = await openThree();
    const games = screen.getByRole('tab', { name: 'Games' });
    games.focus();
    await user.keyboard('{Alt>}{ArrowLeft}{/Alt}'); // the list is vertical: left and right move nothing
    await user.keyboard('{Alt>}{ArrowUp}{/Alt}');
    await vi.waitFor(() => expect(order()).toEqual(['Shortcuts', 'Games', 'Media']));
    await vi.waitFor(() => expect(screen.getByRole('tab', { name: 'Games' })).toHaveFocus());
    await user.keyboard('{Alt>}{Home}{/Alt}');
    await vi.waitFor(() => expect(order()).toEqual(['Games', 'Shortcuts', 'Media']));
    await vi.waitFor(() => expect(screen.getByRole('tab', { name: 'Games' })).toHaveFocus());
    await user.keyboard('{Alt>}{ArrowUp}{/Alt}'); // already first: nothing is sent
    expect(moves(core)).toEqual([
      { name: 'move_profile_to', source: 2, target: 1 },
      { name: 'move_profile_to', source: 1, target: 0 },
    ]);
    expect(screen.getByRole('heading', { name: 'Games' })).toBeVisible();
  });

  it('keeps the focus on a tab moved onto the selected row, and none left for a later change', async () => {
    const { core, user } = await openThree(); // Games, the last row, is selected
    screen.getByRole('tab', { name: 'Shortcuts' }).focus();
    await user.keyboard('{Alt>}{End}{/Alt}'); // the selected row and the count stay the same
    await vi.waitFor(() => expect(order()).toEqual(['Media', 'Games', 'Shortcuts']));
    await vi.waitFor(() => expect(screen.getByRole('tab', { name: 'Shortcuts' })).toHaveFocus());
    expect(moves(core)).toEqual([{ name: 'move_profile_to', source: 0, target: 2 }]);
    // A later selection change from elsewhere leaves the focus alone: nothing is held back from the move.
    const other = within(screen.getByRole('navigation', { name: 'Rooms' })).getByRole('button', { name: 'Settings' });
    other.focus();
    await act(() => core.send({ type: 'cmd', id: 50, command: { name: 'select_profile', index: 0 } }));
    await screen.findByRole('heading', { name: 'Media' });
    await new Promise((resolve) => setTimeout(resolve, 20));
    expect(other).toHaveFocus();
  });

  it('moves a profile by its row while the search hides rows', async () => {
    const { core, user } = await openThree();
    await user.type(screen.getByRole('searchbox', { name: 'Filter profiles' }), 'a');
    await vi.waitFor(() => expect(order()).toEqual(['Media', 'Games']));
    const games = screen.getByRole('tab', { name: 'Games' });
    const media = screen.getByRole('tab', { name: 'Media' });
    fireEvent.pointerDown(games, { button: 0, clientX: 10, clientY: 40 });
    fireEvent.pointerMove(media, { clientX: 10, clientY: 10 });
    expect(media).toHaveAttribute('data-drop', 'before');
    fireEvent.pointerUp(media, { clientX: 10, clientY: 10 });
    await vi.waitFor(() => expect(order()).toEqual(['Games', 'Media']));
    screen.getByRole('tab', { name: 'Games' }).focus();
    await user.keyboard('{Alt>}{Home}{/Alt}');
    await vi.waitFor(() => expect(moves(core)).toHaveLength(2));
    expect(moves(core)).toEqual([
      { name: 'move_profile_to', source: 2, target: 1 },
      { name: 'move_profile_to', source: 1, target: 0 },
    ]);
    await user.clear(screen.getByRole('searchbox', { name: 'Filter profiles' }));
    await vi.waitFor(() => expect(order()).toEqual(['Games', 'Shortcuts', 'Media']));
  });

  it('moves the selected profile to a typed position', async () => {
    const { core, user } = await openThree();
    await user.click(screen.getByRole('button', { name: 'Profile actions' }));
    await user.click(await screen.findByRole('menuitem', { name: 'Move to position...' }));
    const box = screen.getByRole('textbox', { name: /New position for "Games" \(1 to 3\)/ });
    const move = within(screen.getByRole('dialog')).getByRole('button', { name: 'Move' });
    await user.clear(box);
    await user.type(box, '4');
    expect(move).toBeDisabled();
    await user.clear(box);
    await user.type(box, '1');
    expect(screen.getByText(/shows it as profile 1/)).toBeVisible();
    await user.click(move);
    await vi.waitFor(() => expect(order()).toEqual(['Games', 'Shortcuts', 'Media']));
    expect(moves(core)).toEqual([{ name: 'move_profile_to', source: 2, target: 0 }]);
  });

  it('selects the previous row after removing the last one', async () => {
    const { user } = await openThree();
    await user.click(screen.getByRole('button', { name: 'Profile actions' }));
    await user.click(await screen.findByRole('menuitem', { name: 'Remove' }));
    await user.click(within(await screen.findByRole('alertdialog')).getByRole('button', { name: 'Remove profile' }));
    await vi.waitFor(() => expect(order()).toEqual(['Shortcuts', 'Media']));
    expect(await screen.findByRole('heading', { name: 'Media' })).toBeVisible();
    expect(screen.getByRole('tab', { name: 'Media' })).toHaveAttribute('aria-selected', 'true');
  });
});

describe('keyTarget', () => {
  const press = (key: string, altKey = true) => ({ key, altKey, ctrlKey: false, metaKey: false, shiftKey: false });

  it('maps Alt with Up, Down, Home and End to a clamped row', () => {
    expect(keyTarget(press('ArrowDown'), 1, 3)).toBe(2);
    expect(keyTarget(press('ArrowDown'), 2, 3)).toBe(2);
    expect(keyTarget(press('ArrowUp'), 0, 3)).toBe(0);
    expect(keyTarget(press('Home'), 2, 3)).toBe(0);
    expect(keyTarget(press('End'), 0, 3)).toBe(2);
  });

  it('ignores keys without Alt, with another modifier, or that do not move', () => {
    expect(keyTarget(press('ArrowDown', false), 1, 3)).toBeNull();
    expect(keyTarget({ ...press('ArrowDown'), shiftKey: true }, 1, 3)).toBeNull();
    expect(keyTarget(press('ArrowRight'), 1, 3)).toBeNull();
    expect(keyTarget(press('x'), 1, 3)).toBeNull();
  });
});
