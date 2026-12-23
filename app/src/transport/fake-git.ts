// The fake core's Git card (F5): `git_flow`'s questions over a view the tests set. No Git runs.
import type { Command, GitView } from '../generated/core-protocol';
import { fakeSave, type SaveHost } from './fake-save';

export type GitCommand = Extract<Command, { name: `git_${string}` }>;

export const NO_REPO: GitView = {
  repo: false, error: null, branch: null, upstream: null, ahead: 0, behind: 0, changed: 0, conflicts: false,
  last_commit: null, remote_name: null, on_github: false,
};

/** Runs `command` on `git`; the view after it. */
export async function fakeGit(command: GitCommand, git: GitView, host: SaveHost): Promise<GitView> {
  const stop = (text: string) => { host.status(text); return git; };
  switch (command.name) {
    case 'git_refresh':
      return git;
    case 'git_init':
      return { ...NO_REPO, repo: true, branch: 'main', changed: 3 };
    case 'git_commit': {
      if (host.state().unsaved) {
        const save = await host.ask({
          kind: 'askyesno_warning', title: 'Save before committing?',
          message: 'Git commits what is saved in the folder. You have edits that are not saved yet.',
          buttons: { yes: 'Save and commit', no: 'Cancel', danger: false },
        });
        if (save === true) await fakeSave(host);
        if (host.state().unsaved) return stop('Commit cancelled');
      }
      const commit = await host.ask({
        kind: 'askyesno_warning', title: 'Any passwords in here?',
        message: 'These changed scripts type text. Once pushed, anyone who can see the repository can read them, '
          + 'and deleting them later does not remove them from its history.\n\nprofile0_Shortcuts/key1.txt, line 1',
        buttons: { yes: 'Commit anyway', no: 'Cancel', danger: true },
      });
      if (commit !== true) return stop('Commit cancelled');
      host.status('Committed');
      return { ...git, changed: 0, ahead: git.upstream ? git.ahead + 1 : 0, last_commit: `abc1234 ${command.message}` };
    }
    case 'git_push':
      host.status('Pushed');
      return { ...git, upstream: git.upstream ?? `origin/${git.branch}`, ahead: 0 };
    case 'git_pull': {
      if (!git.behind) return stop('Already up to date');
      const pull = await host.ask({
        kind: 'askyesno_warning', title: 'Pull these changes?',
        message: 'profile0_Shortcuts/key1.txt\n\n'
          + 'The folder opens again as duckyPad Pro. Cancel if these files are for another model: '
          + "the app does not use one model's profiles on the other.",
        buttons: { yes: 'Pull', no: 'Cancel', danger: false },
      });
      if (pull !== true) return stop('Nothing pulled');
      host.status('Pulled 1 changed file(s)');
      return { ...git, behind: 0 };
    }
  }
}
