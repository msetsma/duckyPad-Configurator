// F18 R8: the first run. The empty stage offers Connect, Open folder and Open a backup as buttons, and keeps the
// core's hint (`State.connect_hint`) in view once a Connect that loaded nothing has closed its question.
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { App } from './App';
import { EmptyState } from './EmptyState';
import type { State } from './generated/core-protocol';
import { FakeCore } from './transport/fake';

const PRO = { model: 'pro', serial: 'DP24-4F21', firmware: '3.2.0' } as const;
const stage = () => screen.getByRole('region', { name: 'No duckyPad loaded' });
const centre = (name: string) => within(stage()).getByRole('button', { name });

async function start(core = new FakeCore()) {
  const user = userEvent.setup();
  render(<App transport={core} />);
  await vi.waitFor(() => expect(centre('Connect a duckyPad')).toBeEnabled());
  return { core, user };
}

async function answer(user: ReturnType<typeof userEvent.setup>, button: string) {
  await user.click(within(await screen.findByRole('alertdialog')).getByRole('button', { name: button }));
}

describe('EmptyState', () => {
  it('names the shortcut Connect really has on both Connect buttons, not the palette key', async () => {
    await start();
    const connects = screen.getAllByRole('button', { name: /^Connect( a duckyPad)?$/ });
    expect(connects).toHaveLength(2);
    for (const button of connects) expect(button).toHaveAttribute('aria-keyshortcuts', 'Control+Shift+K Meta+Shift+K');
  });

  it('offers the three ways in and New pad copy, and no hint before a Connect', async () => {
    await start();
    expect(within(stage()).getAllByRole('button').map((b) => b.textContent)).toEqual(
      ['Connect a duckyPad', 'Open a profile folder', 'Open a backup', 'New pad copy...']);
    expect(screen.queryByRole('note')).toBeNull();
  });

  it('keeps the not-found tips after the question, until a Connect finds a duckyPad', async () => {
    const core = new FakeCore();
    core.connectSetup = { ...core.connectSetup, devices: [] };
    const { user } = await start(core);
    await user.click(centre('Connect a duckyPad'));
    await answer(user, 'Cancel');
    const hint = await screen.findByRole('note', { name: 'duckyPad not found!' });
    expect(within(hint).getAllByRole('listitem').map((li) => li.textContent)).toEqual(
      ['Use Upper USB Port', 'Ensure not in Bluetooth Mode', 'Try Another Cable', 'Try an USB Hub']);

    core.connectSetup = { ...core.connectSetup, devices: [PRO] };
    await user.click(centre('Connect a duckyPad'));
    await screen.findByRole('list', { name: 'Keys' });
    expect(screen.queryByRole('region', { name: 'No duckyPad loaded' })).toBeNull();
  });

  it('opens a profile folder through the core, which asks for the folder', async () => {
    const { core, user } = await start();
    await user.click(centre('Open a profile folder'));
    await answer(user, 'Open as Pro');
    await answer(user, 'Use on Pro');
    await screen.findByRole('list', { name: 'Keys' });
    expect(core.sent).toContainEqual(expect.objectContaining({ command: { name: 'open_folder' } }));
    expect(core.pickedIn).toEqual([null]);
  });

  it('opens a backup with a picker that starts in the backups folder', async () => {
    const { core, user } = await start();
    await user.click(centre('Open a backup'));
    await answer(user, 'Open as Pro');
    await answer(user, 'Use on Pro');
    await screen.findByRole('list', { name: 'Keys' });
    expect(core.pickedIn).toEqual(['/appdata/profile_backups']);
    expect(core.sent).toContainEqual(expect.objectContaining({ command: { name: 'open_folder', path: '/example/profiles' } }));
  });

  it('a cancelled backup picker sends nothing', async () => {
    const { core, user } = await start(new FakeCore({ pickerPath: null }));
    const before = core.sent.length;
    await user.click(centre('Open a backup'));
    await vi.waitFor(() => expect(core.pickedIn).toHaveLength(1));
    expect(core.sent.slice(before)).toEqual([]);
  });

  it('shows a hint of paragraphs as paragraphs', () => {
    const hint = { title: "duckyPad detected, but I couldn't open it.", text: 'Linux lets a normal user open it.\n\nRunning from source?' };
    render(<EmptyState state={{ backups_dir: '/b', connect_hint: hint, pad_copies: [] } as unknown as State} locked={false} send={vi.fn()} chooseFolder={vi.fn()} openDialog={vi.fn()} />);
    const note = screen.getByRole('note', { name: hint.title });
    expect(within(note).queryByRole('list')).toBeNull();
    expect(note).toHaveTextContent('Linux lets a normal user open it.Running from source?');
  });

  it('turns its buttons off while the page is locked or the core is not ready', () => {
    const { rerender } = render(<EmptyState state={null} locked={false} send={vi.fn()} chooseFolder={vi.fn()} openDialog={vi.fn()} />);
    for (const button of within(stage()).getAllByRole('button')) expect(button).toBeDisabled();
    // Locked, a button keeps the focus it has (aria-disabled), as Connect in the status bar does.
    rerender(<EmptyState state={{ backups_dir: '/b', connect_hint: null, pad_copies: [] } as unknown as State} locked send={vi.fn()} chooseFolder={vi.fn()} openDialog={vi.fn()} />);
    for (const button of within(stage()).getAllByRole('button')) expect(button).toHaveAttribute('aria-disabled', 'true');
  });
});
