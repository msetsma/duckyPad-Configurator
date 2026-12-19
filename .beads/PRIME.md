# Issue tracking in this repo

This project tracks open work in beads (`bd`). Agents on the Windows PC and the Mac share it through a private remote. The code repo is public; the issues are not.

**No `bd`, no issue database, or no access to the private repo?** Skip beads, do the work you were asked to do, and follow the rest of `AGENTS.md`. Describe the bug or feature in the pull request. Do not try to repair or create a database.

1. **Check the remote:** `bd dolt remote list` must show one remote: `origin`, with the URL `git+ssh://git@github.com/msetsma/duckyPad-Configurator-issues.git`. If it shows anything else, do not sync; tell the owner.
2. **Start:** run `bd sync --remote origin`, then `bd ready`. Read an issue with `bd show <id>`.
3. **Claim before you edit,** from your task branch (not `master`, not a detached HEAD). Your claim name is the branch name: agents that share one name can all claim the same issue. Run these one right after the other, and remember the name:
   - `bd sync --remote origin`
   - `bd --actor "$(git branch --show-current)" update <id> --claim`
   - `bd sync --remote origin`
   - `bd show <id>`: "Assignee" must be your claim name.

   If the claim is refused, choose other work. If the assignee is another name, or a sync says that it auto-merged the assignee of your issue, the other machine claimed it at the same time: do not edit, tell the owner.
4. **While you work:** file each bug or follow-up that you find: `bd create "Title" -t bug -p 2 -d "what, where, how to reproduce" --deps discovered-from:<id>`. Add facts with `bd update <id> --append-notes "..."`. Before you open a pull request, sync and check the assignee again.
5. **Finish,** once the work is merged: sync, check that "Assignee" is still your claim name, then `bd --actor "<your claim name>" close <id> --reason "PR #n"` and sync.
6. **Stop early:** add a note, run `bd --actor "<your claim name>" unclaim <id> --if-assignee "<your claim name>"`, then sync. Without the sync the other machine still sees your claim.

If the assignee is not your claim name, stop and tell the owner. Use another agent's name only when the owner asks you to close or release that agent's issue.

Rules:

- `bd sync --remote origin` is allowed here without asking, after the check in step 1. Always name the remote: plain `bd sync` can choose another one. If it fails or reports a conflict, stop and tell the owner.
- Never use `bd sync --yes`, `--force`, `bd init` or `bd dolt push --force`. `bd sync --yes` can publish every issue to the public code repo.
- A sync moves only issue data. The rules for commits, pushes and pull requests are in `AGENTS.md`.
- Issues with the label `owner` or `owner-only` are the owner's. Issues with the label `device` need a real pad.
- A bare issue ID (`dpc-...`) may appear in public code, commits and pull requests. Never put an issue's title, text or notes there, or text from the private user corpus. Do not export issues into this repo.
- Do not use `bd edit`: it opens an editor and blocks.
- `bd dep add <issue> <waits-on>` records order. `bd blocked` shows what waits, `bd list --status in_progress` what is claimed.
