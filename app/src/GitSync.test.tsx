import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it } from 'vitest';
import { App } from './App';
import type { GitView } from './generated/core-protocol';
import { FakeCore } from './transport/fake';
import { NO_REPO } from './transport/fake-git';

const REPO: GitView = {
  ...NO_REPO, kind: 'repo', repo_root: '/profiles', branch: 'main', upstream: 'origin/main', last_commit: 'aa12345 Previous',
};
const labels = ['Initialize Git repository', 'Git commit...', 'Git pull', 'Git push', 'Git sync', 'Refresh Git status'];

async function start(view: GitView) {
  const core = new FakeCore();
  core.gitSetup = { view, warnOnCommit: true };
  const user = userEvent.setup();
  render(<App transport={core} />);
  await waitFor(() => expect(screen.getByRole('button', { name: 'Open folder' })).toBeEnabled());
  await user.click(screen.getByRole('button', { name: 'Open folder' }));
  await user.click(await screen.findByRole('button', { name: 'Open as Pro' }));
  await user.click(await screen.findByRole('button', { name: 'Use on Pro' }));
  await screen.findByRole('heading', { name: 'Shortcuts' });
  await user.click(within(screen.getByRole('navigation', { name: 'Rooms' })).getByRole('button', { name: /^Device/ }));
  const section = within(await screen.findByRole('region', { name: 'Git' }));
  const button = (name: string) => section.getByRole('button', { name });
  await waitFor(() => expect(button('Refresh Git status')).toBeEnabled());
  return { core, user, section, button };
}

beforeEach(() => localStorage.clear());

describe('Git in the Device room', () => {
  it('guides installation and initialization, then shows the new repository', async () => {
    const { core, user, button, section } = await start({ ...NO_REPO, kind: 'unavailable' });
    expect(section.getByText(/Install Git/)).toBeInTheDocument();
    expect(button('Initialize Git repository')).toBeDisabled();
    core.gitSetup.view = NO_REPO;
    await user.click(button('Refresh Git status'));
    await waitFor(() => expect(button('Initialize Git repository')).toBeEnabled());
    await user.click(button('Initialize Git repository'));
    await section.findByText('No commits yet');
    expect(section.getByText(/Set an upstream/)).toBeInTheDocument();
    expect(button('Git sync')).toBeDisabled();
  });

  it('shows the real reason when Git is unavailable because the installed version is too old', async () => {
    const reason = 'Git 2.26 or newer is required (found 2.20.1). Update Git and refresh.';
    const { section, button } = await start({ ...NO_REPO, kind: 'unavailable', error: reason });
    expect(section.getByText(reason)).toBeInTheDocument();
    expect(section.queryByText(/Install Git and add it to your PATH/)).not.toBeInTheDocument();
    expect(button('Initialize Git repository')).toBeDisabled();
  });

  it('shows branch status and shares disabled states with all six palette commands', async () => {
    const { core, user, section, button } = await start(REPO);
    expect(section.getByText('Working tree clean')).toBeInTheDocument();
    expect(section.getByText('main')).toBeInTheDocument();
    expect(button('Git commit...')).toBeDisabled();
    expect(button('Git pull')).toBeEnabled();
    act(() => core.publish({ git: { ...REPO, dirty_count: 2, ahead: 1, behind: 3 } }));
    expect(await section.findByText('2 changed files')).toBeInTheDocument();
    expect(section.getByText('origin/main · 1 ahead · 3 behind')).toBeInTheDocument();
    const disabled = labels.map((name) => button(name).hasAttribute('disabled'));
    expect(disabled).toEqual([true, false, true, true, true, false]);
    await user.keyboard('{Control>}k{/Control}');
    const palette = within(await screen.findByRole('dialog', { name: 'Command palette' }));
    expect(labels.map((name) => palette.getByRole('option', { name }).getAttribute('aria-disabled') === 'true')).toEqual(disabled);
    await user.keyboard('{Escape}');
    act(() => core.publish({ git: { ...REPO, ahead: 1 } }));
    await waitFor(() => expect(button('Git push')).toBeEnabled());
    act(() => core.startOperation('git_push'));
    await waitFor(() => expect(button('Refresh Git status')).toBeDisabled());
    for (const label of labels) expect(button(label)).toBeDisabled();
    act(() => core.endOperation());
  });

  it('requires a message and warns before recording a script that types text', async () => {
    const { user, core, button, section } = await start({ ...REPO, dirty_count: 1 });
    for (const choice of ['Cancel', 'Commit anyway']) {
      await user.click(button('Git commit...'));
      const dialog = within(await screen.findByRole('dialog', { name: 'Git commit' }));
      const input = dialog.getByRole('textbox', { name: 'Commit message' });
      const submit = dialog.getByRole('button', { name: 'Commit' });
      await user.type(input, '  ');
      expect(submit).toBeDisabled();
      await user.type(input, 'Edit key  ');
      await user.click(submit);
      const warning = within(await screen.findByRole('alertdialog', { name: 'Possible typed passwords in scripts' }));
      expect(warning.getByText(/key1.txt:1/)).toBeInTheDocument();
      await user.click(warning.getByRole('button', { name: choice }));
      await waitFor(() => expect(button('Refresh Git status')).toBeEnabled());
      if (choice === 'Cancel') expect(section.getByText('aa12345 Previous')).toBeInTheDocument();
    }
    expect(core.sent).toContainEqual(expect.objectContaining({ command: { name: 'git_commit', message: 'Edit key' } }));
    expect(screen.getByTestId('status')).toHaveTextContent('Committed: abc1234 Edit key');
    expect(section.getByText('abc1234 Edit key')).toBeInTheDocument();
    expect(section.getByText('Working tree clean')).toBeInTheDocument();
  });

  it('tells the user to reopen the folder when target_unknown accompanies editable=false', async () => {
    const { core } = await start(REPO);
    act(() => core.publish({ target_unknown: true, editable: false }));
    const status = screen.getByTestId('status');
    await waitFor(() => expect(status).toHaveTextContent('Folder could not be reloaded'));
    expect(status).toHaveTextContent('reopen the folder before saving');
    expect(status).not.toHaveTextContent('Save again.');
  });

  it('shows the branch name in the commit dialog and enables Push and Sync after first commit to an empty upstream', async () => {
    const emptyRemote: GitView = { ...REPO, unborn: true, last_commit: null, dirty_count: 1, ahead: 0, behind: 0 };
    const { core, user, button, section } = await start(emptyRemote);
    core.gitSetup.warnOnCommit = false;
    expect(button('Git push')).toBeDisabled();
    await user.click(button('Git commit...'));
    const dialog = within(await screen.findByRole('dialog', { name: 'Git commit' }));
    expect(dialog.getByText(/This commits all changes on/)).toHaveTextContent('main');
    await user.type(dialog.getByRole('textbox', { name: 'Commit message' }), 'Initial');
    await user.click(dialog.getByRole('button', { name: 'Commit' }));
    await waitFor(() => expect(section.getByText('origin/main · 1 ahead · 0 behind')).toBeInTheDocument());
    expect(button('Git push')).toBeEnabled();
    expect(button('Git sync')).toBeEnabled();
    await user.click(button('Git sync'));
    await waitFor(() => expect(section.getByText('origin/main · 0 ahead · 0 behind')).toBeInTheDocument());
    expect(core.sent).toContainEqual(expect.objectContaining({ command: { name: 'git_sync' } }));
  });
});
