// F8 §6: the pad copies. The pad list (the More menu's "Pad copies...", the command palette and the empty screen
// until F24 B3 builds the device view), "New pad copy" and "Rename pad copy". The core holds the library and
// sends it as `State.pad_copies`; opening, making and renaming a copy are its commands.
import { Button as UiButton } from '@ui-sdk/react/button';
import { Dialog, DialogBackdrop, DialogClose, DialogContent, DialogTitle } from '@ui-sdk/react/dialog';
import { Input } from '@ui-sdk/react/input';
import { useState } from 'react';
import { Button } from './Button';
import type { Command, LibraryCopyView, NewPadCopy, Reply, State } from './generated/core-protocol';

type Send = (command: Command) => Promise<Reply | null>;

/** `PadName` in the core: 1 to 64 characters. */
export const PAD_NAME_MAX = 64;

const MODEL_NAMES = { pro: 'duckyPad Pro', '2020': 'duckyPad 2020' } as const;

/** "Today" or the local date of an ISO 8601 time. */
function deployedOn(iso: string): string {
  const at = new Date(iso);
  if (Number.isNaN(at.getTime())) return iso;
  return at.toDateString() === new Date().toDateString() ? `today at ${at.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}`
    : at.toLocaleDateString();
}

/** A row's facts: model, serial (or "not linked") and the last Deploy. */
export function padFacts(row: LibraryCopyView): string {
  if (!row.model) return 'pad.json is missing or unreadable';
  const linked = row.serial ? `serial ${row.serial}` : 'not linked to a duckyPad yet';
  const deployed = row.last_deploy ? `last Deploy ${deployedOn(row.last_deploy)}` : 'never deployed';
  return `${MODEL_NAMES[row.model]}, ${linked}, ${deployed}`;
}

/** The copy's label in a list: its name, else its folder. */
export const padLabel = (row: LibraryCopyView) => row.pad_name ?? row.folder;

interface PadListProps {
  state: State;
  /** No command may go out now. */
  locked: boolean;
  send: Send;
  /** After Open was pressed (the dialog closes). */
  onOpen?: () => void;
}

/** Every copy in the library with Open; the open copy is marked and has no Open. */
export function PadList({ state, locked, send, onOpen }: PadListProps) {
  const open = state.pad_copy?.folder;
  if (state.pad_copies.length === 0) {
    return <p className="pad-none">No pad copies yet. Connect a duckyPad to make its copy, or make an empty one for a Pro or a
      2020 with New pad copy.</p>;
  }
  return (
    <ul className="pad-list" aria-label="Pad copies">
      {state.pad_copies.map((row) => (
        <li key={row.folder} data-open={row.folder === open ? '' : undefined}>
          <span>
            <b>{padLabel(row)}</b>{row.folder === open && ' (open)'}
            <span className="pad-facts">{padFacts(row)}</span>
          </span>
          {row.folder !== open && (
            <UiButton render={<Button />} focusableWhenDisabled disabled={locked || !row.model} aria-label={`Open ${padLabel(row)}`}
              onClick={() => { onOpen?.(); void send({ name: 'open_pad_copy', folder: row.folder }); }}>
              Open
            </UiButton>
          )}
        </li>
      ))}
    </ul>
  );
}

/** The More menu's "Pad copies...": the pad list and New pad copy. */
export function PadListDialog({ state, locked, send, onNew, onClose }: PadListProps & { onNew: () => void; onClose: () => void }) {
  return (
    <Dialog open onOpenChange={(next) => { if (!next) onClose(); }}>
      <DialogBackdrop className="question-backdrop" />
      <DialogContent className="question pad-list-dialog">
        <DialogTitle>Pad copies</DialogTitle>
        <p>Each duckyPad has its copy on this computer. Save writes the open copy; Deploy writes it to its duckyPad.</p>
        <PadList state={state} locked={locked} send={send} onOpen={onClose} />
        <div className="question-actions">
          <Button onClick={onNew}>New pad copy...</Button>
          <DialogClose render={<Button tier="primary" />}>Close</DialogClose>
        </div>
      </DialogContent>
    </Dialog>
  );
}

