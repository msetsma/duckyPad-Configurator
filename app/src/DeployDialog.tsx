// Owner issue 17: Deploy runs in a centred modal that holds the app until it ends. It names the pad, shows the
// stages (Save's steps, F18 R9) as they run, then how Deploy ended: on the pad, or stopped and why. The core's own
// questions (the Deploy preview, an error) open over it and stay usable.
import { Dialog, DialogBackdrop, DialogClose, DialogContent, DialogDescription, DialogTitle } from '@ui-sdk/react/dialog';
import { useState } from 'react';
import { Button } from './Button';
import type { CoreView } from './core/client';
import { Icon } from './icons';
import { SaveSteps } from './SaveSteps';
import { saveResultText } from './status';

const DONE = 'Done!';

export type DeployOutcome = 'running' | 'done' | 'failed';

/** A write that reached the pad: "Done!", or "Saved, but not ejected" (B19), which the core warned about already. */
const wroteAll = (status: string | null | undefined) => status === DONE || !!status?.startsWith('Saved');

/**
 * Where the dialog is: `running` while Deploy runs; then `done` when its write reached the pad, `failed` when it
 * started writing and stopped. A Deploy that wrote nothing (cancelled at its preview, no pad: the core said why
 * already) ends with no dialog: null.
 */
export function deployOutcome(view: CoreView, wrote: boolean): DeployOutcome | null {
  if (view.state?.operation === 'deploy') return 'running';
  if (view.finished?.operation !== 'deploy') return null;
  if (wroteAll(view.finished.status)) return 'done';
  return wrote ? 'failed' : null;
}

export function DeployDialog({ view }: { view: CoreView }) {
  const running = view.state?.operation === 'deploy';
  const [open, setOpen] = useState(false);
  const [wrote, setWrote] = useState(false);
  if (running && !open) {
    setOpen(true);
    setWrote(false);
  }
  if (running && view.saveStep && !wrote) setWrote(true);
  const outcome = open ? deployOutcome(view, wrote || (running && !!view.saveStep)) : null;
  if (open && !outcome) setOpen(false);
  if (!open || !outcome) return null;

  const pad = view.state?.pad_copy?.pad_name ?? 'the duckyPad';
  const title = { running: `Deploying to ${pad}`, done: `Deployed to ${pad}`, failed: 'Deploy did not finish' }[outcome];
  const detail = outcome === 'running'
    ? view.progress || view.status || 'Saving your edits into the copy first...'
    : outcome === 'done'
    ? [view.finished?.status === DONE ? '' : view.finished?.status, saveResultText(view) || 'The duckyPad now matches your pad copy.']
      .filter(Boolean).join(' ')
    : `${view.finished?.status || 'Deploy stopped.'} Read the message about it, then Deploy again.`;
  return (
    // Not dismissible while it runs: the app stays locked until Deploy ends. Its questions and the errors stay usable.
    <Dialog open dismissible={outcome !== 'running'} persistentElements={['.errors', '.question']}
      onOpenChange={(next) => { if (!next && outcome !== 'running') setOpen(false); }}>
      <DialogBackdrop className="question-backdrop" />
      <DialogContent className="question deploy-dialog" data-outcome={outcome} aria-busy={outcome === 'running'}>
        <DialogTitle>
          {outcome !== 'running' && <Icon name={outcome === 'done' ? 'check' : 'alert'} />}
          {title}
        </DialogTitle>
        {view.saveStep && <SaveSteps step={view.saveStep} />}
        <DialogDescription role={outcome === 'running' ? 'status' : undefined}>{detail}</DialogDescription>
        <div className="question-actions">
          {outcome === 'running'
            ? <span className="deploy-wait">Wait for Deploy to end. Do not unplug the duckyPad.</span>
            : <DialogClose render={<Button tier="primary" />} onClick={() => setOpen(false)}>Close</DialogClose>}
        </div>
      </DialogContent>
    </Dialog>
  );
}
