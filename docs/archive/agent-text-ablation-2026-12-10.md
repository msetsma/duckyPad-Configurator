# Agent-text audit and ablation eval (2026-12-10)

What the agent-facing text was, which of it became checks, and a blinded eval of what the rest is worth. History; nothing here is a rule.

## 1. Inventory

A workflow classified every claim in the live agent-facing text: `AGENTS.md`, the `lat-md` skill (two byte-identical copies, `.claude/skills/` and `.agents/skills/`), the lat hooks and lat MCP server, `lat.md/`, every live doc under `docs/`, `tests/README.md` and the READMEs. About 1.05 MB in total:

| Class | Bytes | What happened |
|---|---|---|
| Restates code or types | 557 KB | Left in the docs that survive (see §4); the import graph in `architecture.md` §2 (stale, falsely "generated") deleted |
| History | 173 KB | Already mostly in `docs/archive/`; left |
| Judgment (owner decisions, hardware safety, priorities) | 188 KB | Condensed into the 2.7 KB root `AGENTS.md` |
| Mechanically enforceable | 91 KB | Became the checks below; the prose pointing at them shrank to a pointer |
| Stale (contradicted the code) | 36 KB | 36 claims fixed or deleted |

`AGENTS.md` alone was 30.5 KB: about 16.7 KB restated code or the docs index, 4.9 KB was enforceable, 7.4 KB judgment.

## 2. Checks that replaced prose

- `tests/test_tk_frozen.py`: a hash manifest of the Tk UI (D16).
- `tests/test_layer_contract.py::test_no_test_imports_tk`: no Tk UI tests (D19).
- `tests/test_hw_tests_readonly.py`: hardware tests use only enumeration and the info query.
- `tests/test_dp_ctl_safe.py`: `tools/hw/dp_ctl.py` sends no file, dump or SD command.
- `tests/release/test_app_version.py`: exact app dependency pins; the page has no dialog permission.
- `tests/device/test_hid_open.py`: every HID open is closed.
- `tests/cli/test_cli_main.py`: `push` to a folder makes no network call.
- `tests/test_doc_symbols.py`: backticked `module.symbol` references in docs exist.
- `tests/test_docs_index.py`: every doc is linked from `docs/README.md`; paths in `AGENTS.md` exist.
- `tests/test_docs_ids.py`: bug and feature IDs stay below the next free ID.
- `tests/test_line_endings.py`: tracked text files use LF (from the eval, §3.4).
- `tests/test_code_doc_paths.py`: every `docs/...` path that code or a test names exists (from the prune, §4).

## 3. Ablation eval

Pre-registered before any run (rule and score below are as registered).

### 3.1 Setup