interface NameFormProps {
  title: string;
  initial: string;
  action: string;
  locked: boolean;
  onClose: () => void;
  onDone: (name: string, model: NewPadCopy['model']) => void;
  /** Ask the model too (New pad copy). */
  withModel?: boolean;
  /** The model picked at first: the connected pad's; null asks for a pick (owner issue 6). */
  initialModel?: NewPadCopy['model'] | null;
}

function PadNameDialog({ title, initial, action, locked, onClose, onDone, withModel = false, initialModel = null }: NameFormProps) {
  const [draft, setDraft] = useState(initial);
  const [model, setModel] = useState<NewPadCopy['model'] | null>(initialModel);
  const name = draft.trim();
  const named = name.length > 0 && name.length <= PAD_NAME_MAX;
  const valid = named && (!withModel || model !== null);
  return (
    <Dialog open onOpenChange={(next) => { if (!next) onClose(); }}>
      <DialogBackdrop className="question-backdrop" />
      <DialogContent className="question">
        <DialogTitle>{title}</DialogTitle>
        <form className="pad-copy-form" onSubmit={(event) => {
          event.preventDefault();
          if (valid && !locked) onDone(name, model ?? 'pro');
        }}>
          {withModel && (
            // Owner issue 6: with no pad connected, nothing tells the model, so the copy waits for a pick.
            <fieldset className="model-pick">
              <legend>Model</legend>
              {(['pro', '2020'] as const).map((option) => (
                <label key={option}>
                  <input type="radio" name="model" value={option} checked={model === option} onChange={() => setModel(option)} />
                  {MODEL_NAMES[option]}
                </label>
              ))}
            </fieldset>
          )}
          <label className="profile-name">
            Name
            <Input name="pad-name" value={draft} onValueChange={setDraft} aria-describedby="pad-name-hint"
              onFocus={(event) => event.target.select()} />
          </label>
          <p id="pad-name-hint" aria-live="polite">
            {!named ? `Enter a name of 1 to ${PAD_NAME_MAX} characters.`
              : !valid ? 'Pick the model the copy is for: Pro or 2020.'
              : 'The name shows in the pad list; the copy\'s folder keeps its name.'}
          </p>
          <div className="question-actions">
            <DialogClose render={<Button />}>Cancel</DialogClose>
            <Button type="submit" tier="primary" disabled={!valid || locked}>{action}</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

/** The model of the connected pad, for New pad copy's first pick; null with no pad connected. */
function connectedModel(state: State | null): NewPadCopy['model'] | null {
  if (!state?.pad_connected) return null;
  return state.device_model === 'pro' ? 'pro' : state.device_model === 'dp20' ? '2020' : null;
}

/** "New pad copy" (F8 §6): the model and a name; the core makes an empty copy not linked to a pad and opens it. */
export function NewPadCopyDialog({ state, locked, send, onClose }: { state: State | null; locked: boolean; send: Send; onClose: () => void }) {
  return (
    <PadNameDialog title="New pad copy" initial="" action="Make the copy" locked={locked} onClose={onClose} withModel
      initialModel={connectedModel(state)}
      onDone={(name, model) => { onClose(); void send({ name: 'new_pad_copy', model, pad_name: name }); }} />
  );
}

/** "Rename pad copy" (F8 §6): the open copy's name in its `pad.json`. */
export function RenamePadCopyDialog({ state, locked, send, onClose }: { state: State; locked: boolean; send: Send; onClose: () => void }) {
  return (
    <PadNameDialog title="Rename pad copy" initial={state.pad_copy?.pad_name ?? ''} action="Rename" locked={locked} onClose={onClose}
      onDone={(name) => { onClose(); void send({ name: 'rename_pad_copy', pad_name: name }); }} />
  );
}
