import { Dialog, DialogBackdrop, DialogClose, DialogContent, DialogTitle } from '@ui-sdk/react/dialog';
import { Input } from '@ui-sdk/react/input';
import { useState } from 'react';
import type { Command } from './generated/core-protocol';
import { Button } from './Button';
import { selectedProfileTab } from './pageDialog';

interface MoveProps {
  names: readonly string[];
  selected: number;
  send: (command: Command) => void;
  onClose: () => void;
  /** A command or question is running: Move waits until it ends. */
  locked: boolean;
}

/** "Move to position": one `move_profile_to` in place of many single steps (edge case PR-17). */
export function ProfileMoveDialog({ names, selected, send, onClose, locked }: MoveProps) {
  const [draft, setDraft] = useState(String(selected + 1));
  const position = /^\d+$/.test(draft.trim()) ? Number(draft.trim()) : NaN;
  const valid = position >= 1 && position <= names.length;
  return (
    <Dialog open onOpenChange={(open) => { if (!open) onClose(); }}>
      <DialogBackdrop className="question-backdrop" />
      <DialogContent className="question" finalFocus={selectedProfileTab}>
        <DialogTitle>Move to position</DialogTitle>
        <form onSubmit={(event) => {
          event.preventDefault();
          if (!valid || locked) return;
          if (position - 1 !== selected) send({ name: 'move_profile_to', source: selected, target: position - 1 });
          onClose();
        }}>
          <label className="profile-name">
            {`New position for "${names[selected]}" (1 to ${names.length})?`}
            <Input name="position" inputMode="numeric" value={draft} onValueChange={setDraft}
              aria-describedby="profile-move-preview" onFocus={(event) => event.target.select()} />
          </label>
          <p id="profile-move-preview" aria-live="polite">
            {valid
              ? <>The device shows it as profile {position}; the profiles in between shift by one.</>
              : `Enter a number from 1 to ${names.length}.`}
          </p>
          <div className="question-actions">
            <DialogClose render={<Button />}>Cancel</DialogClose>
            <Button type="submit" tier="primary" disabled={!valid || locked}>Move</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
