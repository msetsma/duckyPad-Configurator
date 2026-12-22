// F5 (dpc-x91): the Device room's Git card. It shows the open folder's repository and runs the `git_*` commands of
// `commands.ts`, each only when pressed. The core asks every question and shows what Git refuses.
import { Dialog, DialogBackdrop, DialogClose, DialogContent, DialogTitle } from '@ui-sdk/react/dialog';
import { Input } from '@ui-sdk/react/input';
import { useState, type ReactNode } from 'react';
import { Button } from './Button';
import type { PageCommand } from './commands';
import type { Command, GitView, Reply } from './generated/core-protocol';
import { GitHubMark, Icon, type IconName } from './icons';
import { CommandButton } from './shell/CommandButton';

const files = (count: number) => `${count} changed file${count === 1 ? '' : 's'}`;

function Chip({ icon, tone, children }: { icon: IconName; tone?: 'ok' | 'warn'; children: ReactNode }) {
  return <span className="git-chip" data-tone={tone}><Icon name={icon} />{children}</span>;
}

/** What to do next, when the chips do not say it. */
function hint(git: GitView): string | null {
  if (git.conflicts) return 'A merge has conflicts. Finish it in Git, then open the folder again.';
  if (!git.remote_name) return 'To push, add a GitHub repository in a terminal: git remote add origin <url>';
  if (git.ahead && git.behind) return 'You and the remote both have new commits. Merge them in Git.';
  return null;
}

function Repository({ git }: { git: GitView }) {
  const note = hint(git);
  return (
    <>
      <div className="git-chips">
        <Chip icon="branch">{git.branch ?? 'Detached HEAD'}</Chip>
        {git.changed ? <Chip icon="edit" tone="warn">{files(git.changed)}</Chip> : <Chip icon="check" tone="ok">All committed</Chip>}
        {git.ahead > 0 && <Chip icon="up">{git.ahead} to push</Chip>}
        {git.behind > 0 && <Chip icon="arrow_down">{git.behind} to pull</Chip>}
        {git.remote_name && !git.upstream && <Chip icon="up">Not published yet</Chip>}
      </div>
      <p className="git-last">{git.last_commit ? <>Last commit <code>{git.last_commit}</code></> : 'No commits yet'}</p>
      {note && <p className="git-note">{note}</p>}
    </>
  );
}

/** The status bar's short form of the card: GitHub's mark and what is left to do, in words in the tooltip. */
export function GitStatusButton({ git, onOpen }: { git: GitView; onOpen: () => void }) {
  const unpublished = !!git.remote_name && !git.upstream;
  const todo = [
    git.conflicts && 'merge conflicts',
    git.changed > 0 && `${files(git.changed)} to commit`,
    git.ahead > 0 && `${git.ahead} to push`,
    git.behind > 0 && `${git.behind} to pull`,
    unpublished && 'not published yet',
  ].filter(Boolean);
  const title = `Git, ${git.branch ?? 'detached HEAD'}: ${todo.join(', ') || 'all committed'}. Show the GitHub card`;
  return (
    <button type="button" className="status-item git-status" title={title} aria-label={title} onClick={onOpen}>
      <GitHubMark />
      {git.conflicts && <span className="count err"><Icon name="error" /></span>}
      {git.changed > 0 && <span className="count warn"><Icon name="edit" />{git.changed}</span>}
      {(git.ahead > 0 || unpublished) && <span className="count"><Icon name="up" />{git.ahead || null}</span>}
      {git.behind > 0 && <span className="count"><Icon name="arrow_down" />{git.behind}</span>}
      {!todo.length && <span className="count ok"><Icon name="check" /></span>}
    </button>
  );
}

export function GitCard({ git, commands }: { git: GitView | null; commands: readonly PageCommand[] }) {
  const button = (id: string, label: string, icon: IconName) => (
    <CommandButton commands={commands} id={id} label={label} icon={icon} tier={id === 'git_commit' || id === 'git_init' ? 'primary' : undefined} />
  );
  const title = git?.remote_name ?? (git?.repo ? 'Local repository' : 'Keep your profiles in Git');
  return (
    <section aria-labelledby="device-git">
      <h2 id="device-git">GitHub</h2>
      <div className="git-card">
        <div className="git-head">
          <span className="git-logo"><GitHubMark /></span>
          <span className="git-title">
            <b>{title}</b>
            <small>{git?.repo && git.remote_name ? (git.on_github ? 'on GitHub' : 'Git remote')
              : 'Every version saved, on every computer you use'}</small>
          </span>
          {git && <CommandButton commands={commands} id="git_refresh" label="Refresh" icon="ccw" tier="quiet" />}
        </div>
        {!git ? <p className="git-note">Open a profile folder or a pad copy first.</p>
          : git.error ? <p className="git-note" role="alert">{git.error}</p>
          : git.repo ? <Repository git={git} />
          : <p className="git-note">This folder is not a Git repository yet.</p>}
        {git && !git.error && (
          <div className="git-actions">
            {git.repo ? <>
              {button('git_commit', 'Commit...', 'check')}
              {button('git_pull', 'Pull', 'arrow_down')}
              {button('git_push', git.remote_name && !git.upstream ? 'Publish' : 'Push', 'up')}
            </> : button('git_init', 'Create repository', 'plus')}
          </div>
        )}
      </div>
    </section>
  );
}

/** The message of a commit; the core then saves, warns about typed text and commits. */
export function GitCommitDialog({ git, locked, send, onClose }: {
  git: GitView; locked: boolean; send: (command: Command) => Promise<Reply | null>; onClose: () => void;
}) {
  const [draft, setDraft] = useState('');
  const message = draft.trim();
  return (
    <Dialog open onOpenChange={(open) => { if (!open) onClose(); }}>
      <DialogBackdrop className="question-backdrop" />
      <DialogContent className="question">
        <DialogTitle className="git-dialog-title"><GitHubMark />Commit to {git.branch ?? 'a detached HEAD'}</DialogTitle>
        <form className="pad-copy-form" onSubmit={(event) => {
          event.preventDefault();
          if (!message || locked) return;
          onClose();
          void send({ name: 'git_commit', message });
        }}>
          <label className="git-message">
            What did you change?
            <Input name="commit-message" value={draft} onValueChange={setDraft} placeholder="Add shortcuts for the editor" />
          </label>
          <p>Commits every change in this folder. Nothing goes to GitHub until you press Push.</p>
          <div className="question-actions">
            <DialogClose render={<Button />}>Cancel</DialogClose>
            <Button type="submit" tier="primary" disabled={!message || locked}>Commit</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
