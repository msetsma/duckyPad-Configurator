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

it('keeps the previous profile read-only while another selection is pending', async () => {
  const { hold, release, user } = await openProfiles();
  hold();
  await user.click(screen.getByRole('tab', { name: 'Media' }));
  const dim = screen.getByRole('checkbox', { name: 'Dim unused keys' });
  expect(screen.getByRole('heading', { name: 'Shortcuts' })).toBeVisible();
  expect(dim).toHaveAttribute('aria-readonly', 'true');
  await user.click(dim);
  release();
  await screen.findByRole('heading', { name: 'Media' });
  expect(screen.getByRole('checkbox', { name: 'Dim unused keys' })).toBeChecked();
  expect(screen.queryByText('Unsaved', { exact: true })).toBeNull();
});

it('waits for the first encoder edit before reading either switch for the next edit', async () => {
  const { hold, release, user } = await openProfiles();
  const upper = screen.getByRole('checkbox', { name: /upper encoder/ });
  const lower = screen.getByRole('checkbox', { name: /lower encoder/ });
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
