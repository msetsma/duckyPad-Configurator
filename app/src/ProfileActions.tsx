import { Button as UiButton } from '@ui-sdk/react/button';
import { Dialog, DialogBackdrop, DialogClose, DialogContent, DialogTitle } from '@ui-sdk/react/dialog';
import { Input } from '@ui-sdk/react/input';
import { Menu, MenuContent, MenuItem, MenuSeparator, MenuTrigger, type MenuController } from '@ui-sdk/react/menu';
import { useState } from 'react';
import { Button } from './Button';
import type { PageCommand, ProfileCommands, ProfileDialog } from './commands';
import type { Command, Reply, State } from './generated/core-protocol';
import { selectedProfileTab } from './pageDialog';
import { ProfileMoveDialog } from './ProfileMoveDialog';
import { profileNamePreview } from './profileName';
import { EXPORT_LOCATION, importProfile } from './profileTransfer';

type NameCommand = Extract<Command, { new_name: string }>['name'];
const nameActions = {
  new_profile: 'New profile',
  duplicate_profile: 'Duplicate profile',
  rename_profile: 'Rename profile',
} satisfies Record<NameCommand, string>;

/**
 * The open profile dialog. The frame holds it, so the command palette opens it too, and `OpenProfileDialog` draws it apart
 * from the profile commands: a core question or an operation hides those, but the dialog and its typed text stay (B210).
 */
export function useProfileDialog(state: State | null) {
  // A dialog belongs to the profile it opened for: another selection, a rename or a load closes it.
  const scope = JSON.stringify([state?.root_path, state?.selected_profile, state?.profile?.name]);
  const [open, setOpen] = useState<{ dialog: ProfileDialog; scope: string } | null>(null);
  return {
    dialog: open?.scope === scope ? open.dialog : null,
    open: (dialog: ProfileDialog) => setOpen({ dialog, scope }),
    close: () => setOpen(null),
  };
}

export type ProfileDialogs = ReturnType<typeof useProfileDialog>;

export interface ProfileActionsProps {
  state: State;
  /** The page waits for a command's reply. */
  disabled: boolean;
  send: (command: Command) => Promise<Reply | null>;
  /** The New profile button and the menu's profile commands (`commands.ts`). */
  commands: ProfileCommands;
  /** The profile menu: the Profile actions button opens it, and so does the profile list's context menu. */
  menu: MenuController;
  chooseFolder: (title: string) => Promise<string | null>;
  /** The core's newest state; after a reply it holds the state that reply caused (client rule 4). */
  latest: () => State | null;
}

function ProfileMenuItem({ command }: { command: PageCommand }) {
  return (
    <MenuItem disabled={command.disabled} onSelect={command.run}>
      {command.menuLabel ?? command.label}{command.keys && <kbd aria-hidden="true">{command.keys}</kbd>}
    </MenuItem>
  );
}

