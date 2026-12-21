import type { Command, GitView } from '../generated/core-protocol';
import { fakeSave, type SaveHost } from './fake-save';

type GitCommand = Extract<Command, { name: `git_${string}` }>;

export interface FakeGitSetup {
  view: GitView;
  warnOnCommit: boolean;
}

export const NO_REPO: GitView = {
  kind: 'not_repo', repo_root: null, branch: null, detached: false, unborn: false, upstream: null,
  ahead: 0, behind: 0, dirty_count: 0, has_conflicts: false, last_commit: null, error: null,
};

export async function fakeGit(command: GitCommand, setup: FakeGitSetup, host: SaveHost): Promise<GitView | null> {
  const { git, unsaved, root_path } = host.state();
  if (!git) return null;
  switch (command.name) {
    case 'git_refresh':
      return setup.view;
    case 'git_init':
      return { ...NO_REPO, kind: 'repo', repo_root: root_path, branch: 'main', unborn: true, dirty_count: 1 };
    case 'git_commit': {
      if (unsaved) {
        if (await host.ask({
          kind: 'askyesno_warning', title: 'Unsaved changes', message: 'Save your edits to the profile folder before committing?',
          buttons: { yes: 'Save and commit', no: 'Cancel', danger: false },
        }) !== true) return git;
        await fakeSave(host);
        if (host.state().unsaved) return git;
      }
      if (setup.warnOnCommit && await host.ask({
        kind: 'askyesno_warning', title: 'Possible typed passwords in scripts',
        message: 'Check for passwords before committing.\n\nprofile_Shortcuts/key1.txt:1  STRING',
        buttons: { yes: 'Commit anyway', no: 'Cancel', danger: true },
      }) !== true) {
        host.status('Commit cancelled');
        return host.state().git;
      }
      const summary = 'abc1234 ' + command.message.trim();
      host.status('Committed: ' + summary);
      return { ...git, unborn: false, dirty_count: 0, last_commit: summary, ahead: git.upstream ? git.ahead + 1 : 0 };
    }
    case 'git_pull':
      return { ...git, behind: 0 };
    case 'git_push':
      return { ...git, ahead: 0 };
    case 'git_sync':
      return { ...git, ahead: 0, behind: 0 };
  }
}
