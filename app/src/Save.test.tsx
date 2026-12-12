// Slice 4.8: Save to a local folder, and F21's preview before it writes. The core (here the fake,
// `transport/fake-save.ts`) runs every check and asks every question; these tests check that the page sends Save, shows each question and sends
// the answer picked, and shows how the Save ended.
import { act, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { App } from './App';
import type { Command } from './generated/core-protocol';
import { FakeCore } from './transport/fake';

type User = ReturnType<typeof userEvent.setup>;

const status = () => screen.getByTestId('status');
const saveButton = () => screen.getByRole('button', { name: /^(Save|Saving\.\.\.)$/ });
const badge = () => screen.queryByText('Unsaved', { exact: true });
const saves = (core: FakeCore) => core.sent.filter((m) => m.type === 'cmd' && m.command.name === 'save').length;

async function start() {
  const core = new FakeCore();
  const user = userEvent.setup();
  render(<App transport={core} />);
  const open = await screen.findByRole('button', { name: 'Open folder' });
  await vi.waitFor(() => expect(open).toBeEnabled());
  return { core, user };
}

async function openFolder(user: User) {
  await user.click(screen.getByRole('button', { name: 'Open folder' }));
  for (const [text, name] of [[/made from/, 'Open as Pro'], [/use this backup on/, 'Use on Pro']] as const) {
    await screen.findByText(text);
    await user.click(within(screen.getByRole('alertdialog')).getByRole('button', { name }));
  }
  await screen.findByRole('heading', { name: 'Shortcuts' });
  await vi.waitFor(() => expect(saveButton()).toBeEnabled());
}

async function question(title: string) {
  return screen.findByRole('alertdialog', { name: title });
}

async function answer(user: User, title: string, button: string) {
  await user.click(within(await question(title)).getByRole('button', { name: button }));
}

/** Save's preview (F21, on by default): press its Save. */
const confirmPreview = (user: User) => answer(user, 'Save these changes?', 'Save');

/** A command the page did not send itself, as another part of the UI would; its question shows in the page. */
function command(core: FakeCore, id: number, cmd: Command) {
  act(() => void core.send({ type: 'cmd', id, command: cmd }));
}

describe('Save to a local folder', () => {
  it('stays off until a folder is loaded', async () => {
    await start();
    expect(saveButton()).toBeDisabled();
  });

  it('saves with the flush first, shows the busy state, then "Done!" and clears the Unsaved badge', async () => {
    const { core, user } = await start();
    await openFolder(user);
    act(() => core.publish({ unsaved: true }));
    await vi.waitFor(() => expect(badge()).toBeInTheDocument());
    core.saveSetup = { ...core.saveSetup, skipped: ['profile_Old (not in profile_info.txt)'] };

    await user.click(saveButton());
    const notice = await question('Some files were not loaded');
    // Busy: the button says so and is off (focusable, so the focus stays on it), the badge hides, the status line names the step.
    expect(saveButton()).toHaveTextContent('Saving...');
    expect(saveButton()).toHaveAttribute('aria-disabled', 'true');
    expect(screen.getByTestId('busy-overlay')).toBeInTheDocument();
    expect(badge()).toBeNull();
    expect(status()).toHaveTextContent('Saving...');
    // The core asked for the pending text after accepting Save, and the page answered.
    const kinds = core.sent.map((m) => (m.type === 'cmd' ? m.command.name : m.type));
    expect(kinds.slice(kinds.indexOf('save'))).toContain('flushed');
    await user.click(within(notice).getByRole('button', { name: 'OK' }));
    await confirmPreview(user);

    await vi.waitFor(() => expect(status()).toHaveTextContent('Done!'));
    expect(status()).toHaveTextContent('Local folder (duckyPad Pro)');
    expect(status()).toHaveTextContent('/example/profiles');
    expect(badge()).toBeNull();
    expect(saveButton()).toHaveTextContent('Save');
    expect(screen.queryByRole('alert')).toBeNull();

    // The notice is once per load; the next edit makes "Done!" old news.
    await user.click(saveButton());
    await vi.waitFor(() => expect(saves(core)).toBe(2));
    await confirmPreview(user);
    await vi.waitFor(() => expect(status()).toHaveTextContent('Done!'));
    expect(screen.queryByRole('alertdialog')).toBeNull();
    act(() => core.publish({ unsaved: true }));
    await vi.waitFor(() => expect(status()).not.toHaveTextContent('Done!'));
  });

  it('asks before deleting a removed profile: No cancels and keeps the edits, Yes saves', async () => {
    const { core, user } = await start();
    await openFolder(user);
    command(core, 900, { name: 'remove_profile' });
    await answer(user, 'Remove profile', 'Remove profile');
    await vi.waitFor(() => expect(badge()).toBeInTheDocument());

    await user.click(saveButton());
    const ask = await question('Delete profiles?');
    expect(ask).toHaveTextContent('Save will delete this profile from the folder:');
    expect(ask).toHaveTextContent('- Shortcuts');
    await user.click(within(ask).getByRole('button', { name: 'Cancel save' }));
    await vi.waitFor(() => expect(status()).toHaveTextContent('Save cancelled'));
    expect(badge()).toBeInTheDocument();
    expect(core.sent).toContainEqual(expect.objectContaining({ type: 'answer', value: false }));

    await user.click(saveButton());
    await answer(user, 'Delete profiles?', 'Delete 1 profile');
    await confirmPreview(user);
    await vi.waitFor(() => expect(status()).toHaveTextContent('Done!'));
    expect(badge()).toBeNull();
  });

  it('puts the focus on No in a warning question, so Enter keeps the old key files', async () => {
    const { core, user } = await start();
    await openFolder(user);
    core.saveSetup = { ...core.saveSetup, staleKeyFiles: ['profile_Shortcuts/key3.dsb', 'profile_Shortcuts/key3.txt'] };
    await user.click(saveButton());
    const ask = await question('Delete old key files?');
    expect(ask).toHaveTextContent('profile_Shortcuts/key3.dsb');
    await vi.waitFor(() => expect(within(ask).getByRole('button', { name: 'No' })).toHaveFocus());
    await user.keyboard('{Enter}');
    await question('Save these changes?');
    const answers = core.sent.filter((m) => m.type === 'answer');
    expect(answers.at(-1)).toMatchObject({ value: false });
    await confirmPreview(user);
    await vi.waitFor(() => expect(status()).toHaveTextContent('Done!'));
  });

  it('shows a compile error and "Save FAILED!", and the edits stay unsaved', async () => {
    const { core, user } = await start();
    await openFolder(user);
    command(core, 901, { name: 'select_key', slot: 0 });
    command(core, 902, { name: 'store_script', profile: 0, slot: 0, tab: 'press', text: 'CONTROL c\nBOGUS' });
    await vi.waitFor(() => expect(badge()).toBeInTheDocument());

    await user.click(saveButton());
    const error = await question('Error');
    expect(error).toHaveTextContent('Profile "Shortcuts", key 1:');
    expect(error).toHaveTextContent('Line 2: BOGUS');
    await user.click(within(error).getByRole('button', { name: 'OK' }));
    const second = await screen.findByText('Backup save failed');
    await user.click(within(second.closest('[role="alertdialog"]') as HTMLElement).getByRole('button', { name: 'OK' }));
    await vi.waitFor(() => expect(status()).toHaveTextContent('Save FAILED!'));
    expect(badge()).toBeInTheDocument();
  });

  it('says the folder state is unknown after a sync that failed part way, until a Save ends well', async () => {
    const { core, user } = await start();
    await openFolder(user);
    core.saveSetup = { ...core.saveSetup, failSync: true };
    await user.click(saveButton());
    await confirmPreview(user);
    const info = await question('save_click');
    expect(info).toHaveTextContent('Press Save again when the cause is fixed.');
    await user.click(within(info).getByRole('button', { name: 'OK' }));
    await vi.waitFor(() => expect(status()).toHaveTextContent('Save did not finish'));
    expect(status()).toHaveTextContent('The folder may hold old and new files. Save again.');
    expect(status().querySelector('.dot')).toHaveClass('err');
    expect(badge()).toBeInTheDocument();
    expect(status()).not.toHaveTextContent('Backing up current profiles...');

    core.saveSetup = { ...core.saveSetup, failSync: false };
    await user.click(saveButton());
    await confirmPreview(user);
    await vi.waitFor(() => expect(status()).toHaveTextContent('Done!'));
    expect(status()).toHaveTextContent('Local folder (duckyPad Pro)');
    expect(status().querySelector('.dot')).toHaveClass('ok');
    expect(badge()).toBeNull();
  });
});

describe('the Save preview (F21)', () => {
  const questions = (core: FakeCore) => core.emitted.flatMap((m) => (m.type === 'question' ? [m.kind] : []));
  const wrote = (core: FakeCore) => core.emitted.some((m) => m.type === 'save_result' || (m.type === 'save_step' && m.step === 'write'));

  it('comes after the delete question, lists the removed profile, and Cancel writes nothing and keeps the edits', async () => {
    const { core, user } = await start();
    await openFolder(user);
    command(core, 900, { name: 'remove_profile' });
    await answer(user, 'Remove profile', 'Remove profile');
    await vi.waitFor(() => expect(badge()).toBeInTheDocument());

    await user.click(saveButton());
    await answer(user, 'Delete profiles?', 'Delete 1 profile');
    const ask = await question('Save these changes?');
    expect(within(within(ask).getByRole('region', { name: 'Removed profiles' })).getByText('Shortcuts')).toBeVisible();
    expect(within(ask).getByRole('button', { name: 'Save' })).toHaveClass('danger');
    await user.click(within(ask).getByRole('button', { name: 'Cancel' }));
    await vi.waitFor(() => expect(status()).toHaveTextContent('Save cancelled'));
    expect(badge()).toBeInTheDocument();
    expect(wrote(core)).toBe(false);
    expect(questions(core).slice(-2)).toEqual(['askyesno_warning', 'save_preview']);
  });

  it('is not asked while Show Save preview is off', async () => {
    const { core, user } = await start();
    await openFolder(user);
    command(core, 901, { name: 'set_save_preview', on: false });
    act(() => core.publish({ unsaved: true }));
    await user.click(saveButton());
    await vi.waitFor(() => expect(status()).toHaveTextContent('Done!'));
    expect(questions(core)).not.toContain('save_preview');
    expect(wrote(core)).toBe(true);
  });
});

describe('the Save shortcut', () => {
  it('saves on Ctrl+S and Cmd+S, never before a load or while a dialog is open', async () => {
    const { core, user } = await start();
    const event = new KeyboardEvent('keydown', { key: 's', ctrlKey: true, bubbles: true, cancelable: true });
    act(() => void window.dispatchEvent(event));
    expect(event.defaultPrevented).toBe(true); // never the browser's "Save page as"
    expect(saves(core)).toBe(0);

    await openFolder(user);
    await user.keyboard('{Control>}s{/Control}');
    await confirmPreview(user);
    await vi.waitFor(() => expect(status()).toHaveTextContent('Done!'));
    await vi.waitFor(() => expect(saveButton()).toBeEnabled());
    await user.keyboard('{Meta>}S{/Meta}');
    await vi.waitFor(() => expect(saves(core)).toBe(2));
    await confirmPreview(user);
    await vi.waitFor(() => expect(saveButton()).toBeEnabled());

    // The rename dialog holds a name that is not in the model yet: Save waits until it closes.
    await user.click(screen.getByRole('button', { name: 'Profile actions' }));
    await user.click(await screen.findByRole('menuitem', { name: 'Rename' }));
    await screen.findByRole('dialog', { name: 'Rename profile' });
    await user.keyboard('{Control>}s{/Control}');
    expect(saves(core)).toBe(2);
    await user.keyboard('{Alt>}{Control>}s{/Control}{/Alt}');
    expect(saves(core)).toBe(2);
  });
});
