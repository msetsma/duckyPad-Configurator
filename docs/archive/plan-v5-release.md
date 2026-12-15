# Plan: the work before the first `v5` tag (F21, F22, R11, R12)

Goal: finish what [roadmap.md](../roadmap.md) §1 lists as owed before the first `v5` tag. That is F21 Save preview, F22 key clipboard and snippets, R11 shots in CI, and the rest of R12, the UI test suite. Each part is a small PR that lands on its own and carries its own evidence.

The implementation landed in #236, #237, #238, #239 and #235. The PR sections below preserve the original plan and acceptance criteria. Their checkboxes do not track the release.

## First alpha review

The proposed first tag is `v5.0.0-alpha.1`. The release checker rejects the original `5.0.0-alpha.0` placeholder. The version change prepares the build. The owner controls tagging and publication.

- Review the light and dark screenshots for Save preview and Snippets. Removed profiles come first. Save and Cancel stay visible while the lists scroll, including at 200% zoom. The snippet removal prompt puts focus on Cancel.
- Run the [local checks](../../tests/README.md#local-checks-before-pushing) and [build packages](../../app/README.md#release-packages) on the candidate commit for each OS before tagging. Actions is disabled, so a tag no longer creates a draft. Check the installers and match the [install notes](../../app/release-notes.md) to the actual signing status.
- On a test pad with a separate backup, edit a profile, open Save preview and cancel. Check that the target is unchanged and the edits remain. Save again, confirm and reopen to verify the result. The [device checklist](../device-test-session.md) tracks the wider hardware checks.
- After tagging, create the draft manually and review its assets, checksums and updater manifest before publishing. A live update needs a published target and an older installed build.

## What changes

- **F21:** before Save writes, a dialog lists the profiles that Save adds, changes, and removes on the target. Cancel stops the Save before the device backup and the sync.
- **F22:** you can copy a key (its look and its scripts) and paste it into another slot, in the same profile or another one. A small snippet library keeps keys that you save, and it survives a restart.
- **R11:** a CI job renders `pnpm shots --app` on each PR that touches `app/` and uploads the PNGs as an artifact.
- **R12:** the Playwright suite covers every flow, F21 and F22 included, and runs on every PR in the quick tier.

## PRs in landing order

| PR | Title | Depends on | Branch from | Owner review before merge |
|---|---|---|---|---|
| P0 | refactor: split `protocol.py` and `editor.py` under 800 lines | none | `master` | no |
| F21a | feat(save): a preview hook in `save_flow` (no UI yet) | none | `master` | no |
| F22a | feat(domain): copy and paste a key, pure | none | `master` | no |
| R12a | test(e2e): audit the suite against the flow list, fix flakes | none | `master` | no |
| R11 | ci: shots artifact on app PRs | none (merge waits for R12b) | `master` | yes, merge with R12b |
| F21b | feat(app): the Save preview dialog | P0, F21a | `master` after both | **yes** (new interaction) |
| F22b | feat(core): copy and paste key commands | P0, F22a | `master` after both | no |
| F22c | feat(app): copy and paste keys in the page | F22b | `master` after F22b | **yes** (new interaction) |
| F22d | feat(core): the snippet library | F22b | `master` after F22b | no |
| F22e | feat(app): the snippet library in the page | F22c, F22d | `master` after both | **yes** (new interaction) |
| R12b | ci: Playwright in the quick tier | F21b, F22c, F22e, R12a | `master` after all four | yes (CI change at the release, D21) |

No PR stacks on another branch. Each one branches from `master` after its dependencies have merged.

## Dependency graph and parallel waves

```mermaid
flowchart LR
    subgraph W1["Wave 1: start now, side by side"]
        P0["P0 split protocol.py, editor.py"]
        F21a["F21a save_flow preview hook"]
        F22a["F22a domain copy/paste"]
        R12a["R12a e2e audit + flakes"]
        R11["R11 shots job (open, hold merge)"]
    end
    P0 --> F21b["F21b Save preview dialog"]
    F21a --> F21b
    P0 --> F22b["F22b core copy/paste commands"]
    F22a --> F22b
    F22b --> F22c["F22c page copy/paste"]
    F22b --> F22d["F22d core snippets"]
    F22c --> F22e["F22e page snippets"]
    F22d --> F22e
    F21b --> R12b["R12b Playwright in quick tier"]
    F22e --> R12b
    F22c --> R12b
    R12a --> R12b
    R12b --> TAG["first v5 tag (owner)"]
    R11 --> TAG
```

| Wave | Runs in parallel | Why these can run together |
|---|---|---|
| 1 | P0, F21a, F22a, R12a, R11 | No two of them edit the same file. |
| 2 | F21b, F22b | Both edit `protocol.py` and the generated TypeScript file, but in different records. The PR that merges second rebases and runs the generator again. |
| 3 | F22c, F22d | F22c edits the page. F22d edits the core. They share only `COVERAGE.md` and the generated file. |
| 4 | F22e | It needs both F22c and F22d. |
| 5 | R12b, then the merge of R11 | Both are CI changes that D21 holds until the release. |

### Files that more than one PR edits

Each PR owns its own new files. The shared files below are the only places where parallel PRs can conflict.

| File | PRs | How to handle it |
|---|---|---|
| `src/dpconfig/entrypoints/core_process/protocol.py` | F21b, F22b, F22d | Each PR adds to a different record. Rebase, then run `uv --directory src run python -m dpconfig.entrypoints.core_process.ts_types`. |
| `app/src/generated/core-protocol.ts` | F21b, F22b, F22d | Never merge it by hand. Generate it again after the rebase. `tests/core_process/test_ts_types.py` fails if it is stale. |
| `app/e2e/COVERAGE.md` | R12a, F21b, F22c, F22e | Each PR appends its own rows. |
| `app/src/transport/fake.ts` | F21b, F22c, F22e | Each flow goes in its own `fake-*.ts` file. `fake.ts` gets one dispatch line per command. |
| `docs/roadmap.md` | F21b, F22e | Only the last PR of a feature edits the F18 row. |
| `.github/workflows/app.yml`, `AGENTS.md` | R12b only | R11 adds a new workflow file and does not edit these two files. |

## Owner decisions (2026-12-12)

1. **F21b: the preview comes after the B4 profile-delete question.** The B4 question stays as it is, so the order of Save's questions does not change. A Save that deletes a profile mentions the delete twice.
2. **F21b: the preview shows profile names in three lists** (added, changed, removed), plus one line when files outside the profile folders change. `save_changes` already gives this. A per-key list is not in this plan.
3. **F21b: the preview is a setting, on by default.** The page stores the choice as it stores the backup count (`app/src/backupKeep.ts`). The core holds it in `AppSettings.save_preview`. When the setting is off, Save asks no preview question.
4. **F22b: a paste into a slot that holds a key replaces that key.** `undo_key_edit` brings the old key back (a new `KeyUndo.kind`, `paste`).
5. **F22b: the clipboard is in-app only.** The core holds the copied key in `Session`. Nothing goes on the OS clipboard.
6. **F22d: a snippet is a whole key** (its look and both scripts). Each snippet is one JSON file under `<app data>/snippets/`, read with a Pydantic model. Snippets work on both models, because scripts are text. A paste runs the normal script check.

## P0. refactor: split `protocol.py` and `editor.py` under 800 lines

- [ ] **Depends on:** nothing.
- [ ] **Files:** `src/dpconfig/entrypoints/core_process/protocol.py` (800 lines today), `editor.py` (794 lines today), new sibling modules (for example `save_records.py` for `SaveStep`, `SaveResult`, and `SaveStepName`, and a module for the state-view building in `editor.py`), the imports in `core_process/*.py`, and `ts_types.py` only if it must walk a second module.
- [ ] **Change:** move records and helpers out so that each file is at most about 700 lines. `protocol.__all__` keeps every name, so callers and the generator see no change. The reason for this PR: any line that F21b or F22b adds to either file would fail the 800-line gate.
- [ ] **Result:** no behaviour changes. The generated `app/src/generated/core-protocol.ts` is byte-identical.
- [ ] **Unit:** `uv run python -m pytest -n auto` passes. `test_ts_types.py` passes with no change to the generated file. `git diff --stat tests/fixtures` is empty.
- [ ] **Live:** `tests/core_process/test_end_to_end.py` drives the real core process over stdio and passes. Record `core-protocol.ts` before and after, and check that `git diff --exit-code app/src/generated/` exits with 0.
- [ ] **Perf:** not applicable. Only imports move.

## F21a. feat(save): a preview hook in `save_flow` (no UI yet)

- [ ] **Depends on:** nothing.
- [ ] **Files:** `src/dpconfig/service_layer/ui_ports.py` (`SaveDeps`), `src/dpconfig/service_layer/save_flow.py` (`_sync_to_target`), and tests under `tests/services/` next to the existing `save_flow` tests.
- [ ] **Change:** add `SaveDeps.preview: Callable[[SaveChanges], bool]`, which accepts by default. `_sync_to_target` calls it with `save_changes(plan)` on the final plan, after `ask_stale_key_files` plans again and before `_same_target` and `back_up_device`. If it returns False, the status is `Save cancelled` and nothing is written to the target. `cli/push.py` keeps the default, so `push` does not change.
- [ ] **Result:** no visible change yet. No caller passes a preview.
- [ ] **Unit:** new tests check four things. The hook sees the plan after a stale-key change. A False answer writes nothing on the target and makes no device backup. The default changes no dialog order, and the existing dialog-order tests pass unchanged. `push` runs as before.
- [ ] **Live:** the real core over stdio (the `test_end_to_end.py` pattern) opens a temporary copy of a fixture folder, edits a key, and Saves. Run it once on `master` and once on the branch. The questions, the replies, and the written tree must be identical. Never run `push`, because it writes to a pad.
- [ ] **Perf:** `save_changes` reads the plan, and `SaveFeedback` already runs it once per Save. Measure Save to a local folder of the largest fixture tree five times on `master` and five times on the branch. Fail if the median grows by more than 5%.

## F22a. feat(domain): copy and paste a key, pure

- [ ] **Depends on:** nothing.
- [ ] **Files:** a new `src/dpconfig/domain/key_clip.py` and `tests/profile/test_key_clip.py`. Read `domain/duck_objs.py` and `key_slots.py`, and change them only if a missing accessor makes it necessary.
- [ ] **Change:** add a frozen `KeyClip` that holds a key's name lines, colour, options, and press and release scripts. Add `copy_key(profile, slot) -> KeyClip` and `paste_key(profile, slot, clip) -> profile`, which returns a new profile and never changes its argument. Paste refuses a slot that the model does not have, and also an encoder slot whose rules differ (`key_slots`).
- [ ] **Result:** no visible change yet.
- [ ] **Unit:** round trips within a profile, across profiles, and from a Pro to a 2020 key number (`KeyView.number`). A paste over an existing key replaces all of its files, so no old `key<n>_release.txt` stays behind (the B4 stale-key case). The input object is unchanged after a paste.
- [ ] **Live:** a test script loads a real fixture tree with `profile_store.load_tree`, pastes a key, writes the tree with Save's writer to a temporary folder, and runs the compiler on it. The pasted key compiles to the same bytecode as the source key.
- [ ] **Perf:** not applicable.

## R12a. test(e2e): audit the suite against the flow list, fix flakes

- [ ] **Depends on:** nothing.
- [ ] **Files:** `app/e2e/*.spec.ts`, `app/e2e/COVERAGE.md`, and `app/src/transport/fake-*.ts` only where a missing flow needs it.
- [ ] **Change:** compare every flow in the audit's §3.2 and §3.3 (`git show 20eaf33^:docs/ui-redesign/README.md`) with `COVERAGE.md`. Add a spec for any flow that has no row. Fix each spec that fails in the repeat run below.
- [ ] **Result:** `COVERAGE.md` lists every flow that the fake core can drive. The "Not testable" table lists only flows that are not built or that need a real pad.
- [ ] **Unit:** `pnpm typecheck && pnpm depcruise && pnpm test` pass in `app/`.
- [ ] **Live:** `pnpm e2e --repeat-each=5` passes with no flaky test, on Windows locally and on Linux through a manual `workflow_dispatch` run of `app.yml`. Attach both results to the PR.
- [ ] **Perf:** record the wall time of one `pnpm e2e` run on the Linux runner. R12b uses that number to size the quick tier.

## R11. ci: shots artifact on app PRs

- [ ] **Depends on:** nothing to build. The merge waits for R12b, because D21 allows no UI job in CI before the release.
- [ ] **Files:** a new `.github/workflows/app-shots.yml`. Edit `app/shots/*` only if a scene fails on Linux.
- [ ] **Change:** on a `pull_request` that touches `app/**`, install Chromium, run `pnpm shots --app`, and upload `app/shots-out/` with `actions/upload-artifact`. There is no pixel comparison, because renders differ between operating systems.
- [ ] **Result:** each app PR has a `shots` artifact with the light and dark PNGs.
- [ ] **Unit:** `actionlint` passes on the new file.
- [ ] **Live:** the PR's own run shows the artifact. Download it and open three scenes.
- [ ] **Perf:** record the job's wall time. Fail the review if it takes longer than the quick tier.

## F21b. feat(app): the Save preview dialog

- [ ] **Depends on:** P0 and F21a. Owner decisions 1 to 3 apply.
- [ ] **Files:**
  - Core: `protocol.py` (or its P0 sibling) gets a new `QuestionKind.SAVE_PREVIEW`, its `NO_ANSWER` value (False), a `SavePreview` record (`added`, `changed`, `removed`, `other`), `Question.preview: SavePreview | None`, and `AppSettings.save_preview: bool` (True at start). `core_process/records.py` gets a `SetSavePreview` command, handled next to `set_backup_keep` in `core_process/operations.py`. `core_process/bridge.py` gets `ask_save_preview`. `operations.Operations` passes it to Save as `SaveDeps.preview` only while `save_preview` is on. `docs/f2-new-ui/core-protocol.md` documents both.
  - Generated: `app/src/generated/core-protocol.ts`.
  - Page: `app/src/QuestionDialog.tsx`, or a new `SavePreviewDialog.tsx` that it calls, `app/src/styles.css`, a new `app/src/savePreview.ts` that stores the setting the way `backupKeep.ts` does, `app/src/SettingsDialog.tsx`, and `app/src/Settings.test.tsx`.
  - Fake core: `app/src/transport/fake-save.ts`, plus a new recording `app/src/transport/contract/save_folder_*.json` from `tests/core_process/test_fake_contract.py`.
  - Tests: `tests/core_process/test_bridge.py`, `test_operations.py`, a new `app/e2e/save-preview.spec.ts`, the specs that Save and now meet one more question (`save.spec.ts`, `core-loop.spec.ts`, `connect.spec.ts`), and `app/src/Save.test.tsx`.
  - Records: `app/e2e/COVERAGE.md` and the F18 row in `docs/roadmap.md`.
- [ ] **Change:** the core sends the preview as a question. The page shows the three lists. **Save** is a danger button when `removed` is not empty. Cancel ends the Save with `Save cancelled`. When no UI answers, the answer is False (D17). **Show Save preview** in Settings is on by default. When it is off, Save asks no preview question.
- [ ] **Result:** Save on a folder with one renamed profile and one removed profile shows both of them before anything is written. Cancel leaves the target unchanged.
- [ ] **Unit:** the Python tests above pass, including a Save with `save_preview` off that asks the same questions as `master`. `contract.test.ts` replays the new recording against the fake core. Vitest covers the dialog's three lists, the danger state, and the setting, which must persist after a reload and reach the core.
- [ ] **Live:** the real core over stdio (the `test_end_to_end.py` pattern) runs a Save to a temporary folder. It answers the preview once with Cancel and once with OK, and checks the target tree after each answer. The owner also runs `pnpm tauri dev` on a copy of a profile folder, and never on a pad.
- [ ] **Perf:** the F21a measurement stays within its limit with the question answered at once.

## F22b. feat(core): copy and paste key commands

- [ ] **Depends on:** P0 and F22a. Owner decisions 4 and 5 apply.
- [ ] **Files:** `core_process/records.py` (new `CopyKey` and `PasteKey` commands), `protocol.py` (`State.clipboard: KeyClipView | None`, and `KeyUndo.kind` gains `paste`), a new `core_process/key_clipboard.py` that holds the command handlers so that `editor.py` stays under the limit, `core_process/key_undo.py`, the clipboard field on `Session` (no module global), the generated TypeScript file, `docs/f2-new-ui/core-protocol.md`, and the tests `tests/core_process/test_key_clipboard.py` and `test_editor.py`.
- [ ] **Change:** `copy_key` stores a `KeyClip` from the selected profile in the session. `paste_key` writes the clip into a slot of the selected profile through F22a, marks the session unsaved, and sets `key_undo`. Both commands are refused while an operation runs, as every other edit is.
- [ ] **Result:** a client that sends these commands sees the pasted key in `State.profile.keys` and `unsaved: true`.
- [ ] **Unit:** copy, then change the profile, then paste. Paste over a key, then undo. Paste with an empty clipboard is refused with an error code. Paste into a slot that the model does not have is refused.
- [ ] **Live:** the real core over stdio loads a fixture folder, copies a key, pastes it into another profile, saves to a temporary folder, and compiles the result.
- [ ] **Perf:** not applicable. The commands run once per click.

## F22c. feat(app): copy and paste keys in the page

- [ ] **Depends on:** F22b.
- [ ] **Files:** `app/src/ProfileGrid.tsx`, `app/src/Inspector.tsx`, `app/src/shortcuts.ts`, `app/src/ShortcutSheet.tsx`, `app/src/commands.ts` (palette entries), `app/src/styles.css`, a new `app/src/transport/fake-key-clipboard.ts` with its dispatch line in `fake.ts`, a contract recording, a new `app/e2e/key-clipboard.spec.ts`, Vitest files next to the components, and `app/e2e/COVERAGE.md`.
- [ ] **Change:** Ctrl+C and Ctrl+V on the selected key (Cmd on macOS), **Copy key** and **Paste key** in the inspector and the palette, and an undo that says what the paste replaced. A text field or the script editor keeps its own copy and paste.
- [ ] **Result:** you copy key 3 of profile A, select profile B, select an empty slot, and paste. The key appears with its colour and both scripts, and Ctrl+Z removes it.
- [ ] **Unit:** Vitest covers the shortcuts, which must not fire inside the CodeMirror editor or a text input, and the disabled state of **Paste key**.
- [ ] **Live:** `key-clipboard.spec.ts` passes against the fake core, and the contract replay ties the fake to the real core. The owner checks the flow in `pnpm tauri dev` on a copy of a folder.
- [ ] **Perf:** not applicable.

## F22d. feat(core): the snippet library

- [ ] **Depends on:** F22b. Owner decision 6 applies.
- [ ] **Files:** a new `src/dpconfig/adapters/snippet_store.py` (the file I/O, with a Pydantic model at the boundary), a new `core_process/snippets.py` (the `SaveSnippet`, `InsertSnippet`, `RemoveSnippet`, and `RenameSnippet` handlers), `records.py`, `protocol.py` (`State.snippets`), the generated TypeScript file, `docs/f2-new-ui/core-protocol.md`, and the tests.
- [ ] **Change:** save the clipboard or a selected key as a named snippet, and insert a snippet into a slot through the same paste path as F22b. A corrupt snippet file is skipped with a warning in the log, and the library never fails a load.
- [ ] **Result:** snippets survive a core restart.
- [ ] **Unit:** round trip through the store, a corrupt file, a name collision, and an insert with undo.
- [ ] **Live:** the real core saves a snippet, exits, starts again on the same app-data folder, and inserts the snippet.
- [ ] **Perf:** the core start time with 200 snippets stays within 50 ms of the start time with none (five runs each, median).

## F22e. feat(app): the snippet library in the page

- [ ] **Depends on:** F22c and F22d.
- [ ] **Files:** a new `app/src/SnippetLibrary.tsx` (a panel or an inspector tab, as the owner picks in review), `app/src/commands.ts`, `app/src/styles.css`, a new `app/src/transport/fake-snippets.ts`, a contract recording, a new `app/e2e/snippets.spec.ts`, `app/e2e/COVERAGE.md`, the F18 row in `docs/roadmap.md`, and `app/shots/scenes.spec.ts` (one new scene).
- [ ] **Change:** list, save, insert, rename, and remove snippets.
- [ ] **Result:** you save a key as a snippet, then insert it into another profile.
- [ ] **Unit:** Vitest covers the panel.
- [ ] **Live:** `app/e2e/snippets.spec.ts` passes against the fake core. The owner checks the flow in `pnpm tauri dev`.
- [ ] **Perf:** not applicable.

## R12b. ci: Playwright in the quick tier

- [ ] **Depends on:** F21b, F22c, F22e, and R12a.
- [ ] **Files:** `.github/workflows/app.yml` (a Playwright step in the `quick` job, using the same steps as the full tier), `AGENTS.md` (the line "PR CI runs only the quick Linux tier" now also names Playwright and the shots job), and the F18 row in `docs/roadmap.md` (R11 and R12 done).
- [ ] **Change:** every PR that touches `app/` runs the e2e suite on Linux.
- [ ] **Result:** a PR that breaks a flow fails CI.
- [ ] **Unit:** `actionlint` passes.
- [ ] **Live:** the PR's own run shows the Playwright step green. A throwaway commit on the branch that breaks one spec makes it red. Revert that commit before the merge.
- [ ] **Perf:** the quick tier's wall time with Playwright, compared with the R12a number. Fail the review if it is more than 10 minutes.

## What stays unproven

- No PR in this plan Saves to a real pad. Save to a device uses the same `save_flow` path as a folder, and the F21 preview runs before any device write. A device run of the preview is owed with the release's device checklist.
- `pnpm tauri dev` checks need a person at the window. The agents prove the page against the fake core and prove the core over stdio. The contract recordings tie the two together.
- R11's shots are not compared pixel by pixel.
