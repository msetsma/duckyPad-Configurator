import { act, fireEvent, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { App } from './App';
import { FakeCore } from './transport/fake';

/** Opens the fake folder with `count` profiles (F18 R6: the list holds 30 and more). */
async function open(count: number, core = new FakeCore()) {
  core.profileCount = count;
  const user = userEvent.setup();
  render(<App transport={core} />);
  const button = await screen.findByRole('button', { name: 'Open folder' });
  await vi.waitFor(() => expect(button).toBeEnabled());
  await user.click(button);
  for (const [text, name] of [[/made from/, 'Open as Pro'], [/use this backup on/, 'Use on Pro']] as const) {
    await screen.findByText(text);
    await user.click(within(screen.getByRole('alertdialog')).getByRole('button', { name }));
  }
  await screen.findByRole('heading', { name: 'Shortcuts' });
  await vi.waitFor(() => expect(screen.getByRole('button', { name: 'Profile actions' })).toBeEnabled());
  return { core, user };
}

const list = () => screen.getByRole('tablist', { name: 'Profiles' });
const names = () => within(list()).getAllByRole('tab').map((tab) => tab.textContent);
const search = () => screen.getByRole('searchbox', { name: 'Filter profiles' });

describe('profile list', () => {
  it('holds 30 profiles, each with its key count and problem count', async () => {
    const { core } = await open(30);
    expect(names()).toHaveLength(30);
    expect(screen.getByText('30 of 63')).toBeVisible();
    const summaries = core.emitted.flatMap((m) => (m.type === 'state' ? [m.profile_summaries] : [])).at(-1)!;
    expect(summaries.filter((row) => (row.problems ?? 0) > 0).length).toBeGreaterThan(0);
    summaries.forEach((row, index) => {
      const tab = within(list()).getAllByRole('tab')[index];
      const keys = `${row.keys} key${row.keys === 1 ? '' : 's'}`;
      expect(tab).toHaveAccessibleDescription(row.problems ? `${keys}, ${row.problems} problem${row.problems === 1 ? '' : 's'}: Save stops on them` : keys);
      expect(tab).toHaveStyle({ '--swatch': row.bg_color });
    });
  });

  it('shows no problem count for a row whose scripts the core has not checked yet (B202)', async () => {
    const { core } = await open(3);
    const state = core.emitted.flatMap((m) => (m.type === 'state' ? [m] : [])).at(-1)!;
    const unchecked = state.profile_summaries.map((row) => ({ ...row, problems: null }));
    act(() => (core as unknown as { emit: (m: unknown) => void }).emit({ ...state, version: state.version + 1, profile_summaries: unchecked }));
    const tab = within(list()).getAllByRole('tab')[1];
    const keys = `${unchecked[1].keys} key${unchecked[1].keys === 1 ? '' : 's'}`;
    await vi.waitFor(() => expect(tab).toHaveAccessibleDescription(`${keys}, scripts not checked yet`));
    expect(list().querySelector('.profile-problems')).toBeNull();
  });

  it('filters the rows by name and clears the filter with Escape', async () => {
    const { user } = await open(30);
    await user.type(search(), 'zoo');
    expect(names()).toEqual(['Shortcuts', 'Zoom']); // the selected profile stays in view (B203)
    await user.clear(search());
    await user.type(search(), 'nothing like it');
    expect(names()).toEqual(['Shortcuts']);
    expect(screen.getByText('No profile matches "nothing like it".')).toBeVisible();
    await user.keyboard('{Escape}');
    expect(search()).toHaveValue('');
    expect(names()).toHaveLength(30);
  });

  it('shows the profile that New or Ctrl+digit selects under a filter (B203)', async () => {
    const { user } = await open(30);
    await user.type(search(), 'zoo');
    await user.click(screen.getByRole('button', { name: 'New profile' }));
    await user.type(screen.getByRole('textbox', { name: 'New profile name?' }), 'Work');
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'New profile' }));
    await screen.findByRole('heading', { name: 'Work' });
    expect(within(list()).getByRole('tab', { name: 'Work' })).toHaveAttribute('aria-selected', 'true');
    expect(names()).toEqual(['Work', 'Zoom']);

    within(list()).getByRole('tab', { name: 'Work' }).focus();
    await user.keyboard('{Control>}6{/Control}'); // Shortcuts, Work, Media, Photoshop, Zoom, Discord
    await screen.findByRole('heading', { name: 'Discord' });
    expect(within(list()).getByRole('tab', { name: 'Discord' })).toHaveAttribute('aria-selected', 'true');
    expect(search()).toHaveValue('zoo');
  });

  it('clears the filter when Connect loads another tree (B203)', async () => {
    const { user } = await open(30);
    await user.type(search(), 'zoo');
    await user.click(screen.getByRole('button', { name: 'Connect' }));
    await vi.waitFor(() => expect(screen.getByTestId('status')).toHaveTextContent('duckyPad Pro connected'));
    expect(search()).toHaveValue('');
    expect(names()).toHaveLength(30);
  });

  it('keeps focus on the selected profile when Down is pressed again before the reply (B204)', async () => {
    const { user } = await open(4, new FakeCore({ delay: 40 }));
    within(list()).getByRole('tab', { name: 'Shortcuts' }).focus();
    await user.keyboard('{ArrowDown}{ArrowDown}');
    await screen.findByRole('heading', { name: 'Media' });
    await vi.waitFor(() => expect(screen.getByRole('button', { name: 'Profile actions' })).toBeEnabled());
    expect(within(list()).getByRole('tab', { name: 'Media' })).toHaveAttribute('aria-selected', 'true');
    expect(within(list()).getByRole('tab', { name: 'Media' })).toHaveFocus();
  });

  it('keeps the tablist to tabs, and opens the profile menu from a key row (B205)', async () => {
    const { user } = await open(3);
    const keys = screen.getByRole('list', { name: 'Keys of Shortcuts' });
    expect(list()).not.toContainElement(keys);
    expect(within(list()).queryAllByRole('button')).toEqual([]);
    fireEvent.contextMenu(within(keys).getAllByRole('button')[0]);
    await user.click(await screen.findByRole('menuitem', { name: 'Rename' }));
    expect(screen.getByRole('textbox', { name: 'New name?' })).toHaveValue('Shortcuts');
  });

  it('moves between profiles with Up and Down', async () => {
    const { user } = await open(3);
    within(list()).getByRole('tab', { name: 'Shortcuts' }).focus();
    await user.keyboard('{ArrowDown}');
    expect(await screen.findByRole('heading', { name: 'Media' })).toBeVisible();
    expect(screen.getByRole('tab', { name: 'Media' })).toHaveFocus();
    await user.keyboard('{ArrowUp}');
    expect(await screen.findByRole('heading', { name: 'Shortcuts' })).toBeVisible();
  });

  it('lists the open profile\'s keys with their marks, and selects a key from there', async () => {
    const { core, user } = await open(5);
    await user.click(screen.getByRole('tab', { name: 'Zoom' })); // generated profile 2: key 1 holds a script that fails
    const keys = await screen.findByRole('list', { name: 'Keys of Zoom' });
    const rows = within(keys).getAllByRole('button');
    expect(rows[0]).toHaveAccessibleName('Copy, Key 1');
    expect(rows[1]).toHaveAccessibleName('Paste, Key 2, has a release script');
    expect(within(keys).getByRole('button', { name: /empty keys: select the first/ })).toBeVisible();
    await user.click(rows[1]);
    expect(core.sent.at(-1)).toMatchObject({ command: { name: 'select_key', slot: 1 } });
    await vi.waitFor(() => expect(within(keys).getByRole('button', { name: /^Paste/ })).toHaveAttribute('aria-pressed', 'true'));
    // One tab stop, on the selected key; Up, Down, Home and End move in the list, Enter selects.
    expect(rows.map((row) => row.tabIndex)).toEqual(rows.map((_, index) => (index === 1 ? 0 : -1)));
    rows[1].focus();
    await user.keyboard('{ArrowUp}');
    expect(rows[0]).toHaveFocus();
    await user.keyboard('{Enter}');
    await vi.waitFor(() => expect(core.sent.at(-1)).toMatchObject({ command: { name: 'select_key', slot: 0 } }));
    await user.keyboard('{End}');
    expect(rows.at(-1)).toHaveFocus();

    await user.click(screen.getByRole('tab', { name: 'Discord' }));
    const failing = within(await screen.findByRole('list', { name: 'Keys of Discord' })).getAllByRole('button')[0];
    expect(failing).toHaveAccessibleName('Copy, Key 1, 1 problem');
    expect(screen.getByRole('tab', { name: 'Discord' })).toHaveAccessibleDescription(/1 problem: Save stops on them/);
  });

  it('opens the profile menu on a right-click, for the profile it selects first', async () => {
    const { user } = await open(3);
    fireEvent.contextMenu(screen.getByRole('tab', { name: 'Media' }));
    await user.click(await screen.findByRole('menuitem', { name: 'Rename' }));
    expect(screen.getByRole('textbox', { name: 'New name?' })).toHaveValue('Media');
    expect(screen.getByRole('tab', { name: 'Media' })).toHaveAttribute('aria-selected', 'true');
  });

  it('imports from the profile menu and selects the imported profile', async () => {
    const { user } = await open(2);
    await user.click(screen.getByRole('button', { name: 'Profile actions' }));
    await user.click(await screen.findByRole('menuitem', { name: 'Import profile...' }));
    await user.click(within(await screen.findByRole('alertdialog')).getByRole('button', { name: 'OK' }));
    expect(await screen.findByRole('tab', { name: 'Imported' })).toHaveAttribute('aria-selected', 'true');
  });
});
