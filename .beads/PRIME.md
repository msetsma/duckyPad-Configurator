# Issue tracking in this repo

Use Beads (`bd`) for open work. See [README.md](README.md) for setup. Without `bd` or a database, skip Beads and describe the work in the PR. Never initialize a database here.

## Start or resume

Run `bd where --json`. A missing `database_path` means there is no database. Otherwise expect the main checkout's database and prefix `dpc`. Stop if they differ.

Sync with `bd sync --remote origin`. Sync is authorized here. If it fails or reports a conflict, stop and tell the owner. Find existing claims with `bd list --status in_progress`.

## Pick and claim new work

- Use `bd ready --unassigned --exclude-type epic --exclude-label owner,owner-only`. Add `--exclude-label device,compiler-fork,firmware-fork` for code work in this repo without a pad.
- Read `bd show <id>` and check the requirements. Leave `owner` and `owner-only` tasks to the owner. Device tasks require a real pad.
- Even if given an ID, confirm it appears in `bd ready --unassigned --limit 0` before claiming. If it is missing, stop and tell the owner. A direct claim can succeed on blocked work. Check `bd blocked` for dependencies.
- Use your unique task branch as `<actor>`. Create one first if detached or on a shared branch. Two workers using one name can both claim the same issue.
- Run `bd --actor "<actor>" update <id> --claim`. If refused, leave the issue alone. Verify ownership with `bd show <id>`, then run `bd sync --remote origin`.

## Work and handoff

- File follow-ups with `bd create "Title" -t bug -p 2 -d "What happened, where, and how to reproduce it" --deps discovered-from:<id>`. Record blockers with `bd dep add <issue> <waits-on>`.
- Before pausing for review, record the PR number, original branch and next step with `bd --actor "<actor>" update <id> --if-assignee "<actor>" --append-notes "..."`. Keep the issue claimed while awaiting merge. Leases expire after five minutes here by design, but the claim remains active and belongs to its assignee.

## Finish or release

Use your original claim name: your task branch, or the branch named in your handoff note when you resume. Never take a name from the `assignee` field or copy another worker's identity.

- After confirming the PR merged, run `bd show <id> --json`. Stop unless `assignee` is exactly `<actor>` and `status` is `in_progress`. Then run `bd --actor "<actor>" close <id> --reason "PR #n" --if-revision <revision>` with the `revision` from that output.
- To give up work, leave a note and run `bd --actor "<actor>" unclaim <id> --if-assignee "<actor>"`.
- Recover an abandoned claim only after the owner approves this issue and names `<old>`. Check the old thread, worktree and branch, and stop unless they confirm that the worker stopped. `--if-revision` does not show that. Use a new branch as `<actor>`, never `<old>`. On one computer only, sync, read `bd show <id> --json`, then run `bd --actor "<actor>" update <id> --if-assignee "<old>" --if-status in_progress --if-revision <revision> -a "<actor>" --append-notes "Owner approved recovery from <old> to <actor>"`. If refused, stop. Confirm that you are the assignee, then sync again. From then on, every session resumes as `<actor>`, whatever older notes say.

**Before leaving any session**, run `bd sync --remote origin` after the last issue change, including notes, new bugs and open PR handoffs. Report any unsynced changes.

Never use `bd reclaim`, `--force`, `bd init`, `bd sync --yes` or `bd dolt push --force`. Avoid interactive `bd edit`.
