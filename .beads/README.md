# Beads in this repo

The owner tracks open work in [beads](https://github.com/gastownhall/beads) (`bd`). The issues are in a private repo; this folder holds only the configuration. The rules for agents are in [PRIME.md](PRIME.md).

## Contributors

You do not need `bd` or access to the issues. Work, commit and open pull requests as usual.

## Set up a machine (owner)

1. Install `bd` 1.4.0. Use the same version on every machine.
2. In the main checkout, before any other `bd` command, run `bd bootstrap --yes`. Worktrees of that checkout share its database.
3. Check that `bd dolt remote list` shows `duckyPad-Configurator-issues`, then run `bd sync`.

Never run `bd init` or `bd sync --yes` here. The beads git hooks are not installed on purpose: a `git push` does not sync issues, `bd sync` does.

If bootstrap says "Nothing to do" but `bd dolt remote list` shows no remote, the local database is empty and not connected. If `bd list --all` also shows no issues, delete `.beads/embeddeddolt/` in the main checkout and run step 2 again.
