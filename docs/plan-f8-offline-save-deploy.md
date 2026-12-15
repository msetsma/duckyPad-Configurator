# Plan: F8, edit and save offline; Save writes a local copy, Deploy writes the device

Goal: the owner edits and saves profiles with no duckyPad plugged in. Save writes a local copy of a pad's profiles on the computer. A separate **Deploy** writes that copy to the pad. Every rule that guards the pad's data today stays, in one place. See the F8 row in [roadmap.md](roadmap.md).

This plan is a checklist. Nothing in it runs until the owner says go.

**F24 waits for this design.** F24's step D3 (the prototypes) needs to know where Save and Deploy sit and what the status bar shows; F24's step B1 waits for F8 to be merged. The section [What F24 gets from this design](#what-f24-gets-from-this-design) is the part D3 reads.

## Owner decisions (2026-12-15)

| Question | Decision |
|---|---|
| Where the local copy lives | A dot folder in the user's home: `~/.duckypad_config/`. Settings can move it; the default stays the home folder. |
| How copies map to pads | One library per pad. A pad is its model and serial number. Sharing a profile with another pad is an explicit copy. |
| What Connect does when the pad and its copy differ | Ask only when the pad was changed since the last Deploy. Otherwise open the copy. |
| Where the "Delete profiles?" question (B4) is asked | Only at Deploy. Save to a pad's copy deletes without asking. An opened folder that is not a pad's copy keeps today's question. |
| What the app shows at launch | It reopens the copy edited last, offline. |
| Deploy with edits not saved yet | One click: Deploy saves the copy first, then writes the pad. |
| Which marks profiles and keys show | A mark on each profile and key that differs from the saved copy. "Not deployed" is one line in the status bar. |
| A pad never connected to this computer | "New pad copy" asks the model and a name and makes an empty copy. Its first Connect links it to the pad. |

## What changes

- Save writes the open pad copy under `~/.duckypad_config/pads/`. It never touches a pad and needs no pad.
- Deploy writes the open copy to its pad. Deploy is today's Save to a device, reached through F13's `push`, so every guard runs as it does today.
- Connect identifies the pad, opens its copy and compares the two. It asks only when the pad was changed elsewhere since the last Deploy.
- Launch reopens the last copy. Editing works with no pad.
- Each profile and key that differs from the saved copy shows a mark. The status bar says whether the pad has the saved copy.
- "Open folder" stays as today: Save writes the opened folder in place, with today's questions. An opened folder has no Deploy.

The 2020 (HID) and the Pro (MSC), the backups and their retention, Import and Export, the user header, the stdlib, the encoders, the expansion modules and the update checks keep working on every platform. The bytes Deploy writes to a pad are the bytes Save writes today for the same model; `tests/fixtures/` does not change.

## Design

### 1. Where the copy lives

```
~/.duckypad_config/                 library root (Settings: "Profile library folder")
  pads/
    pro-1A2B3C4D/                   one folder per pad: <model>-<serial, 8 hex digits>
      pad.json                      the pad record (below)
      profile_info.txt
      user_header.txt
      profile_Work/config.txt, key1.txt, key1.dsb, ...
    2020-00C0FFEE/ ...
    new-3/                          a "New pad copy" not linked to a pad yet
  last_open.json                    the copy to reopen at launch
```

- `~` is `Path.home()`: `C:\Users\<name>\.duckypad_config` on Windows, `/Users/<name>/.duckypad_config` on macOS, `/home/<name>/.duckypad_config` on Linux. It is not the app-data folder (`%APPDATA%\dekuNukem\duckypad_config\`), which keeps `profile_backups/`, `hid_dump/`, `logs/` and the lock.
- A copy is a normal profile tree in its own pad's layout (the 2020 layout for a 2020), so Open folder, `push`, the MCP server (F11) and git (F5) can read it as they read any tree.
- Settings "Profile library folder" changes the root. The page stores it and gives it to the core at every start, as it does "Backups to keep". Changing it moves and deletes nothing: the old root stays on disk, and the pad list shows the new root's copies.
- `pad.json` is the pad record, read and written through a Pydantic model (an external boundary). Fields: `schema` (1), `model` (`pro` or `2020`), `serial` (8 hex digits, or null for a copy not linked yet), `name` (the user's name for the pad, default "duckyPad Pro" or "duckyPad 2020"), and `last_deploy` (below). It is written to a temporary file and renamed over the old one, so a crash leaves the old record or the new one.
- The sync never touches `pad.json`: it is not a whitelisted name (`sync_plan.is_duckypad_file`), so Save never deletes it and Deploy never copies it to a pad.
- A `pad.json` that does not parse is never rewritten or deleted. The pad list shows the copy as unreadable, and Connect treats it as "pad changed" (§3), so the owner decides.

### 2. How a pad is matched to its copy

- The key is the model and the full 32-bit serial from the HID info reply (bytes 7 to 10, `device_model.DuckyPadDevice`). Both models send it. The Pro's drive label holds only its low 16 bits (B45), so the label is never the key.
- Connect looks for `pads/<model>-<serial>/`. When there is none and copies of the same model are not linked yet ("New pad copy"), Connect asks "Use <copy name> for this duckyPad?" with each unlinked copy and "Make a new copy from the duckyPad". A copy is linked by writing the serial into its `pad.json` and renaming its folder.
- With no copy and no unlinked copy, Connect makes the copy from the pad (§3, case A).
- Two Pros whose serials share the low 16 bits keep today's risk at Deploy (B45: the drive lookup by label may find the other one). F8 does not change it; `_same_target` (B189) still stops a Save whose drive moved.

### 3. What Connect does

Connect runs as today up to the loaded device tree: scan, firmware gate, the Pro's drive or the 2020's card dump, `load_tree`, the load report. It then compares that tree with the copy instead of making it the editor's model.

Three snapshots are compared, each a `model_snapshot.ModelSnapshot` (the model as Save would write it, so line endings and file order do not count):

- **P**, the pad as loaded now;
- **C**, the copy as last saved;
- **L**, the pad as the last Deploy left it, kept in `pad.json` as `last_deploy`: a digest of the whole snapshot, a digest per profile and of the user header, the time, and the backup the Deploy wrote. A digest is SHA-256 over a canonical JSON of the snapshot (`model_digest`, a new domain module).

| Case | Condition | What Connect does |
|---|---|---|
| A. No copy | no folder for this pad, no unlinked copy chosen | Make the copy from P (Save's local write into the new folder), set L to P, open it. Status: "On the pad". |
| B. Same | P equals C | Open the copy. Status: "On the pad". |
| C. Copy ahead | P equals L, C differs | Open the copy. Status: "Not deployed (N profiles)". |
| D. Pad changed | P differs from L and from C, or L is unknown | Ask (below). |

Case D asks "The duckyPad was changed since your last Deploy", with the profiles changed on the pad, only on the pad, only in the copy and changed in the copy (each list cut at 12, as the other Save questions), and three answers:

- **Use the duckyPad's profiles**: Save P into the copy. That is a local Save, so the copy's old state goes to `profile_backups/<backup>_device_before_save/` first (§6.6 of [user-flows.md](user-flows.md)). Then set L to P and open the copy.
- **Keep my copy**: open the copy. L stays, so Deploy warns again (§4).
- **Cancel** (the default): nothing changes. The previous copy stays open, as a failed Connect restores the previous target today (B6).

L is unknown after a Deploy that stopped after its sync started (§4), and for an unreadable `pad.json`.

The pad's load report (B4) is kept for the next Deploy: paths the app does not read stay on the pad, protected. They are not in the copy, as they are not in a backup today. Deploy loads the pad again and protects them again (§4).

Unsaved edits: when Connect opens the copy that is already open, the editor keeps its model and its unsaved edits, and Connect asks nothing about them. When Connect would open another copy, or case D's "Use the duckyPad's profiles" would replace the open one, it asks "Connect without saving?" first, as today (B142).

### 4. What Deploy does

Deploy writes the open copy to its pad. It is F13's `push` with the core's ports, so the data-loss rules stay in `save_flow` and run once, in the same order as today.

1. The flush runs, as before every operation.
2. With unsaved edits: Save the copy (§5). A Save that fails or is cancelled stops Deploy before the pad.
3. Wait for a running stdlib fetch (`startup_checks.finish_stdlib_fetch`), as every operation that compiles for a save does.
4. Prepare (the first stage of `push`): load the copy (its load report must be empty; the app wrote it, so anything left out is shown as an error and stops Deploy), then Connect with the scan limited to the copy's model and serial. No match: "Connect <pad name> to deploy." and nothing is written. The firmware gate runs at every Deploy, so a Deploy after a firmware flash checks the new firmware (this lifts the `NOT_SAVABLE_TEXT` block of [user-flows.md §12](user-flows.md) for Deploy). The pad's tree loads with its load report, so its skipped paths stay protected (B4, §6.4).
5. Pad check: if the pad as loaded differs from L, the Save preview gets a first section, "Changed on the duckyPad since your last Deploy; Deploy replaces these, and the device backup keeps them", listing the profiles.
6. Write (the second stage of `push`), that is `save_flow.save_click` on the pad with the copy as the model and the selected profile as `profile_name`. In order: linked folders and files (B108, B110), too many profiles (B103), long names (B105), non-ASCII names (B180), untrimmed names (B120), dropped keys (B69), compile and the new backup, the once-per-load notice (B4), `_ready_target` (B18, B175), the plan, the Save preview (F21), "Delete profiles?" (§6.5), "Delete old key files?" (§6.7), `_same_target` (B189), the device backup (§6.6), the sync, eject and reboot or reboot and mirror refresh, the switch to the profile, "Done!", the backup prune (F10).
7. After "Done!": write L (the copy's snapshot digests, the time, the backup name) to `pad.json`. Status: "On the pad".
8. A Deploy that stops before the sync leaves L as it was. A Deploy that stops after the sync started sets L to unknown (`last_deploy.state: interrupted`), so the next Connect asks (case D). This is the copy-side twin of B144.
9. The editor stays on the copy. Deploy never loads the pad into the editor.

The core answers each question through its bridge (the page asks the owner), where the CLI's headless ports refuse them without `--yes`. So `push` takes its UI ports as an argument (step S2) and the CLI passes its headless ones unchanged.

Deploy is enabled when a pad copy is open and its pad is connected. It is not offered for an opened folder: to send one to a pad, Import it into a pad copy, or use `push` from the command line.

Cost: Deploy scans and loads the pad again, so on a 2020 it dumps the card again (the MD5 cache of `scan_md5` skips unchanged files). Reading the pad at Deploy, not reusing the tree from Connect, is deliberate: the plan then compares with the pad as it is, not as it was. S3 measures the 2020 Deploy time on the fake and S4 on the owner's pad; if it is too slow, reuse the Connect tree only while the pad stayed connected, as a later change.

### 5. What Save does

Save writes the editor's model into the open copy: `save_flow.save_click` with a local-folder target (§3 of [user-flows.md](user-flows.md)). It runs with or without a pad.

- Every check before the write stays: linked folders and files, profile count, names, dropped keys for a 2020 copy (B69), compile, the new backup in `profile_backups/`, the plan, the stale key files question (§6.7), the folder backup (§6.6).
- "Delete profiles?" (§6.5) is not asked for a pad copy (owner decision). The folder backup before every Save keeps the copy's old profiles.
- The Save preview (F21) is not shown for a pad copy; it moves to Deploy. Settings "Show Save preview" becomes "Show Deploy preview". An opened folder keeps today's preview and questions.
- No eject, reboot, mirror refresh or profile switch: there is no pad in a local Save.
- After a Save: C changes, the unsaved marks clear, and the status bar's Deploy line counts the profiles that now differ from L.
- Ctrl+S is Save. Deploy has no single-key shortcut; it is in the command palette.

### 6. Copies and pads

- One copy per pad. The pad list (the More menu and the command palette until F24 B3 builds the device view) lists every copy in the library root with its name, model, serial (or "not linked") and the time of its last Deploy. Opening one asks "Open without saving?" when the open copy has unsaved edits.
- "New pad copy" asks the model (Pro or 2020) and a name, makes `pads/new-<n>/` with an empty tree and opens it.
- "Rename pad copy" changes `name` in `pad.json`; the folder keeps its model and serial.
- A profile goes to another pad's copy through today's Import and Export (a zip). Importing a Pro profile into a 2020 copy keeps today's rule: Save asks about the keys a 2020 has no slot for (B69: keys 16 to 20, the encoders and the expansion channels).

### 7. Marks and the status bar

- The core keeps C, the snapshot of the saved copy (it is `Session.saved` today). After each edit it compares the model with C per profile and per key and puts the result in the state: the names of the changed profiles and, per profile, the changed key slots.
- A profile is marked when no saved profile has its name (new or renamed), when its settings or any of its keys differ, or when its place in the list changed. A key slot is marked when its key differs from the saved one, also when it was added or removed (the empty slot then shows the mark). An edited user header marks the header editor's entry.
- Removed profiles have no row: the status bar count includes them ("1 removed").
- The status bar shows: the copy's name, whether its pad is connected, "N unsaved" (marked profiles plus removed ones plus the header), the Deploy line ("On the pad", "Not deployed (N profiles)", "Pad changed since last Deploy" or "Not deployed yet" for an unlinked copy), Save and Deploy.
- The close guard (B40) and Connect (B142) keep asking about unsaved edits. Saved but not deployed is not data at risk, so closing does not ask about it.

### 8. Launch

- The core reads `last_open.json` and opens that copy with no pad: the editor is ready, Deploy is disabled until its pad is connected. A missing or unreadable copy opens nothing and the empty screen shows the pad list with Connect and Open folder.
- Nothing scans or connects at launch; Connect stays one click.

### 9. What does not change

- The bytes written to a pad, the sync and its whitelist, the protected paths, the backups and their names, the backup prune, the firmware window, the compiler and its pin.
- Open folder, Import and Export, the user header and the stdlib.
- `push` from the command line: same options, same exit codes, same output.
- The MCP server never writes a pad, and no MCP tool starts Connect, Save or Deploy. A pad copy is a natural `--root` for it (F11); the rule that the app must not hold that folder open while an agent writes it ([mcp-server.md §5](mcp-server.md)) is F15's work.

## What F24 gets from this design

- **Save and Deploy sit together** where Save sits today, in the status bar, Save first. Deploy is the accent button only while the copy is not on the pad; Save is the accent button while there are unsaved edits. Nothing else sits next to them (firmware and flashing move to the device view, as F24 already plans).
- **The status bar shows**: the copy's name, the pad's connection, "N unsaved", the Deploy line of §7, Save and Deploy.
- **Marks**: a mark on each changed profile row and each changed key cap. D3 picks the mark's look.
- **The device view holds**: Connect, the pad list, New pad copy, Rename, Open folder, the library folder, firmware, flashing and backups.
- **Jobs**: J2 (Save) gets the target 1 click (Ctrl+S or Save; no preview for a pad copy). A new job, Deploy, gets 2 clicks (Deploy, then Deploy in the preview). D3 adds both to `tasks.spec.ts`.

## Steps

One docs step (this PR) and four build PRs.

| Step | What it delivers | Depends on | Owner gate |
|---|---|---|---|
| P0 | This plan, linked from the F8 row | | approve the plan |
| S1 | Pad copy store and model digests; no behaviour change | P0 | no |
| S2 | `push` split into prepare and write, with UI ports passed in; no behaviour change | P0 | no |
| S3 | Core: Save writes the copy, Connect opens it, Deploy writes the pad, launch reopens the copy | S1, S2 | yes |
| S4 | App: Deploy, marks, the status bar, the pad list, New pad copy, the library setting; the real Pro check | S3 | yes, plus a real Pro check |

```mermaid
flowchart LR
    P0 --> S1 --> S3
    P0 --> S2 --> S3
    S3 --> S4
    P0 --> F24D3["F24 D3 (prototypes)"]
    S4 --> F24B1["F24 B1"]
```

S1 and S2 can run side by side. S3 and S4 ship in the same release: after S3 alone, Save no longer reaches the pad.

## Checks every build PR runs

- TDD: each change starts with a failing test. Coverage of the new and changed modules is 80% or more.
- The goldens in `tests/fixtures/` do not change. A test proves that Deploy writes the same device tree as today's Save of the same model, for the Pro and the 2020 fakes.
- Every Save and Deploy question keeps a test that answers No (or gives no answer) and proves nothing reached the pad.
- `bash tools/pre-push`: Python, the app tests, Playwright with the fake backend, the light and dark screenshots, Rust. Every flow in `app/e2e/COVERAGE.md` keeps a passing spec.
- No PR connects, saves, pushes, deploys or flashes to a real pad, except the owner's check in S4.

## P0. docs: the F8 plan (this PR)

- [x] Files: `docs/plan-f8-offline-save-deploy.md`, `docs/roadmap.md` (the F8 row links the plan and records the decisions).
- [x] The owner answered the open questions on 2026-12-15 (table above).
- [ ] Owner approves the plan.

## S1. feat: pad copy store and model digests

- [ ] Depends on: P0.
- [ ] Files: `src/dpconfig/domain/model_digest.py` (digests of a `ModelSnapshot`, whole and per profile), `src/dpconfig/adapters/pad_copy_store.py` (library root, list, find by model and serial, create, link, rename, `pad.json` and `last_open.json` read and written atomically, Pydantic records), `src/dpconfig/service_layer/app_config.py` (the library root, default `Path.home() / '.duckypad_config'`), tests in `tests/`.
- [ ] Change: nothing calls the new code yet.
- [ ] Unit: equal models give equal digests, also with other line endings at the end of a script; any key, setting, name, order or header change gives another digest; `pad.json` round trip; a bad `pad.json` is reported and never rewritten; an interrupted write leaves the old record; the folder name of each model; link renames the folder; the sync whitelist leaves `pad.json` and `last_open.json` out (`sync_plan.is_duckypad_file`).

## S2. refactor: push with UI ports, in two stages

- [ ] Depends on: P0. Run the `python-review` skill first (a split and a refactor).
- [ ] Files: `src/dpconfig/entrypoints/cli/push.py`, `tests/cli/`.
- [ ] Change: `push(request, adapters, ui)` takes its dialogs, status and grid ports; the CLI passes today's headless ones. Split the body into `prepare` (load the folder, check the request, Connect, load the folder in the target's layout) and `write` (`save_flow.save_click`), and make `push` call both. If the core process cannot import from `entrypoints.cli` under the layer contract, move the two stages to `entrypoints/common` (or to `service_layer` if they fit its contract unchanged) and keep `cli.push` a thin caller.
- [ ] Result: the CLI behaves exactly as before.
- [ ] Unit: every existing `push` test passes unchanged; new tests run `prepare` and `write` with record fakes and a bridge-like dialog port that answers Yes and No.

## S3. feat(core): Save writes the copy, Connect opens it, Deploy writes the pad

- [ ] Depends on: S1, S2.
- [ ] Files: `src/dpconfig/service_layer/connect_flow.py`, a new `service_layer/deploy_flow.py`, `service_layer/save_flow.py` (no delete question and no preview for a pad copy), `service_layer/session.py` (the open copy, L), `entrypoints/core_process/operations.py`, `protocol.py`, `state_records.py`, `ts_types.py` and the generated page types, the fake backend, `docs/user-flows.md` (§2, §3, §6, a new Deploy section), `docs/architecture.md`, `docs/f2-new-ui/core-protocol.md`.
- [ ] Change: the core commands `deploy`, `open_pad_copy`, `new_pad_copy`, `rename_pad_copy` and `set_library_root`; the question `connect_diff`; the state fields for the open copy, the pad, the Deploy line and the marks of §7; launch reopens `last_open.json`. A minimal Deploy button next to Save in the page, so the app can reach the pad.
- [ ] Unit (core over its protocol, with record fakes): Connect cases A to D, each answer of D, an unlinked copy picked and not picked, Connect to the copy already open keeps unsaved edits, Connect to another copy asks first; Save with no pad, with a pad, never touches the pad; Save of a pad copy that removes a profile asks nothing and leaves it in the folder backup; Deploy with unsaved edits saves first and stops when that Save fails; Deploy with the wrong pad or none writes nothing; each Deploy question answered No writes nothing; Deploy after a flash runs the firmware gate; a Deploy that fails after its sync started makes the next Connect ask; the pad's skipped paths stay on the pad after a Deploy; L is written only after "Done!".
- [ ] Live: e2e specs with the fake backend for offline Save, Connect case D, and Deploy.
- [ ] Perf: the 2020 fake's Deploy time next to today's Save time.
- [ ] Owner review before merge.

## S4. feat(app): Deploy, marks and the status bar

- [ ] Depends on: S3.
- [ ] Files: `app/src/StatusBar.tsx`, `app/src/SaveButton.tsx` (and a Deploy button), `app/src/ProfileList.tsx`, `app/src/ProfileGrid.tsx`, `app/src/PadStage.tsx`, `app/src/MoreMenu.tsx`, `app/src/commands.ts`, `app/src/SettingsDialog.tsx`, `app/src/EmptyState.tsx`, `app/e2e/`, `app/e2e/COVERAGE.md`.
- [ ] Change: the Save and Deploy pair, the status bar of §7, the profile and key marks, the pad list, New pad copy, Rename pad copy, "Profile library folder" and "Show Deploy preview" in Settings, the `connect_diff` question, the empty screen with the pad list.
- [ ] Unit: Vitest for each mark rule, each Deploy line, the setting's storage and an unknown stored value.
- [ ] Live: e2e specs for marks appearing and clearing, the Deploy line after Save and after Deploy, the pad list, New pad copy, and the setting kept over a reload. Light and dark screenshots of the new status bar and marks.
- [ ] Perf: the state publish after an edit stays within 5% of today with 64 profiles of 20 keys each (the marks' comparison runs on every edit).
- [ ] Live, real device (the owner, because Deploy writes the pad): Connect the owner's Pro, check case A or B, edit offline, Save, Deploy, check the pad, then return the pad to its profile. Mac check on the linked Mac (the home folder and the dot folder).
- [ ] Records: move the F8 row from [roadmap.md](roadmap.md) to the archive; update F24's J2 target.

## What stays unproven

- Whether three-way compare at Connect asks at the right times on real use. The tests prove each case; only the owner's use shows whether case D comes up when it should not.
- The 2020 Deploy time on a real card. S3 measures the fake, and the S4 device check runs on the owner's Pro, so a real 2020 Deploy stays unchecked.
- Linux, deferred as for the rest of the app (D15).
- A library root on a synced folder (OneDrive, iCloud, Dropbox) or in git (F5): two computers can change one copy. F8 neither forbids nor handles it; F5 decides.
