# How issue tracking works here

Open bugs, features and tasks are in [beads](https://github.com/gastownhall/beads), a command-line issue tracker (`bd`). Agents read and update it, so the owner can ask in plain words: "what can start now?", "file a bug for this", "work on dpc-vqy".

You do not need `bd` to contribute: work, commit and open pull requests as usual.

## Where things are

| What | Where |
|---|---|
| The issues you work with | A database in `.beads/embeddeddolt/` of the main checkout on each machine. Git ignores it. All worktrees of that checkout share it. |
| The shared copy | The GitHub repo `msetsma/duckyPad-Configurator-issues`. It holds database files, so you cannot read the issues on its GitHub page. |
| The rules for agents | [PRIME.md](PRIME.md). `AGENTS.md` sends every agent to it. Claude (`.claude/settings.json`) and Codex (`.codex/hooks.json`) also load it when a session starts. |
| Old B and F numbers (B71, F8) | Still open: the number is in the issue title, `bd search B71`. Done: `docs/archive/`. New work has only a `dpc-...` ID. |

`git push` and `git pull` move code. `bd sync` moves issues, in both directions. Neither does the other's job.

## A normal task

1. The agent runs `bd sync --remote origin` and checks `bd ready` for blockers. It reads the issue to check whether it needs a device or a decision from you.
2. Each agent claims its issue under a unique task branch name and syncs. Two sessions using one branch name count as the same worker.
3. Before pausing for review, the agent adds the PR number, branch and next step to the issue and syncs. This also sends any new issues it filed.
4. After the merge, the agent checks it still owns the issue, closes it with the PR number and syncs. Merging a PR alone does not close a Beads issue.

## Change machines

Work on one machine at a time. Have agents finish or pause, run `bd sync --remote origin` on the machine you leave, then run it on the next machine. Here `origin` is the Beads remote in the issues repo. Git has its own origin for code. If you forgot the first sync, go back and do it before editing on the second machine. Stop on a failed sync or conflict.

## Set up a machine

1. Install `bd` 1.4.0. Use the same version on every machine.
2. Run `git ls-remote git@github.com:msetsma/duckyPad-Configurator-issues.git` **from your home folder**. On a computer with multiple GitHub keys, access can work inside a project folder and fail elsewhere. Beads needs access from both.
3. In the main checkout, run `bd bootstrap --dry-run`. Expect a clone from `msetsma/duckyPad-Configurator-issues` on a fresh machine. If it proposes a fresh empty database, stop.
4. Run `bd bootstrap --yes` once in that checkout. Verify `bd dolt remote list` and `bd list --status all --limit 0`. In linked worktrees, `bd where` should point to the same database. Start new work from current master so the agent instructions are present.
5. If you use Codex, open it in the main checkout, run `/hooks` and trust this repo's hook. Codex skips the hook until you trust it, and again after the hook changes. In a linked worktree, Codex runs the main checkout's copy of the hook, and in a subfolder also loads the main checkout's `PRIME.md`, so keep that checkout on current master.

## If something is wrong

| You see | Do this |
|---|---|
| `no beads database found` | Follow the setup steps in the main checkout. |
| "Nothing to do" from bootstrap, but no issues | Check `bd where`, `bd dolt remote list` and `bd list --status all --limit 0`. Preserve the whole `.beads` directory before attempting recovery. Never replace a database with unsynced work. |
| `Repository not found` | Check repository access and the GitHub key as in step 2. |
| `Filename too long` before credential hints on Windows | Use a short main checkout path or enable Git long paths for the process running Beads. |
| A sync asks for `--yes` | Stop and check the database location and remote as in the second row. |
| An issue stays claimed by an agent that is gone | Check for an open PR and confirm the worker stopped. Recover the claim only with the owner's approval. Never use `bd reclaim` because it can release other workers' claims too. |

The beads git hooks are not installed, on purpose: they break this repo's own hooks. Never run `bd init` here.
