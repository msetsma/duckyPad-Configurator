// F18 R9: the status bar says what is unsaved, shows Save's steps while it runs and what it changed after.
// The steps and the result come from the core (`save_step`, `save_result`); here the fake sends them.
import { act, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { App } from './App';
import type { Command } from './generated/core-protocol';
import { FakeCore } from './transport/fake';
import type { FakeConnectSetup } from './transport/fake-connect';

type User = ReturnType<typeof userEvent.setup>;

const status = () => screen.getByTestId('status');
const saveButton = () => screen.getByRole('button', { name: /^(Save|Saving\.\.\.)$/ });
const unsaved = () => screen.queryByText(/^(\d+ )?[Uu]nsaved$/);
const steps = () => within(screen.getByTestId('status')).queryByRole('list', { name: 'Save steps' });
const deployButton = () => screen.getByRole('button', { name: /^(Deploy|Deploying\.\.\.)$/ });
const confirmDeploy = async (user: User) =>
  user.click(within(await screen.findByRole('alertdialog', { name: 'Deploy these changes?' })).getByRole('button', { name: 'Deploy' }));
/** Save's preview (F21, on by default): press its Save. */
const confirmPreview = async (user: User) =>
  user.click(within(await screen.findByRole('alertdialog', { name: 'Save these changes?' })).getByRole('button', { name: 'Save' }));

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
  await vi.waitFor(() => expect(saveButton()).toBeEnabled());
}

async function connected(setup: Partial<FakeConnectSetup> = {}) {
  const started = await start();
  started.core.connectSetup = { ...started.core.connectSetup, ...setup };
  await started.user.click(screen.getByRole('button', { name: 'Connect' }));
  await vi.waitFor(() => expect(saveButton()).toBeEnabled());
  return started;
}

function command(core: FakeCore, id: number, cmd: Command) {
  act(() => void core.send({ type: 'cmd', id, command: cmd }));
}

describe('Save feedback in the status bar', () => {
  it('shows what is unsaved beside Save, in the bar, and not during a Save', async () => {
    const { core, user } = await start();
    await openFolder(user);
    expect(unsaved()).toBeNull();
    act(() => core.publish({ unsaved: true }));
    const mark = await screen.findByText(/^(\d+ )?[Uu]nsaved$/);
    expect(mark.closest('.statusbar')).not.toBeNull();
    expect(saveButton()).not.toContainElement(mark);
    core.saveSetup = { ...core.saveSetup, staleKeyFiles: ['profile_Shortcuts/key3.txt'] };
    await user.click(saveButton());
    await screen.findByRole('alertdialog', { name: 'Delete old key files?' });
    expect(unsaved()).toBeNull();
  });

  it('shows the steps a Save runs, ticks the done ones and marks the running one', async () => {
    const { core, user } = await start();
    await openFolder(user);
    command(core, 900, { name: 'remove_profile' });
    await user.click(within(await screen.findByRole('alertdialog', { name: 'Remove profile' })).getByRole('button', { name: 'Remove profile' }));
    await user.click(saveButton());
    const ask = await screen.findByRole('alertdialog', { name: 'Delete profiles?' });
    const track = steps()!;
    expect(within(track).getAllByRole('listitem').map((item) => item.textContent)).toEqual(['Compile', 'Backup', 'Write']);
    expect(within(track).getByText('Backup').closest('li')).toHaveAttribute('aria-current', 'step');
    expect(within(track).getByText('Compile').closest('li')).toHaveClass('done');
    expect(within(track).getByText('Write').closest('li')).toHaveClass('todo');

    await user.click(within(ask).getByRole('button', { name: 'Delete 1 profile' }));
    await confirmPreview(user);
    await vi.waitFor(() => expect(status()).toHaveTextContent('Done!'));
    expect(steps()).toBeNull();
    expect(status()).toHaveTextContent('Removed Shortcuts.');
  });

  it('says what a Deploy to a Pro changed, after its eject and reboot steps (F8)', async () => {
    const { core, user } = await connected();
    command(core, 900, { name: 'new_profile', new_name: 'Photo' });
    await vi.waitFor(() => expect(unsaved()).toBeInTheDocument());
    await user.click(deployButton()); // saves the copy first, then writes the pad
    await confirmDeploy(user);
    await vi.waitFor(() => expect(status()).toHaveTextContent('Done!'));
    const sent = core.emitted.flatMap((m) => (m.type === 'save_step' ? [m.step] : []));
    expect(sent).toEqual(['compile', 'backup', 'write', 'compile', 'backup', 'write', 'eject', 'reboot']);
    expect(status()).toHaveTextContent('Added Photo.');
    expect(unsaved()).toBeNull();
  });

  it('says nothing changed when the target already matched', async () => {
    const { user } = await start();
    await openFolder(user);
    await user.click(saveButton());
    await confirmPreview(user);
    await vi.waitFor(() => expect(status()).toHaveTextContent('Done!'));
    expect(status()).toHaveTextContent('Nothing to change: the folder already matched.');
  });

  it('keeps what was written after an eject that timed out, beside "Saved, but not ejected"', async () => {
    const { core, user } = await connected();
    core.saveSetup = { ...core.saveSetup, eject: 'timeout' };
    command(core, 900, { name: 'new_profile', new_name: 'Photo' });
    await user.click(deployButton());
    await confirmDeploy(user);
    const warning = await screen.findByRole('alertdialog', { name: 'Do not unplug yet' });
    expect(within(steps()!).getByText('Eject').closest('li')).toHaveAttribute('aria-current', 'step');
    await user.click(within(warning).getByRole('button', { name: 'OK' }));
    await vi.waitFor(() => expect(status()).toHaveTextContent('Saved, but not ejected'));
    expect(status()).toHaveTextContent('Added Photo.');
  });

  it('shows no steps and no result for a refused Save', async () => {
    const { core, user } = await start();
    await openFolder(user);
    act(() => core.publish({ max_profiles: 0 }));
    await user.click(saveButton());
    const refusal = await screen.findByRole('alertdialog', { name: 'Error' });
    expect(steps()).toBeNull();
    await user.click(within(refusal).getByRole('button', { name: 'OK' }));
    await vi.waitFor(() => expect(status()).toHaveTextContent('Save cancelled'));
    expect(status()).not.toHaveTextContent(/Added|Changed|Removed|Nothing to change/);
  });

  it('drops the result with its note once the model changes again', async () => {
    const { core, user } = await start();
    await openFolder(user);
    await user.click(saveButton());
    await confirmPreview(user);
    await vi.waitFor(() => expect(status()).toHaveTextContent('already matched'));
    act(() => core.publish({ unsaved: true }));
    await vi.waitFor(() => expect(status()).not.toHaveTextContent('already matched'));
  });
});
