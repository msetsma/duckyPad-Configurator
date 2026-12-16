import { act, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it, vi } from 'vitest';
import { App } from './App';
import { FakeCore } from './transport/fake';

async function openProfiles() {
  const core = new FakeCore();
  let holding = false;
  const messages: (() => void)[] = [];
  const listen = core.onMessage.bind(core);
  vi.spyOn(core, 'onMessage').mockImplementation((receive) => listen((message) => {
    if (holding) messages.push(() => receive(message));
    else receive(message);
  }));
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
  await vi.waitFor(() => expect(open).toBeEnabled());
  return {
    user,
    hold: () => { holding = true; },
    release: () => act(() => {
      holding = false;
      for (const deliver of messages.splice(0)) deliver();
    }),
  };
}

it('waits for the first encoder edit before reading either switch for the next edit', async () => {
  const { hold, release, user } = await openProfiles();
  // The profile settings open from the path row of a picked key.
  await user.click(screen.getByRole('button', { name: 'Key 1, Copy' }));
  await user.click(await within(screen.getByRole('region', { name: 'Editor' })).findByRole('button', { name: 'Shortcuts' }));
  const settings = within(await screen.findByRole('dialog', { name: 'Shortcuts: profile settings' }));
  const upper = settings.getByRole('checkbox', { name: /upper encoder/ });
  const lower = settings.getByRole('checkbox', { name: /lower encoder/ });
  hold();
  await user.click(upper);
  expect(lower).toHaveAttribute('aria-readonly', 'true');
  release();
  await user.click(within(await screen.findByRole('alertdialog')).getByRole('button', { name: 'OK' }));
  await vi.waitFor(() => expect(lower).not.toHaveAttribute('aria-readonly', 'true'));
  await user.click(lower);
  await vi.waitFor(() => expect(lower).toBeChecked());
  expect(upper).toBeChecked();
});
