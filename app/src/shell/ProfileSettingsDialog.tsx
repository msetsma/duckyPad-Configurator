// F24 J17: the shown profile's settings in a dialog, opened from the path row's profile step, the profile actions
// menu and the command palette ("Profile settings..."), so they stay reachable with no key selected.
import { Dialog, DialogBackdrop, DialogClose, DialogContent, DialogTitle } from '@ui-sdk/react/dialog';
import { Button } from '../Button';
import type { Command, State } from '../generated/core-protocol';
import { ProfileSettings } from '../ProfileSettings';

interface ProfileSettingsDialogProps {
  state: State;
  /** A reply is due or an operation runs: the boxes keep the focus but take no change (`pending`); only an operation turns them off. */
  locked: boolean;
  send: (command: Command) => void;
  onClose: () => void;
}

export function ProfileSettingsDialog({ state, locked, send, onClose }: ProfileSettingsDialogProps) {
  const profile = state.profile;
  if (!profile) return null;
  return (
    <Dialog open onOpenChange={(open) => { if (!open) onClose(); }}>
      <DialogBackdrop className="question-backdrop" />
      <DialogContent className="question profile-settings-dialog">
        <DialogTitle>{profile.name}: profile settings</DialogTitle>
        <ProfileSettings key={state.selected_profile} profile={profile} model={state.device_model}
          disabled={!!state.operation || !state.editable} pending={locked} send={send} />
        <div className="question-actions">
          <DialogClose render={<Button tier="primary" />}>Close</DialogClose>
        </div>
      </DialogContent>
    </Dialog>
  );
}
