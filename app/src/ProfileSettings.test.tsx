import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it, vi } from 'vitest';
import type { ProfileView } from './generated/core-protocol';
import { ProfileSettings } from './ProfileSettings';
import { FakeProfileSettings } from './transport/fake-profile-settings';

const profile: ProfileView = {
  name: 'Music', bg_color: '#234567', kd_color: null, dim_unused: true,
  upper_halfstep: true, lower_halfstep: false, landscape: false, keys: [],
};

it('shows the selected profile settings and sends edits from its current snapshot', async () => {
  const user = userEvent.setup();
  const send = vi.fn();
  const { rerender } = render(<ProfileSettings profile={profile} model="pro" disabled={false} send={send} />);
  expect(screen.getByRole('button', { name: 'Activation color' })).toBeDisabled();
  await user.click(screen.getByRole('checkbox', { name: 'Custom key-down color' }));
  expect(send).toHaveBeenLastCalledWith({ name: 'set_keydown_color_enabled', enabled: true });
  await user.click(screen.getByRole('checkbox', { name: 'Dim unused keys' }));
  expect(send).toHaveBeenLastCalledWith({ name: 'set_dim_unused', value: false });
  // Owner round 2, item 33: the knob sensitivity is on the knob cards, not here.
  expect(screen.queryByRole('checkbox', { name: /encoder/ })).toBeNull();
  expect(screen.getByText(/Knob sensitivity is on each knob's card/)).toBeVisible();
  rerender(<ProfileSettings profile={{ ...profile, kd_color: '#fafafa' }} model="dp20" disabled={false} send={send} />);
  expect(screen.queryByRole('checkbox', { name: /encoder/ })).toBeNull();
  expect(screen.getByRole('button', { name: 'Activation color' })).toBeEnabled();
});

it('applies a chosen color and discards a cancelled color edit', async () => {
  const user = userEvent.setup();
  const send = vi.fn();
  render(<ProfileSettings profile={{ ...profile, kd_color: '#abcdef' }} model="pro" disabled={false} send={send} />);
  await user.click(screen.getByRole('button', { name: 'Background color' }));
  const dialog = within(await screen.findByRole('dialog', { name: 'Background color for Music profile' }));
  const hex = dialog.getByRole('textbox', { name: 'Hex color' });
  await user.clear(hex);
  await user.type(hex, '#123456');
  await user.click(dialog.getByRole('button', { name: 'Apply' }));
  expect(send).toHaveBeenCalledWith({ name: 'set_profile_color', color: '#123456' });
  await user.click(screen.getByRole('button', { name: 'Activation color' }));
  const activation = within(await screen.findByRole('dialog', { name: 'Activation color for Music profile' }));
  await user.clear(activation.getByRole('textbox', { name: 'Hex color' }));
  await user.type(activation.getByRole('textbox', { name: 'Hex color' }), '#000000');
  await user.click(activation.getByRole('button', { name: 'Cancel' }));
  expect(send).toHaveBeenCalledTimes(1);
});

it('offers the colours the profile already uses as swatches (owner issue 12)', async () => {
  const user = userEvent.setup();
  const send = vi.fn();
  const used = { ...profile, kd_color: '#abcdef' };
  render(<ProfileSettings profile={used} model="pro" disabled={false} send={send} />);
  await user.click(screen.getByRole('button', { name: 'Background color' }));
  const dialog = within(await screen.findByRole('dialog', { name: 'Background color for Music profile' }));
  const swatches = within(dialog.getByRole('group', { name: 'Colors in this profile' })).getAllByRole('button');
  expect(swatches.map((swatch) => swatch.getAttribute('aria-label'))).toEqual(['Use #234567', 'Use #ABCDEF']);
  expect(swatches[0]).toHaveAttribute('aria-pressed', 'true');
  await user.click(dialog.getByRole('button', { name: 'Use #ABCDEF' }));
  expect(dialog.getByRole('button', { name: 'Use #ABCDEF' })).toHaveAttribute('aria-pressed', 'true');
  await user.click(dialog.getByRole('button', { name: 'Apply' }));
  expect(send).toHaveBeenCalledWith({ name: 'set_profile_color', color: '#abcdef' });
});

it('keeps the last background color across profiles and asks nothing for the encoder boxes', () => {
  const fake = new FakeProfileSettings();
  const bg = fake.edit(profile, { name: 'set_profile_color', color: '#abcd12' });
  expect(bg.bg_color).toBe('#abcd12');
  const on = fake.edit(profile, { name: 'set_keydown_color_enabled', enabled: true });
  expect(on.kd_color).toBe('#abcd12');
  const changed = fake.edit(on, { name: 'set_keydown_color', color: '#0000ff' });
  expect(changed.kd_color).toBe('#0000ff');
  const off = fake.edit(changed, { name: 'set_keydown_color_enabled', enabled: false });
  expect(off.kd_color).toBeNull();
  expect(fake.edit(off, { name: 'set_keydown_color_enabled', enabled: true }).kd_color).toBe('#abcd12');
  expect(fake.edit(profile, { name: 'set_halfstep', upper: false, lower: true })).toMatchObject({ upper_halfstep: false, lower_halfstep: true });
});

it('closes the color picker when an operation locks editing', async () => {
  const send = vi.fn();
  const { rerender } = render(<ProfileSettings profile={profile} model="pro" disabled={false} send={send} />);
  await userEvent.setup().click(screen.getByRole('button', { name: 'Background color' }));
  expect(await screen.findByRole('dialog')).toBeVisible();
  rerender(<ProfileSettings profile={profile} model="pro" disabled send={send} />);
  expect(screen.queryByRole('dialog')).toBeNull();
  expect(screen.getByRole('button', { name: 'Background color' })).toBeDisabled();
  expect(send).not.toHaveBeenCalled();
});
