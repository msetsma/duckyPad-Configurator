import { Button as UiButton } from '@ui-sdk/react/button';
import { Dialog, DialogBackdrop, DialogClose, DialogContent, DialogTitle } from '@ui-sdk/react/dialog';
import { Input } from '@ui-sdk/react/input';
import { Menu, MenuContent, MenuItem, MenuSeparator, MenuTrigger, type MenuController } from '@ui-sdk/react/menu';
import { useState } from 'react';
import { Button } from './Button';
import type { Command, Reply, State } from './generated/core-protocol';
import { ProfileMoveDialog } from './ProfileMoveDialog';
import { profileNamePreview } from './profileName';
import { EXPORT_LOCATION, importProfile } from './profileTransfer';

type NameCommand = Extract<Command, { new_name: string }>['name'];
const nameActions = {
  new_profile: 'New profile',
  duplicate_profile: 'Duplicate profile',
  rename_profile: 'Rename profile',
} satisfies Record<NameCommand, string>;

type ActionDialog = NameCommand | 'place';

export interface ProfileActionsProps {
  state: State;
  /** The page waits for a command's reply. */
  disabled: boolean;
  send: (command: Command) => Promise<Reply | null>;
  /** The profile menu: the Profile actions button opens it, and so does the profile list's context menu. */
  menu: MenuController;
  chooseFolder: (title: string) => Promise<string | null>;
  /** The core's newest state; after a reply it holds the state that reply caused (client rule 4). */
  latest: () => State | null;
}

/** New profile and the profile menu. Every entry but New, Import and Export acts on the selected profile. */
export function ProfileActions({ state, disabled, send, menu, chooseFolder, latest }: ProfileActionsProps) {
  const selected = state.selected_profile;
  // A dialog belongs to the profile it opened for: another selection, a rename or a load closes it.
  const scope = JSON.stringify([state.root_path, selected, state.profile?.name]);
  const [open, setOpen] = useState<{ dialog: ActionDialog; scope: string } | null>(null);
  const dialog = open?.scope === scope ? open.dialog : null;
  const [draft, setDraft] = useState('');
  const close = () => setOpen(null);
  const full = state.profile_names.length >= state.max_profiles;
  const last = state.profile_names.length - 1;
  const begin = (next: ActionDialog) => {
    setDraft(next === 'rename_profile' || next === 'duplicate_profile' ? state.profile?.name ?? '' : '');
    setOpen({ dialog: next, scope });
  };

  async function exportSelected(row: number): Promise<void> {
    const folder = await chooseFolder(EXPORT_LOCATION);
    if (folder) await send({ name: 'export_profiles', profiles: [row], folder });
  }

  return (
    <>
      <UiButton render={<Button tier="quiet" icon="plus" />} focusableWhenDisabled={disabled} disabled={disabled || full}
        onClick={() => begin('new_profile')}>New profile</UiButton>
      <Menu controller={menu}>
        <MenuTrigger render={<Button />} focusableWhenDisabled={disabled} disabled={disabled || selected === null}>Profile actions</MenuTrigger>
        <MenuContent className="profile-menu">
          <MenuItem disabled={full} onSelect={() => begin('new_profile')}>New profile</MenuItem>
          <MenuItem disabled={full || selected === null} onSelect={() => begin('duplicate_profile')}>Duplicate</MenuItem>
          <MenuItem disabled={selected === null} onSelect={() => begin('rename_profile')}>Rename</MenuItem>
          <MenuSeparator className="menu-separator" />
          <MenuItem disabled={selected === null || selected === 0} onSelect={() => void send({ name: 'move_profile', direction: 'up' })}>
            Move up<kbd aria-hidden="true">Alt+↑</kbd></MenuItem>
          <MenuItem disabled={selected === null || selected === last} onSelect={() => void send({ name: 'move_profile', direction: 'down' })}>
            Move down<kbd aria-hidden="true">Alt+↓</kbd></MenuItem>
          <MenuItem disabled={selected === null || last < 1} onSelect={() => begin('place')}>Move to position...</MenuItem>
          <MenuSeparator className="menu-separator" />
          <MenuItem onSelect={() => void importProfile(state, send, latest)}>Import profile...</MenuItem>
          <MenuItem disabled={selected === null} onSelect={() => { if (selected !== null) void exportSelected(selected); }}>
            Export profile...</MenuItem>
          <MenuSeparator className="menu-separator" />
          <MenuItem disabled={selected === null} onSelect={() => void send({ name: 'remove_profile' })}>Remove</MenuItem>
        </MenuContent>
      </Menu>
      {dialog === 'place' && selected !== null && (
        <ProfileMoveDialog names={state.profile_names} selected={selected} send={send} onClose={close} />
      )}
      {dialog && dialog !== 'place' && (
        <NameDialog command={dialog} state={state} draft={draft} onDraft={setDraft} onClose={close}
          onDone={() => { void send({ name: dialog, new_name: draft }); close(); }} />
      )}
    </>
  );
}

interface NameDialogProps {
  command: NameCommand;
  state: State;
  draft: string;
  onDraft: (text: string) => void;
  onClose: () => void;
  onDone: () => void;
}

function NameDialog({ command, state, draft, onDraft, onClose, onDone }: NameDialogProps) {
  const { name, clash } = profileNamePreview(draft, state.profile_names, command === 'rename_profile' ? state.selected_profile : null);
  const valid = !!name && clash < 0;
  return (
    <Dialog open onOpenChange={(next) => { if (!next) onClose(); }}>
      <DialogBackdrop className="question-backdrop" />
      <DialogContent className="question">
        <DialogTitle>{nameActions[command]}</DialogTitle>
        <form onSubmit={(event) => {
          event.preventDefault();
          if (valid) onDone();
        }}>
          <label className="profile-name">
            {command === 'new_profile' ? 'New profile name?' : 'New name?'}
            <Input name="name" value={draft} onValueChange={onDraft} aria-describedby="profile-name-preview"
              onFocus={(event) => event.target.select()} />
          </label>
          <p id="profile-name-preview" aria-live="polite">
            {name ? <>Will be saved as <b>{name}</b> ({name.length}/15 bytes).</> : 'Enter a printable name.'}
            {name && clash >= 0 && <> This name is taken by profile {clash + 1} ({state.profile_names[clash]}).</>}
          </p>
          <div className="question-actions">
            <DialogClose render={<Button />}>Cancel</DialogClose>
            <Button type="submit" tier="primary" disabled={!valid}>{nameActions[command]}</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