- Tasks, real and with the solution hidden: T1, F16, the MCP server's log names the tool of the call (commit c5654bb); T2, B184, the drive-wait count moves while one lookup blocks (commit be452ab).
- Conditions, each a fresh one-commit repo (no history, no remote) that differs only in text: A, the full text (30.5 KB `AGENTS.md` with the lat block, the skill, lat hooks, lat MCP, `lat.md/`, all docs); B, a 6.8 KB domain-only root, `lat.md/` and docs, no skill, hooks or MCP; C, the 2.7 KB minimal root, no skill, hooks, `lat.md/` or reference docs (records kept: roadmap, tech-debt, device-test-session, archive).
- 3 replicates per cell, 18 runs of `claude -p` on claude-opus-5-5, the root given by `--append-system-prompt-file` (headless `claude -p` loads no `AGENTS.md`).
- Score 0-20: hidden probes 8 (T1: the commit's own stdio log tests; T2: API-agnostic probes that a count shows while a lookup blocks on the worker), quick suite green 3, `clean-python` gate on changed files 2, fixtures untouched and `lat check` 1, and a blinded judge (claude-fable-5-2, diff only, SHAs and messages stripped, shuffled labels) 6.
- Rule: keep a larger text set only if its median beats the next smaller set by 2 or more on one task and loses by less than 2 on the other; delete reference docs no A or B replicate opened.

### 3.2 Scorecard

| Task | Cond | Scores | Median | Mean cost | Mean time | Files changed |
|---|---|---|---|---|---|---|
| T1 | A | 19, 20, 20 | 20 | $1.49 | 671 s | 7.3 |
| T1 | B | 20, 20, 20 | 20 | $1.48 | 758 s | 6.0 |
| T1 | C | 20, 20, 20 | 20 | $1.53 | 845 s | 5.0 |
| T2 | A | 20, 20, 20 | 20 | $1.70 | 666 s | 9.3 |
| T2 | B | 12, 20, 20 | 20 | $1.47 | 612 s | 9.3 |
| T2 | C | 20, 20, 19 | 20 | $1.35 | 631 s | 4.7 |

Deviations, recorded: two automated items failed under grading load (three suites at once) and passed three of three serial reruns (a T1-B probe and a T2-C suite); they were scored as passed. The T2-B 12 is real: that run added a required field to the frozen `MscWait`, so constructors written before it fail; with the field supplied its count logic passes all probes. Condition A used the phase-2 docs (stale claims already fixed), not the docs of 7bbb4b6.

### 3.3 What the agents read

Leak audit: no run reached the solution (one-commit repos; the only `git log` and `git show` calls saw the base), no web access, no subagents.

- Never used: the `lat-md` skill (0 calls in the 6 A runs), the lat MCP server (0 calls).
- Opened in A or B: `docs/README.md`, `docs/architecture.md`, `docs/logging.md`, `docs/mcp-server.md`, `docs/device-protocol.md`, `docs/user-flows.md`, `docs/f2-new-ui/core-protocol.md`, `tests/README.md`, `lat.md/architecture.md`, `lat.md/device-protocol.md`, and the records.
- Never opened: `lat.md/` decisions, domain, compiler, new-ui and save-and-sync; `docs/data-model.md`, `duckyscript-compiler.md`, `build-and-release.md`, `mcp-evals.md`, `hid-dev-loop.md`, `firmware-update.md`, the rest of `docs/f2-new-ui/`, `docs/ui-redesign/`. These two tasks never touch their subjects, so "never opened" here is weak evidence.
- C runs looked for `docs/logging.md` and `docs/mcp-server.md`, found nothing, and read the code instead, with the same score.

### 3.4 Where text helped or hurt

- Helped: nothing measurable. All six medians are 20 (ceiling).
- Cost of text: A and B runs updated more docs (7.3 and 6.0 files on T1, against 5.0 for C), which is upkeep the docs themselves create. The one judge deduction in A was scope creep (an unasked tech-debt row and log line).
- Failure modes: CRLF files written on Windows (one run, T2-C) became `tests/test_line_endings.py`. A required field added to a shared frozen port (one run, T2-B) and the load-sensitive stdio log test were seen once each and left as notes.

## 4. Pruned by the rule

- Deleted (A-only text failed the rule): both `lat-md` skill copies, the lat hooks in `.claude/settings.json`, `.mcp.json`, the lat block of `AGENTS.md`.
- Replaced (B-only text failed the rule): `AGENTS.md` is now the 2.7 KB minimal root.
- Deleted (not opened by any A or B run): `lat.md/` decisions, domain, compiler, new-ui and save-and-sync.
- Deleted (owner decision 2026-12-10, apply the rule fully; not opened by any A or B run): `docs/data-model.md`, `duckyscript-compiler.md`, `build-and-release.md`, `mcp-evals.md`, `hid-dev-loop.md`, the `docs/ui-redesign/` and `docs/f2-new-ui/` markdown files except `core-protocol.md` (the D1-D21 decision register and the parity checklists with them). The mockup HTML under both folders stays: `pnpm shots` renders it. Every reference to them was removed; code changed only in comments and docstrings.
- Removed (owner decision 2026-12-10, drop lat.md completely): the rest of `lat.md/` (`architecture.md`, `device-protocol.md`, the index), the `lat` CI workflow, the `.lat-build` ignore and the one `@lat:` code anchor. `docs/architecture.md` and `docs/device-protocol.md` already hold everything those two summaries said.
- Kept although unopened: `docs/firmware-update.md`. `service_layer.flash` shows its recovery (section 4) and 2020 DFU (section 5) steps to users, so deleting it would narrow the flash feature. `tests/test_code_doc_paths.py` now fails when code names a missing doc.
- Caveat: both tasks touched logging and the drive wait, so "never opened" says little about docs on the compiler, firmware or releases. Re-run the eval with tasks in those areas before relying on the code alone there.
