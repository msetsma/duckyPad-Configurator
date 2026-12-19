# Issue tracking in this repo

This project tracks open work in beads (`bd`). Agents on the Windows PC and the Mac share it through a private remote.

1. **Start:** run `bd sync`, then `bd ready`. Read an issue with `bd show <id>`.
2. **Claim before you edit:** `bd update <id> --claim`, then `bd sync` so that the other machine sees it. If the claim is refused, choose other work.
3. **While you work:** file each bug or follow-up that you find: `bd create "Title" -t bug -p 2 -d "what, where, how to reproduce" --deps discovered-from:<id>`. Add facts with `bd update <id> --append-notes "..."`.
4. **Finish:** `bd close <id> --reason "PR #n"` once the work is merged, then `bd sync`. If you stop early, add a note and run `bd unclaim <id>`.

Rules:

- `bd sync` is always allowed here, without asking. If it fails or reports a conflict, stop and tell the owner. Never use `--force`, `bd init` or `bd dolt push --force`.
- `bd sync` moves only issue data. The rules for commits, pushes and pull requests are in `AGENTS.md`.
- Issues with the label `owner` or `owner-only` are the owner's. Issues with the label `device` need a real pad.
- Never put issue data, or text from the private user corpus, in a public pull request.
- Do not use `bd edit`: it opens an editor and blocks.
- `bd dep add <issue> <waits-on>` records order. `bd blocked` shows what waits.
