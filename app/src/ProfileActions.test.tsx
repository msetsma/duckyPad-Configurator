import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it, vi } from 'vitest';
import type { ProfileView, State } from './generated/core-protocol';
import { ProfileActions } from './ProfileActions';

const PROFILE: ProfileView = {
  name: 'P1', bg_color: '#355486', kd_color: null, dim_unused: true, landscape: false,
  upper_halfstep: false, lower_halfstep: false, keys: [],
};

function stateWith(count: number, max_profiles: number): State {
  return {
    type: 'state', version: 1, operation: null, unsaved: false, target_unknown: false, root_path: '/p',
    device_model: max_profiles === 31 ? 'dp20' : 'pro', connection: 'local_dir',
    profile_names: Array.from({ length: count }, (_, i) => `P${i + 1}`), editable: true, max_profiles,
    selected_profile: 0, profile: PROFILE, expansion_page: 0, visible_slots: [], key_name_limit: 'portrait',
    selected_key: null, tab: 'press', key_editor: null, key_undo: null,
    fw_update: { text: 'Firmware: Unknown', update_available: false },
    connect_hint: null,
    backups_dir: '',
    user_header: '', header_check: null, app_update: null, stdlib_fetch: null, settings: { backup_keep: 20, ui_scale: 1 },
  };
}

// P7: New and Duplicate are off at the target's profile limit (63 on a Pro, B106; 31 on a 2020, B103).
it.each([[63, 'a Pro'], [31, 'a 2020']])('turns New and Duplicate off at %i profiles on %s', async (max) => {
  const user = userEvent.setup();
  const send = vi.fn();
  const { rerender } = render(<ProfileActions state={stateWith(max - 1, max)} disabled={false} send={send} />);
  expect(screen.getByRole('button', { name: 'New profile' })).toBeEnabled();
  await user.click(screen.getByRole('button', { name: 'Profile actions' }));
  expect(await screen.findByRole('menuitem', { name: 'Duplicate' })).not.toHaveAttribute('aria-disabled');
  await user.keyboard('{Escape}');

  rerender(<ProfileActions state={stateWith(max, max)} disabled={false} send={send} />);
  expect(screen.getByRole('button', { name: 'New profile' })).toBeDisabled();
  await user.click(screen.getByRole('button', { name: 'Profile actions' }));
  expect(await screen.findByRole('menuitem', { name: 'Duplicate' })).toHaveAttribute('aria-disabled', 'true');
  expect(screen.getByRole('menuitem', { name: 'Rename' })).not.toHaveAttribute('aria-disabled');
  expect(send).not.toHaveBeenCalled();
});
