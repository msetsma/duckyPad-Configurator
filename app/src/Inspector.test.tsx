import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it } from 'vitest';
import { App } from './App';
import { FakeCore } from './transport/fake';

async function openFolder() {
  const user = userEvent.setup();
  render(<App transport={new FakeCore()} />);
  const open = await screen.findByRole('button', { name: 'Open folder' });
  await waitFor(() => expect(open).toBeEnabled());
  await user.click(open);
  for (const [text, name] of [[/made from/, 'Open as Pro'], [/use this backup on/, 'Use on Pro']] as const) {
    await screen.findByText(text);
    await user.click(within(screen.getByRole('alertdialog')).getByRole('button', { name }));
  }
  await screen.findByRole('heading', { name: 'Shortcuts' });
  return user;
}

const tab = (name: string) => within(screen.getByRole('tablist', { name: 'Inspector' })).getByRole('tab', { name });
const shown = () => within(screen.getByRole('tablist', { name: 'Inspector' })).getByRole('tab', { selected: true });

it('follows the selection: Profile with no key, Key for a picked key, and the Script tab stays open', async () => {
  const user = await openFolder();
  expect(shown()).toHaveTextContent('Profile');
  expect(screen.getByRole('group', { name: 'Profile settings' })).toBeVisible();

  await user.click(screen.getByRole('button', { name: 'Key 1, Copy' }));
  await waitFor(() => expect(shown()).toHaveTextContent('Key'));
  expect(screen.getByRole('heading', { name: 'Key 1' })).toBeVisible();
  // One panel holds the key's name, colour, options and its scripts (UA-5).
  expect(screen.getByRole('textbox', { name: 'Key name' })).toBeVisible();
  expect(screen.getByRole('button', { name: 'Key color' })).toBeVisible();
  const press = screen.getByRole('textbox', { name: 'On Press script' });

  // The Script tab is the same panel with the name and colour folded away: the script box stays the same.
  await user.click(tab('Script'));
  expect(screen.getByRole('textbox', { name: 'On Press script' })).toBe(press);
  expect(screen.queryByRole('textbox', { name: 'Key name' })).toBeNull();
  expect(screen.getByRole('checkbox', { name: 'Press any key to abort' })).toBeVisible();
  await user.click(screen.getByRole('button', { name: 'Key 2, empty' }));
  await waitFor(() => expect(screen.getByRole('button', { name: 'Key 2, empty' })).toHaveAttribute('aria-pressed', 'true'));
  expect(shown()).toHaveTextContent('Script');
  expect(screen.getByText('This slot holds no key. Name it on the Key tab first.')).toBeInTheDocument();

  // Dim unused keys clears the selection in the core: the inspector goes back to the profile.
  await user.click(tab('Profile'));
  await user.click(screen.getByRole('button', { name: 'Key 1, Copy' }));
  await waitFor(() => expect(shown()).toHaveTextContent('Key'));
  await user.click(tab('Profile'));
  await user.click(screen.getByRole('checkbox', { name: 'Dim unused keys' }));
  await waitFor(() => expect(screen.getByRole('button', { name: 'Key 1, Copy' })).toHaveAttribute('aria-pressed', 'false'));
  expect(shown()).toHaveTextContent('Profile');
  await user.click(tab('Key'));
  expect(screen.getByText('Select a key on the pad to edit it.')).toBeInTheDocument();
});

it('shows a knob action with its own fields', async () => {
  const user = await openFolder();
  await user.click(screen.getByRole('button', { name: /^Encoder 1 turn left/ }));
  await waitFor(() => expect(screen.getByRole('heading', { name: 'Upper knob, turn left' })).toBeVisible());
  expect(screen.getByRole('checkbox', { name: 'Increase upper encoder sensitivity' })).toBeVisible();
  expect(screen.queryByRole('button', { name: 'Key color' })).toBeNull();
  expect(screen.queryByRole('textbox', { name: 'Key name line 2' })).toBeNull();
});
