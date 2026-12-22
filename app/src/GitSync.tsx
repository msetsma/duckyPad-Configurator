import { Dialog, DialogBackdrop, DialogClose, DialogContent, DialogTitle } from '@ui-sdk/react/dialog';
import { Input } from '@ui-sdk/react/input';
import { useState } from 'react';
import { Button } from './Button';
import type { PageCommand } from './commands';
import type { Command, GitView, Reply, State } from './generated/core-protocol';
import { CommandButton } from './shell/CommandButton';

function RepositoryStatus({ git }: { git: GitView | null }) {
  if (!git) return <p className="room-note">Open a local profile folder or pad copy to use Git.</p>;
  if (git.kind === 'not_repo') return <p className="room-note">Initialize a repository to keep a history of this folder.</p>;
  if (git.kind === 'unavailable') return <p className="room-note">{git.error ?? 'Install Git and add it to your PATH, then refresh.'}</p>;
  if (git.kind === 'error') return <p className="room-note">{git.error ?? 'Check the repository in Git and refresh.'}</p>;
  return (
    <>
      <div className="setting">
        <span className="what">{git.detached ? 'Detached HEAD' : git.branch}
          <small>{git.unborn ? 'No commits yet' : git.last_commit}</small>
        </span>
        <span className="what">{git.dirty_count ? `${git.dirty_count} changed file${git.dirty_count === 1 ? '' : 's'}` : 'Working tree clean'}
          {git.upstream && <small>{git.upstream} · {git.ahead} ahead · {git.behind} behind</small>}
        </span>
      </div>
      {git.has_conflicts && <p className="room-note">Resolve conflicts in Git before committing or syncing.</p>}
      {!git.upstream && <p className="room-note">Set an upstream branch in Git to pull, push or sync.</p>}
      {git.ahead > 0 && git.behind > 0 && <p className="room-note">The branches have diverged. Reconcile them in Git.</p>}
      <p className="room-note">Save writes files locally. Commit records changes in <code>{git.repo_root}</code>. Sync pulls, then pushes your commits.</p>
    </>
  );
}

export function GitSyncSection({ state, commands }: { state: State | null; commands: readonly PageCommand[] }) {
  return (
    <section aria-labelledby="device-git">
      <h2 id="device-git">Git</h2>
      <RepositoryStatus git={state?.git ?? null} />
      <div className="room-actions">
        {commands.filter((command) => command.section === 'git').map(({ id }) => (
          <CommandButton key={id} commands={commands} id={id} />
        ))}
      </div>
    </section>
  );
}

export function GitCommitDialog({ git, locked, send, onClose }: {
  git: GitView; locked: boolean; send: (command: Command) => Promise<Reply | null>; onClose: () => void;
}) {
  const [draft, setDraft] = useState('');
  const message = draft.trim();
  return (
    <Dialog open onOpenChange={(open) => { if (!open) onClose(); }}>
      <DialogBackdrop className="question-backdrop" />
      <DialogContent className="question">
        <DialogTitle>Git commit</DialogTitle>
        <form className="pad-copy-form" onSubmit={(event) => {
          event.preventDefault();
          if (!message || locked) return;
          onClose();
          void send({ name: 'git_commit', message });
        }}>
          <label className="profile-name">
            Commit message
            <Input name="commit-message" value={draft} onValueChange={setDraft} required />
          </label>
          <p>
            This commits all changes on <strong>{git.detached ? 'detached HEAD' : git.branch}</strong> in{' '}
            <code>{git.repo_root}</code>, including new files. Build outputs are excluded.
          </p>
          <div className="question-actions">
            <DialogClose render={<Button />}>Cancel</DialogClose>
            <Button type="submit" tier="primary" disabled={!message || locked}>Commit</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
