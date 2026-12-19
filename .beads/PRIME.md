# Issue tracking in this repo

This project tracks open work in beads (`bd`). Agents on the Windows PC and the Mac share it through a private remote. The code repo is public; the issues are not.

**No `bd`, no issue database, or no access to the private repo?** Skip beads, do the work you were asked to do, and follow the rest of `AGENTS.md`. Describe the bug or feature in the pull request. Do not try to repair or create a database.

1. **Check the remote:** `bd dolt remote list` must show `duckyPad-Configurator-issues`. If it does not, do not sync; see [README.md](README.md).
2. **Start:** run `bd sync`, then `bd ready`. Read an issue with `bd show <id>`.
3. **Claim before you edit,** from your task branch (not `master`, not a detached HEAD): `bd --actor "$(git branch --show-current)" update <id> --claim`, then `bd sync` so that the other machine sees it. If the claim is refused, choose other work. The branch name is needed: agents that share one name can all claim the same issue.
4. **While you work:** file each bug or follow-up that you find: `bd create "Title" -t bug -p 2 -d "what, where, how to reproduce" --deps discovered-from:<id>`. Add facts with `bd update <id> --append-notes "..."`.
5. **Finish:** once the work is merged, `bd --actor "<assignee>" close <id> --reason "PR #n"`, then `bd sync`. `bd` only lets the name that claimed the issue close it: copy it from "Assignee" in `bd show <id>`. Do this only for work that you did or were asked to close.
6. **Stop early:** add a note, run `bd --actor "<assignee>" unclaim <id>`, then `bd sync`. Without the sync the other machine still sees your claim.

Rules:

- `bd sync` is allowed here without asking, after the check in step 1. If it fails or reports a conflict, stop and tell the owner.
- Never use `bd sync --yes`, `--force`, `bd init` or `bd dolt push --force`. `bd sync --yes` can publish every issue to the public code repo.
- `bd sync` moves only issue data. The rules for commits, pushes and pull requests are in `AGENTS.md`.
- Issues with the label `owner` or `owner-only` are the owner's. Issues with the label `device` need a real pad.
- A bare issue ID (`dpc-...`) may appear in public code, commits and pull requests. Never put an issue's title, text or notes there, or text from the private user corpus. Do not export issues into this repo.
- Do not use `bd edit`: it opens an editor and blocks.
- `bd dep add <issue> <waits-on>` records order. `bd blocked` shows what waits, `bd list --status in_progress` what is claimed.
