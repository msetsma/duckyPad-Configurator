# How issue tracking works here

Open bugs, features and tasks are in [beads](https://github.com/gastownhall/beads), a command-line issue tracker (`bd`). Agents read and update it, so the owner can ask in plain words: "what can start now?", "file a bug for this", "work on dpc-vqy".

You do not need `bd` to contribute: work, commit and open pull requests as usual.

## Where things are

| What | Where |
|---|---|
| The issues you work with | A database in `.beads/embeddeddolt/` of the main checkout on each machine. Git ignores it. All worktrees of that checkout share it. |
| The shared copy | The GitHub repo `msetsma/duckyPad-Configurator-issues`. It holds database files, so you cannot read the issues on its GitHub page. |
| The rules for agents | [PRIME.md](PRIME.md). `AGENTS.md` sends every agent to it, and Claude also loads it when a session starts. |
| Old B and F numbers (B71, F8) | Still open: the number is in the issue title, `bd search B71`. Done: `docs/archive/`. New work has only a `dpc-...` ID. |

`git push` and `git pull` move code. `bd sync` moves issues, in both directions. Neither does the other's job.

## A normal task

1. The agent runs `bd sync` and picks an issue from `bd ready`.
2. It claims the issue under its branch name. Other agents on this machine are then refused.
3. It does the work and opens a pull request. New bugs that it finds become new issues.
4. After the merge, it closes the issue with the pull request number and runs `bd sync`.

## Change machines

Work on one machine at a time. Run `bd sync` on the machine you leave, then `bd sync` on the one you move to. If you forget the first one, the second machine does not see the latest changes; nothing is lost, so sync both when you can. If both machines changed the same field of an issue, the later change wins.

## Set up a machine

1. Install `bd` 1.4.0. Use the same version on every machine.
2. Check that git reaches the shared copy **from your home folder**: `git ls-remote git@github.com:msetsma/duckyPad-Configurator-issues.git`. On a computer with more than one GitHub key this can work in a project folder and fail elsewhere; `bd` needs it to work everywhere.
3. In the main checkout, before any other `bd` command, run `bd bootstrap --yes`. Do this once per machine, not per worktree.
4. Run `bd list`. It must show the issues.

## If something is wrong

| You see | Do this |
|---|---|
| `no beads database found` | Run `bd bootstrap --yes` in the main checkout. |
| "Nothing to do" from bootstrap, but no issues | The local database is empty and not connected. Move `.beads/embeddeddolt/` out of the repo and run bootstrap again. |
| `Repository not found` | Git uses the wrong GitHub key. See step 2 of the setup. |
| A sync asks for `--yes` | Stop. The database is not connected; see the second row. |
| An issue stays claimed by an agent that is gone | Ask an agent to unclaim it under the name that `bd show <id>` gives as the assignee. |

The beads git hooks are not installed, on purpose: they break this repo's own hooks. Never run `bd init` here.
