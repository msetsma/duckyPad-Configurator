import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, expect, it } from 'vitest';
import { App } from './App';
import type { GitView } from './generated/core-protocol';
import { FakeCore } from './transport/fake';
import { NO_REPO } from './transport/fake-git';

const REPO: GitView = {
  ...NO_REPO, repo: true, branch: 'main', upstream: 'origin/main', last_commit: 'aa12345 Previous', remote_name: 'me/pads',
  on_github: true,
};

async function start(view: GitView) {
  const core = new FakeCore();
  core.git = view;
  const user = userEvent.setup();
  render(<App transport={core} />);
  await waitFor(() => expect(screen.getByRole('button', { name: 'Open folder' })).toBeEnabled());
  await user.click(screen.getByRole('button', { name: 'Open folder' }));
  await user.click(await screen.findByRole('button', { name: 'Open as Pro' }));
  await user.click(await screen.findByRole('button', { name: 'Use on Pro' }));
  await screen.findByRole('heading', { name: 'Shortcuts' });
  await user.click(within(screen.getByRole('navigation', { name: 'Rooms' })).getByRole('button', { name: /^Device/ }));
  const card = within(await screen.findByRole('region', { name: 'GitHub' }));
  return { core, user, card };
}

beforeEach(() => localStorage.clear());

it('creates a repository, then says how to add GitHub', async () => {
  const { user, card } = await start(NO_REPO);
  await user.click(card.getByRole('button', { name: 'Create repository' }));
  expect(await card.findByText('No commits yet')).toBeInTheDocument();
  expect(card.getByText(/git remote add origin/)).toBeInTheDocument();
  expect(card.getByRole('button', { name: 'Push' })).toBeDisabled();
});

it('commits with a message after the password warning, then pushes', async () => {
  const { core, user, card } = await start({ ...REPO, changed: 2 });
  expect(card.getByText('me/pads')).toBeInTheDocument();
  expect(card.getByText('2 changed files')).toBeInTheDocument();
  await user.click(card.getByRole('button', { name: 'Commit...' }));
  const dialog = within(await screen.findByRole('dialog', { name: 'Commit to main' }));
  expect(dialog.getByRole('button', { name: 'Commit' })).toBeDisabled();
  await user.type(dialog.getByLabelText('What did you change?'), 'New keys{Enter}');
  await user.click(await screen.findByRole('button', { name: 'Commit anyway' }));
  expect(await card.findByText('abc1234 New keys')).toBeInTheDocument();
  expect(card.getByText('1 to push')).toBeInTheDocument();
  await user.click(card.getByRole('button', { name: 'Push' }));
  await waitFor(() => expect(card.queryByText('1 to push')).not.toBeInTheDocument());
  expect(core.sent).toContainEqual(expect.objectContaining({ command: { name: 'git_commit', message: 'New keys' } }));
});

it('shows the repository in the status bar of the editor, and opens the card', async () => {
  const { core, user } = await start({ ...REPO, changed: 2, ahead: 1 });
  await user.click(within(screen.getByRole('navigation', { name: 'Rooms' })).getByRole('button', { name: /^Edit/ }));
  expect(screen.queryByRole('region', { name: 'GitHub' })).not.toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: /^Git, main: 2 changed files to commit, 1 to push\./ }));
  expect(await screen.findByRole('region', { name: 'GitHub' })).toBeInTheDocument();
  core.git = REPO;
  await user.click(screen.getByRole('button', { name: 'Refresh' }));
  expect(await screen.findByRole('button', { name: /^Git, main: all committed\./ })).toBeInTheDocument();
});

it('shows nothing in the status bar without a repository', async () => {
  await start(NO_REPO);
  expect(screen.queryByRole('button', { name: /^Git, / })).not.toBeInTheDocument();
});

it('warns before a pull, and Cancel pulls nothing', async () => {
  const { user, card } = await start({ ...REPO, behind: 1 });
  await user.click(card.getByRole('button', { name: 'Pull' }));
  expect(await screen.findByText(/opens again as duckyPad Pro/)).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Cancel' }));
  expect(await card.findByText('1 to pull')).toBeInTheDocument();
});

it('shows why Git cannot run and offers only Refresh', async () => {
  const { card } = await start({ ...NO_REPO, error: 'Git is not installed.' });
  expect(card.getByRole('alert')).toHaveTextContent('Git is not installed.');
  expect(card.getAllByRole('button').map((button) => button.textContent)).toEqual(['Refresh']);
});

it('offers Pull while Git cannot compare with the remote branch, and no Commit in a conflict', async () => {
  const { core, user, card } = await start({ ...REPO, upstream: null });
  expect(card.getByRole('button', { name: 'Pull' })).toBeEnabled();
  expect(card.getByRole('button', { name: 'Publish' })).toBeEnabled();
  core.git = { ...REPO, changed: 1, conflicts: true, branch: null };
  await user.click(card.getByRole('button', { name: 'Refresh' }));
  await waitFor(() => expect(card.getByRole('button', { name: 'Commit...' })).toBeDisabled());
  expect(card.getByRole('button', { name: 'Push' })).toBeDisabled();
});

it('shows the pulled header in an open header tab, so typing cannot bring the old one back', async () => {
  const { core, user } = await start({ ...REPO, behind: 1 });
  await user.click(within(screen.getByRole('navigation', { name: 'Rooms' })).getByRole('button', { name: /^Edit/ }));
  await user.click(await screen.findByRole('button', { name: /^User header:/ }));
  expect(await screen.findByRole('textbox', { name: 'User header' })).not.toHaveTextContent('REM pulled');
  await user.keyboard('{Control>}k{/Control}');
  const palette = within(await screen.findByRole('dialog', { name: 'Command palette' }));
  await user.type(palette.getByRole('combobox'), 'Git: Pull{Enter}');
  await user.click(await screen.findByRole('button', { name: 'Pull' }));
  await waitFor(() => expect(screen.queryByRole('textbox', { name: 'User header' })).not.toBeInTheDocument());
  await user.click(await screen.findByRole('button', { name: /^User header:/ }));
  expect(await screen.findByRole('textbox', { name: 'User header' })).toHaveTextContent('REM pulled');
  expect(core.sent.filter((sent) => sent.type === 'cmd' && sent.command.name === 'store_header').at(-1))
    .toMatchObject({ command: { text: 'REM pulled' } });
});
