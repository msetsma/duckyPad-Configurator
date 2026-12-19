# Archive

History of finished work, moved out of the live docs on 2026-12-03 so that agents do not load it by default. Nothing here is current guidance: module names, line numbers and step notes describe the code at the time they were written. The live docs are indexed in [../README.md](../README.md). Read a file here only when a task needs that history; `git log -S "<text>"` also finds when something changed.

Bugs and features had B and F numbers until 2026-12-19. Old code tags, tests and commits still use them; look them up here, or with `bd search B71` when the item is still open. New work has only a beads ID.

| File | What it holds |
|---|---|
| [tech-debt-fixed.md](tech-debt-fixed.md) | Every fixed, closed or accepted bug with a B number, the resolved structural debt, the old test-gap map and the finished refactor order (steps 1 to 8 and L) |
| [features-shipped.md](features-shipped.md) | Shipped features with an F number (F4, F8, and F10 onwards) |
| [parallel-wave-2026-12-07-decisions.md](parallel-wave-2026-12-07-decisions.md) | Decisions the agents made, with reasons, while the owner was away during the 2026-12-07 wave (F2 slices 4.3 to 4.7, F13 `push`) |
| [parallel-wave-2026-12-07b-decisions.md](parallel-wave-2026-12-07b-decisions.md) | Decisions of the second 2026-12-07 wave, one section per slice (F2 slice 4.8, local Save, and others) |
| [agent-text-ablation-2026-12-10.md](agent-text-ablation-2026-12-10.md) | Audit of the agent-facing text, the checks that replaced it, and the blinded ablation eval that pruned the rest |
| [step7-ui-split-plan.md](step7-ui-split-plan.md) | Step 7 (UI split) plan, slices 7.1 to 7.12, done |
| [step-l-layered-layout-plan.md](step-l-layered-layout-plan.md) | Step L (layered `src/dpconfig/` package) plan, slices L0 to L6, done |
| [plan-v5-release.md](plan-v5-release.md) | The PR plan for the work before the first `v5` tag (F21, F22, R11, R12), done; its release checks moved to [../testing.md](../testing.md#release-checks) |
| [step8-concurrency-plan.md](step8-concurrency-plan.md) | Step 8 (concurrency, B11 and B20) plan, slices 8.1 to 8.6, done; its §6 known limits are summarised in the B11 row of [tech-debt-fixed.md](tech-debt-fixed.md) |
| [plan-f8-offline-save-deploy.md](plan-f8-offline-save-deploy.md) | F8 design and step plan: the local pad copy, Connect, Save and Deploy, marks, owner decisions of 2026-12-15, done |
| [plan-f24-ux-overhaul.md](plan-f24-ux-overhaul.md) | F24 plan, the UX overhaul: design steps and PRs, done |
| `<doc>-history.md` | History paragraphs cut from one live doc: [architecture](architecture-history.md), [build-and-release](build-and-release-history.md), [data-model](data-model-history.md), [device-protocol](device-protocol-history.md), [duckyscript-compiler](duckyscript-compiler-history.md), [user-flows](user-flows-history.md), [docs README](README-history.md), [repo README](repo-readme-history.md), [tests README](tests-readme-history.md) |