/** New profile and the profile menu. Every entry but New, Import and Export acts on the selected profile. */
export function ProfileActions({ state, disabled, send, commands, menu, chooseFolder, latest }: ProfileActionsProps) {
  const selected = state.selected_profile;

  async function exportSelected(row: number): Promise<void> {
    const folder = await chooseFolder(EXPORT_LOCATION);
    if (folder) await send({ name: 'export_profiles', profiles: [row], folder });
  }

  return (
    <>
      {/* Owner round 2, items 29 and 48: the selected profile's colours and dimming, behind a gear of their own. */}
      <UiButton render={<Button tier="quiet" icon="settings" className="icon-only" />} focusableWhenDisabled={disabled}
        aria-label="Profile settings" title="Profile settings: background, key-down color, dimming"
        disabled={commands.profile_settings.disabled} onClick={commands.profile_settings.run} />
      <UiButton render={<Button tier="quiet" icon="plus" className="icon-only" />} focusableWhenDisabled={disabled}
        aria-label="New profile" title="New profile" disabled={commands.new_profile.disabled} onClick={commands.new_profile.run} />
      <Menu controller={menu}>
        <MenuTrigger render={<Button tier="quiet" icon="more" className="icon-only" />} focusableWhenDisabled={disabled}
          aria-label="Profile actions" title="Profile actions" disabled={disabled || selected === null} />
        <MenuContent className="profile-menu">
          <ProfileMenuItem command={commands.new_profile} />
          <ProfileMenuItem command={commands.duplicate_profile} />
          <ProfileMenuItem command={commands.rename_profile} />
          <ProfileMenuItem command={commands.profile_settings} />
          <MenuSeparator className="menu-separator" />
          <ProfileMenuItem command={commands.move_up} />
          <ProfileMenuItem command={commands.move_down} />
          <ProfileMenuItem command={commands.move_profile_to} />
          <MenuSeparator className="menu-separator" />
          <MenuItem onSelect={() => void importProfile(state, send, latest)}>Import profile...</MenuItem>
          <MenuItem disabled={selected === null} onSelect={() => { if (selected !== null) void exportSelected(selected); }}>
            Export profile...</MenuItem>
          <MenuSeparator className="menu-separator" />
          <ProfileMenuItem command={commands.remove_profile} />
        </MenuContent>
      </Menu>
    </>
  );
}

interface OpenProfileDialogProps {
  state: State;
  dialogs: ProfileDialogs;
  send: (command: Command) => Promise<Reply | null>;
  /** A command or question is running: the dialog stays, with its text, but cannot submit until it ends. */
  locked: boolean;
}

/** The profile dialog that is open, if any. */
export function OpenProfileDialog({ state, dialogs: { dialog, close }, send, locked }: OpenProfileDialogProps) {
  const selected = state.selected_profile;
  if (dialog === 'move_profile_to') {
    return selected !== null && <ProfileMoveDialog names={state.profile_names} selected={selected} send={send} onClose={close} locked={locked} />;
  }
  return dialog && (
    <NameDialog key={dialog} command={dialog} state={state} onClose={close} locked={locked}
      onDone={(name) => { void send({ name: dialog, new_name: name }); close(); }} />
  );
}

interface NameDialogProps {
  command: NameCommand;
  state: State;
  onClose: () => void;
  onDone: (name: string) => void;
  locked: boolean;
}

function NameDialog({ command, state, onClose, onDone, locked }: NameDialogProps) {
  const [draft, setDraft] = useState(command === 'new_profile' ? '' : state.profile?.name ?? '');
  const { name, clash } = profileNamePreview(draft, state.profile_names, command === 'rename_profile' ? state.selected_profile : null);
  const valid = !!name && clash < 0;
  return (
    <Dialog open onOpenChange={(next) => { if (!next) onClose(); }}>
      <DialogBackdrop className="question-backdrop" />
      <DialogContent className="question" finalFocus={selectedProfileTab}>
        <DialogTitle>{nameActions[command]}</DialogTitle>
        <form onSubmit={(event) => {
          event.preventDefault();
          if (valid && !locked) onDone(draft);
        }}>
          <label className="profile-name">
            {command === 'new_profile' ? 'New profile name?' : 'New name?'}
            <Input name="name" value={draft} onValueChange={setDraft} aria-describedby="profile-name-preview"
              onFocus={(event) => event.target.select()} />
          </label>
          <p id="profile-name-preview" aria-live="polite">
            {name ? <>Will be saved as <b>{name}</b> ({name.length}/15 bytes).</> : 'Enter a printable name.'}
            {name && clash >= 0 && <> This name is taken by profile {clash + 1} ({state.profile_names[clash]}).</>}
          </p>
          <div className="question-actions">
            <DialogClose render={<Button />}>Cancel</DialogClose>
            <Button type="submit" tier="primary" disabled={!valid || locked}>{nameActions[command]}</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
