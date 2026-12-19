# Issue tracking in this repo

Open work is tracked in beads (`bd`). [README.md](README.md) explains the setup.

**No `bd` or no issue database?** Skip beads, do the work you were asked to do, and describe the bug or feature in the pull request. Do not create a database.

1. **Start:** `bd sync`, then `bd ready` for work that can start. Read an issue with `bd show <id>`.
2. **Claim before you edit,** from your task branch: `bd --actor "$(git branch --show-current)" update <id> --claim`, then `bd sync`. If the claim is refused, another agent has the issue: choose other work. The branch name is needed, because agents that share one name can all claim the same issue.
3. **While you work:** file each bug or follow-up that you find: `bd create "Title" -t bug -p 2 -d "what, where, how to reproduce" --deps discovered-from:<id>`. Add facts with `bd update <id> --append-notes "..."`.
4. **Finish,** once the work is merged: `bd --actor "<assignee>" close <id> --reason "PR #n"`, then `bd sync`. The assignee is the claim name that `bd show <id>` shows; `bd` refuses any other name.
5. **Stop early:** add a note, `bd --actor "<assignee>" unclaim <id>`, then `bd sync`.

Close or unclaim only an issue that you worked on, or that the owner asked you to close.

Rules:

- `bd sync` is allowed here without asking. It moves only issue data. If it fails or reports a conflict, stop and tell the owner.
- Never use `--force`, `bd init`, `bd sync --yes` or `bd dolt push --force`.
- Issues with the label `owner` or `owner-only` are the owner's. Issues with the label `device` need a real pad.
- Do not use `bd edit`: it opens an editor and blocks.
- `bd dep add <issue> <waits-on>` records order. `bd blocked` shows what waits, `bd list --status in_progress` what is claimed.
