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
  for (const text of [/made from/, /use this folder/]) {
    await screen.findByText(text);
    await user.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Yes' }));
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
  expect(screen.getByRole('group', { name: 'Key settings' })).toHaveTextContent('Key 1 settings');

  await user.click(tab('Script'));
  expect(await screen.findByRole('textbox', { name: 'On Press script' })).toBeInTheDocument();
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
