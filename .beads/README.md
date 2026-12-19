# Beads in this repo

The owner tracks open work in [beads](https://github.com/gastownhall/beads) (`bd`). The issues are in a private repo; this folder holds only the configuration. The rules for agents are in [PRIME.md](PRIME.md).

## Contributors

You do not need `bd` or access to the issues. Work, commit and open pull requests as usual.

## Set up a machine (owner)

1. Install `bd` 1.4.0. Use the same version on every machine.
2. In the main checkout, before any other `bd` command, run `bd bootstrap --yes`. Worktrees of that checkout share its database.
3. Check the remote as in step 1 of [PRIME.md](PRIME.md), then run `bd sync --remote origin`.

Never run `bd init` or `bd sync --yes` here. The beads git hooks are not installed on purpose: a `git push` does not sync issues, `bd sync --remote origin` does.

If bootstrap says "Nothing to do" but `bd dolt remote list` shows no remote, the local database is not connected. It can still hold data that was never synced. Stop the agents that use this checkout, move `.beads/embeddeddolt/` to a folder outside the repo, and run step 2 again. Keep the moved folder until you have checked that nothing is missing.
