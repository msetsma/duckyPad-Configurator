// F2 6.1: the app update offer. Install asks the shell to download the release; the shell then closes
// the app like the close button (the core refuses during a Save and asks about unsaved edits) and
// restarts it on the new version.
import {
  AlertDialog,
  AlertDialogBackdrop,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogTitle,
} from '@ui-sdk/react/alert-dialog';
import { useState } from 'react';
import { Button } from './Button';

type Phase = { kind: 'offer' } | { kind: 'downloading' } | { kind: 'failed'; error: string };

interface AppUpdateDialogProps {
  tag: string;
  /** An operation runs: the close an install starts would be refused, so Install waits. */
  busy: boolean;
  install: (tag: string) => Promise<void>;
  openReleases: () => void;
  onClose: () => void;
}

export function AppUpdateDialog({ tag, busy, install, openReleases, onClose }: AppUpdateDialogProps) {
  const [phase, setPhase] = useState<Phase>({ kind: 'offer' });

  async function start(): Promise<void> {
    setPhase({ kind: 'downloading' });
    try {
      await install(tag);
      onClose();
    } catch (error) {
      setPhase({ kind: 'failed', error: String(error) });
    }
  }

  const releasePage = (
    <Button disabled={phase.kind === 'downloading'} onClick={() => { openReleases(); onClose(); }}>Release page</Button>
  );
  return (
    <AlertDialog open dismissible={false}>
      <AlertDialogBackdrop className="question-backdrop" />
      <AlertDialogContent className="question">
        <AlertDialogTitle>Update available</AlertDialogTitle>
        <AlertDialogDescription>{describe(tag, phase)}</AlertDialogDescription>
        <div className="question-actions">
          {releasePage}
          {phase.kind === 'failed' ? (
            <Button onClick={onClose}>Close</Button>
          ) : (
            <>
              <Button disabled={phase.kind === 'downloading'} onClick={onClose}>Not now</Button>
              <Button tier="primary" disabled={busy || phase.kind === 'downloading'} onClick={() => void start()}>
                Install and restart
              </Button>
            </>
          )}
        </div>
      </AlertDialogContent>
    </AlertDialog>
  );
}

function describe(tag: string, phase: Phase): string {
  switch (phase.kind) {
    case 'offer':
      return `duckyPad Configurator ${tag} is available.\n\nInstall it now? The app downloads it, closes and starts again. `
        + 'If you have unsaved changes, the app asks about them first.';
    case 'downloading':
      return `Downloading ${tag}...`;
    case 'failed':
      return `The update could not be installed: ${phase.error}\n\nYou can download it from the release page.`;
  }
}
