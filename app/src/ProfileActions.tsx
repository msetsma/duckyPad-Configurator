import { Button as UiButton } from '@ui-sdk/react/button';
import { Dialog, DialogBackdrop, DialogClose, DialogContent, DialogTitle } from '@ui-sdk/react/dialog';
import { Input } from '@ui-sdk/react/input';
import { Menu, MenuContent, MenuItem, MenuTrigger } from '@ui-sdk/react/menu';
import { useState } from 'react';
import { Button } from './Button';
import type { Command, State } from './generated/core-protocol';
import { ProfileMoveDialog } from './ProfileMoveDialog';
import { profileNamePreview } from './profileName';

type NameCommand = Extract<Command, { new_name: string }>['name'];
const nameActions = {
  new_profile: 'New profile',
  duplicate_profile: 'Duplicate profile',
  rename_profile: 'Rename profile',
} satisfies Record<NameCommand, string>;

export function ProfileActions({ state, disabled, send }: { state: State; disabled: boolean; send: (command: Command) => void }) {
  const [naming, setNaming] = useState<NameCommand | null>(null);
  const [draft, setDraft] = useState('');
  const [placing, setPlacing] = useState(false);
  const selected = state.selected_profile;
  const full = state.profile_names.length >= state.max_profiles;
  const begin = (next: NameCommand) => {
    setDraft(next === 'new_profile' ? '' : state.profile?.name ?? '');
    setNaming(next);
  };
  const { name, clash } = profileNamePreview(draft, state.profile_names, naming === 'rename_profile' ? selected : null);
  const valid = !!name && clash < 0;
  return (
    <>
      <UiButton render={<Button tier="quiet" icon="plus" />} focusableWhenDisabled={disabled} disabled={disabled || full}
        onClick={() => begin('new_profile')}>New profile</UiButton>
      <Menu>
        <MenuTrigger render={<Button />} focusableWhenDisabled={disabled} disabled={disabled || selected === null}>Profile actions</MenuTrigger>
        <MenuContent className="profile-menu">
          <MenuItem disabled={full} onSelect={() => begin('duplicate_profile')}>Duplicate</MenuItem>
          <MenuItem onSelect={() => begin('rename_profile')}>Rename</MenuItem>
          <MenuItem disabled={selected === 0} onSelect={() => send({ name: 'move_profile', direction: 'up' })}>
            Move up<kbd aria-hidden="true">Alt+←</kbd></MenuItem>
          <MenuItem disabled={selected === state.profile_names.length - 1} onSelect={() => send({ name: 'move_profile', direction: 'down' })}>
            Move down<kbd aria-hidden="true">Alt+→</kbd></MenuItem>
          <MenuItem disabled={state.profile_names.length < 2} onSelect={() => setPlacing(true)}>Move to position...</MenuItem>
          <MenuItem onSelect={() => send({ name: 'remove_profile' })}>Remove</MenuItem>
        </MenuContent>
      </Menu>
      {placing && selected !== null && (
        <ProfileMoveDialog names={state.profile_names} selected={selected} send={send} onClose={() => setPlacing(false)} />
      )}
      {naming && (
        <Dialog open onOpenChange={(open) => { if (!open) setNaming(null); }}>
          <DialogBackdrop className="question-backdrop" />
          <DialogContent className="question">
            <DialogTitle>{nameActions[naming]}</DialogTitle>
            <form onSubmit={(event) => {
              event.preventDefault();
              if (!valid) return;
              send({ name: naming, new_name: draft });
              setNaming(null);
            }}>
              <label className="profile-name">
                {naming === 'new_profile' ? 'New profile name?' : 'New name?'}
                <Input name="name" value={draft} onValueChange={setDraft} aria-describedby="profile-name-preview"
                  onFocus={(event) => event.target.select()} />
              </label>
              <p id="profile-name-preview" aria-live="polite">
                {name ? <>Will be saved as <b>{name}</b> ({name.length}/15 bytes).</> : 'Enter a printable name.'}
                {name && clash >= 0 && <> This name is taken by profile {clash + 1} ({state.profile_names[clash]}).</>}
              </p>
              <div className="question-actions">
                <DialogClose render={<Button />}>Cancel</DialogClose>
                <Button type="submit" tier="primary" disabled={!valid}>{nameActions[naming]}</Button>
              </div>
            </form>
          </DialogContent>
        </Dialog>
      )}
    </>
  );
}
