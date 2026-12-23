import { createMenuController } from '@ui-sdk/react/menu';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it, vi } from 'vitest';
import type { Command, ProfileView, Reply, State } from './generated/core-protocol';
import { profileCommands } from './commands';
import { OpenProfileDialog, ProfileActions, useProfileDialog, type ProfileActionsProps } from './ProfileActions';

const PROFILE: ProfileView = {
  name: 'P1', bg_color: '#355486', kd_color: null, dim_unused: true, landscape: false,
  upper_halfstep: false, lower_halfstep: false, keys: [],
};

function stateWith(count: number, max_profiles: number): State {
  const names = Array.from({ length: count }, (_, i) => `P${i + 1}`);
  return {
    type: 'state', version: 1, operation: null, unsaved: false, target_unknown: false, root_path: '/p', loads: 1,
    device_model: max_profiles === 31 ? 'dp20' : 'pro', connection: 'local_dir',
    profile_names: names, profile_summaries: names.map(() => ({ bg_color: '#355486', keys: 0, problems: 0 })),
    editable: true, max_profiles,
    selected_profile: 0, profile: PROFILE, expansion_page: 0, visible_slots: [], key_name_limit: 'portrait',
    selected_key: null, tab: 'press', key_editor: null, history: { undo: null, redo: null }, clipboard: null, snippets: [],
    fw_update: { text: 'Firmware: Unknown', update_available: false },
    connect_hint: null,
    backups_dir: '',
    user_header: '', header_check: null, app_update: null, stdlib_fetch: null, settings: { backup_keep: 20, ui_scale: 1, save_preview: true, deploy_preview: true, library_root: '' },
    git: null, pad_copy: null, pad_connected: false, deploy_line: null, marks: { profiles: [], removed: 0, header: false, count: 0 }, pad_copies: [],
  };
}

type Send = (command: Command) => Promise<Reply | null>;

/** The actions as the frame wires them: the registry's profile commands open the dialog the frame holds. */
function Harness({ state, locked = false, ...props }: Omit<ProfileActionsProps, 'commands'> & { locked?: boolean }) {
  const dialogs = useProfileDialog(state);
  const commands = profileCommands({ state, locked: false, asking: false, send: props.send, openProfileDialog: dialogs.open, openDialog: () => {} });
  return (
    <>
      <ProfileActions state={state} commands={commands} {...props} />
      <OpenProfileDialog state={state} dialogs={dialogs} send={props.send} locked={locked} />
    </>
  );
}

function setup(state: State, folder: string | null = '/out') {
  const send = vi.fn<Send>(async () => ({ type: 'reply', id: 1, ok: true, error: null }));
  const chooseFolder = vi.fn(async () => folder);
  const props = { disabled: false, send, menu: createMenuController(), chooseFolder, latest: () => state };
  const view = render(<Harness state={state} {...props} />);
  return {
    send, chooseFolder,
    rerender: (next: State, locked = false) => view.rerender(<Harness state={next} locked={locked} {...props} />),
  };
}

// An open profile dialog keeps its text while a command or question runs (B210), but cannot submit then:
// a submit while the app is locked would be dropped without a word.
it('keeps an open Rename dialog but turns its submit off while the app is locked', async () => {
  const user = userEvent.setup();
  const state = stateWith(2, 63);
  const { send, rerender } = setup(state);
  await user.click(screen.getByRole('button', { name: 'Profile actions' }));
  await user.click(await screen.findByRole('menuitem', { name: 'Rename' }));
  const input = await screen.findByRole('textbox');
  await user.clear(input);
  await user.type(input, 'Foo');

  rerender(state, true);
  const submit = screen.getByRole('button', { name: 'Rename profile' });
  expect(submit).toBeDisabled();
  await user.type(input, '{Enter}');
  expect(send).not.toHaveBeenCalled();

  rerender(state, false);
  expect(screen.getByRole('textbox')).toHaveValue('Foo');
  await user.click(screen.getByRole('button', { name: 'Rename profile' }));
  expect(send).toHaveBeenCalledWith({ name: 'rename_profile', new_name: 'Foo' });
});

// P7: New and Duplicate are off at the target's profile limit (63 on a Pro, B106; 31 on a 2020, B103).
it.each([[63, 'a Pro'], [31, 'a 2020']])('turns New and Duplicate off at %i profiles on %s', async (max) => {
  const user = userEvent.setup();
  const { send, rerender } = setup(stateWith(max - 1, max));
  expect(screen.getByRole('button', { name: 'New profile' })).toBeEnabled();
  await user.click(screen.getByRole('button', { name: 'Profile actions' }));
  expect(await screen.findByRole('menuitem', { name: 'Duplicate' })).not.toHaveAttribute('aria-disabled');
  await user.keyboard('{Escape}');

  rerender(stateWith(max, max));
  expect(screen.getByRole('button', { name: 'New profile' })).toBeDisabled();
  await user.click(screen.getByRole('button', { name: 'Profile actions' }));
  expect(await screen.findByRole('menuitem', { name: 'Duplicate' })).toHaveAttribute('aria-disabled', 'true');
  expect(screen.getByRole('menuitem', { name: 'New profile' })).toHaveAttribute('aria-disabled', 'true');
  expect(screen.getByRole('menuitem', { name: 'Rename' })).not.toHaveAttribute('aria-disabled');
  expect(send).not.toHaveBeenCalled();
});

it('exports the selected profile to a chosen folder, and nothing when the folder is cancelled', async () => {
  const user = userEvent.setup();
  const { send, chooseFolder, rerender } = setup({ ...stateWith(3, 63), selected_profile: 2 });
  await user.click(screen.getByRole('button', { name: 'Profile actions' }));
  await user.click(await screen.findByRole('menuitem', { name: 'Export profile...' }));
  await vi.waitFor(() => expect(send).toHaveBeenCalledWith({ name: 'export_profiles', profiles: [2], folder: '/out' }));
  expect(chooseFolder).toHaveBeenCalledWith('Export Location');

  chooseFolder.mockResolvedValueOnce(null);
  rerender({ ...stateWith(3, 63), selected_profile: 1 });
  await user.click(screen.getByRole('button', { name: 'Profile actions' }));
  await user.click(await screen.findByRole('menuitem', { name: 'Export profile...' }));
  await vi.waitFor(() => expect(chooseFolder).toHaveBeenCalledTimes(2));
  expect(send).toHaveBeenCalledTimes(1);
});

it('names its moves after the vertical list', async () => {
  const user = userEvent.setup();
  setup({ ...stateWith(3, 63), selected_profile: 1 });
  await user.click(screen.getByRole('button', { name: 'Profile actions' }));
  expect(await screen.findByRole('menuitem', { name: 'Move up' })).toHaveTextContent('Alt+↑');
  expect(screen.getByRole('menuitem', { name: 'Move down' })).toHaveTextContent('Alt+↓');
  expect(screen.getByRole('menuitem', { name: 'Import profile...' })).not.toHaveAttribute('aria-disabled');
});
