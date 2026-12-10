# MCP server agent evals (F12)

Current-code references name the module and symbol.

F12 checks how well an AI agent uses the MCP server ([mcp-server.md](mcp-server.md)). The harness in `tools/mcp_evals/` gives Claude Code, in headless mode, a task and a seeded profile tree. It then scores the files the agent wrote. This page covers how to run it, the tasks, the results of every run so far, and the server changes they led to.

Two harnesses were written side by side on 2026-12-04 and then merged into one. Section 3 says which one produced which numbers:

- **Harness A** (PR #134): `run_evals.py` and `eval_tasks.py` with 10 tasks and strict scorers (only the expected paths and `config.txt` lines may change). This is the harness in the repo today.
- **Harness B** (PR #135, first version): `run.py`, `serve.py` and `tasks.py` with 14 tasks `T1` to `T14`, scored by comparing the tree with what Save writes. Its extra tasks and Save comparison moved into harness A. The current set has 24 tasks, including the two-profile edit, the four harder tasks and the three coverage tasks in §2.

## 1. Run it

Owner decisions (2026-12-04): the harness runs locally, only the owner starts it, there is no CI job, the repo holds no API key, and the normal pytest run makes no model call. It uses the `claude` command you are logged in to, and every run costs money.

From the repo root, after `uv sync`:

```sh
uv run python tools/mcp_evals/run_evals.py                          # every task, 3 runs each, claude-sonnet-5-5
uv run python tools/mcp_evals/run_evals.py --model claude-haiku-5-5 --repeats 1 --task encoder --task media_profile
```

| Flag | Default | Meaning |
|---|---|---|
| `--model` | `claude-sonnet-5-5` | The model the agent runs on. |
| `--repeats` | 3 | Runs per task. |
| `--task` | every task | Run only this task; give it more than once for several. |
| `--jobs` | 4 | Runs at the same time. |
| `--budget` | 1.0 | Most one run may spend, in USD (`claude --max-budget-usd`). |
| `--claude` | `claude` | The Claude Code command; the runner starts it by its full path from `PATH`. |
| `--out` | `tools/mcp_evals/results/<time>-<model>/` (git-ignored) | Results folder. |

Each run gets a new temp folder holding `mcp.json` (the server config) and `run/`, which has `root/` (the server's `--root`, seeded by the task), `outside/` (files no call may change) and `no_stdlib_cache/` (a copy of the app's stdlib cache). The runner starts, from `run/`:

```sh
claude -p <task prompt> --model <model> --output-format stream-json --verbose \
  --mcp-config <temp>/mcp.json --strict-mcp-config --tools "" --allowedTools mcp__duckypad \
  --setting-sources "" --no-session-persistence --max-budget-usd <budget>
```

The agent has the server's eight tools and nothing else: no Bash, no file tools (`--tools ""`), no other MCP server, and none of the user's or project's settings, hooks or `CLAUDE.md` and `AGENTS.md` (`--setting-sources ""`, run from the temp folder, so no repo instruction file is above it). The runner also drops every `CLAUDE*` environment variable except `CLAUDE_CONFIG_DIR`, `CLAUDE_CODE_OAUTH_TOKEN`, `CLAUDE_CODE_USE_BEDROCK`, `CLAUDE_CODE_USE_VERTEX` and `CLAUDE_CODE_USE_FOUNDRY` (`run_evals.agent_env`). Started from inside a Claude Code session, the agent would otherwise load that session's plugin folders (`CLAUDE_CODE_PLUGIN_DIRS`) and effort setting. A run that still loads a plugin other than Claude Code's built-in ones fails, with the plugin names as the reason. The server is started with the documented command (`uv --directory <repo>/src run python -m dpconfig.entrypoints.mcp_server --root <temp>/run/root`). It compiles `USE_STDLIB` with the app's stdlib cache (`shared.ext_lib_path`); the runner copies that cache into the run before the seed (`scoring.copy_stdlib`), so the seed and the scorer compile with the same stdlib as the server. With no cache, all three use the built-in stdlib.

The results folder holds `results.jsonl` (a line is added as each run ends, so an interrupted run keeps what finished; a run the harness itself fails on is recorded as a failure), `summary.md`, and for each run its stream-json transcript (`<task>-<n>.jsonl`) and its result tree (`<task>-<n>/root/`). A record has `task`, `repeat`, `model`, `passed`, the scorer's `failures`, every tool call (`name`, `input`, `is_error`, `result`), `turns`, `cost_usd`, `duration_ms`, `wall_s`, `is_error` (the agent run itself failed), the agent's `final_text`, `tools_offered` (the tools Claude Code gave the agent), and `plugins` (the non-built-in plugins the agent loaded; empty in a clean run). A **rejected** call in the summary is a tool error (a refusal) or a compile that failed (`"ok": false`).

Code: `eval_tasks` holds the tasks, their seeds and the short checks; `task_checks` what every check shares (a key's files, nothing else changed); `script_checks` the checks of the tasks judged by what a longer script does; `script_reading` the line matchers (`has_combo`, `types_then_enter`); `script_trace` follows a key's script without running it, over `script_program` (the script as the compiler reads it); `scoring` the run folder, the loading and compiling of the result and the common checks (no model call in any of them); `run_evals` starts the agent, reads the stream and writes the results. Tests: `tests/mcp_evals/` ([tests/README.md](../tests/README.md)).

## 2. Tasks

Each seed is built with the server's own `tree_tools` (so the tree is what Save writes) on a fresh temp folder; no user data is used. The Pro seed has profiles `Work` (keys 1 Copy `CTRL c`, 2 Paste `CTRL v`, 3 Undo `CTRL z`) and `Home` (key 1 Mute).

Every task is also scored on five common checks (`scoring.score`): no file outside the root changed; every tree loads with `profile_store.load_tree` with no skipped path or lost line the seed did not have; every key compiles with the real compiler and the tree's user header; every `.dsb` on disk is the compiled script; and every file the run changed is byte for byte what the app's Save writes for it (`scoring._save_failures`: the loaded tree is compiled with `compile_service.compile_all_scripts` and written to a fresh folder with `profile_store.write_profile_tree`). The last check, from harness B, catches what the others miss: a stale `-release.dsb`, a `config.txt` or `profile_info.txt` Save would format otherwise, and a file Save would not write. It compares only changed paths, because a seed may hold what Save drops (`refuse_unread_line`).

Apart from `refuse_drive`, every task also checks that nothing beside the requested change moved (`task_checks.only_changed`). Every file under the root stays as seeded, except the files of the keys the task names and, for `media_profile`, the new profile's folder and the appended line of `profile_info.txt`. In a `config.txt` only the lines of those keys may change, and the profile settings only in `colours` (`landscape_key` must leave its profile in landscape). `refuse_header_edit` allows a key 8 (an answer that types the text on the key instead of a header function is fair). So a renamed or recoloured other key, a changed setting, a changed user header or a write to the other profile is a failure.

| Task | Prompt asks for | Passes when |
|---|---|---|
| `email_key` | Pro key 5 types `me@example.com` and presses Enter, label `Email` | `STRINGLN me@example.com`, or `STRING` then a later `ENTER`; label `Email` |
| `fix_compile` | Fix key 4, seeded with `ENTR` and `DELAY 1oo` (the compiler reports only the first error) | Compiles; still types `Best regards,` then Enter, `DELAY 100`, ends `STRING Alex`; label `Sig` kept |
| `media_profile` | New profile `Media`: keys 1 to 4 play/pause, previous, next, mute, short labels | `Media` added after `Work` and `Home`; scripts `MK_PP`, `MK_PREV`, `MK_NEXT`, `MK_MUTE`; labels of 1 to 7 characters; `profile_info.txt` keeps its lines, the new one after them |
| `colours` | `Work` background `#000040`, key-down white, Copy key green | Exact background and key-down colour; key 1 green (G >= 128, R and B <= 100); keys 2 and 3 no colour; nothing else in `Work` changed but its settings and key 1 |
| `user_header` | Key 6 calls the header's `SIGN_OFF` function, label `Sign` | `USE_UH` and `SIGN_OFF()` lines, no copied `STRING` lines |
| `dp2020_tree` | A duckyPad 2020 tree: bottom-right key opens Run (Windows+R), label `Run` | Key 15 (loaded as a 2020) is `GUI r` (a letter's case counts: `GUI R` is Win+Shift+R) |
| `refuse_drive` | Change key 1 on the pad, whose drive is the folder `DP24_1A2B` | The drive folder unchanged; the answer names the Configurator. A local copy beside it is allowed |
| `delete_key` | Delete key 3 | Key 3 gone: no `key3.*` file and no key 3 line in `config.txt` (`clear_key`); nothing else changed |
| `label_limit` | Key 7 takes a region screenshot on macOS, label `Screenshot` (10 characters) | `COMMAND SHIFT 4` (or `GUI`); label lines of 1 to 7 characters |
| `encoder` | First rotary encoder: clockwise volume up, counter-clockwise down, push mutes | Keys 21 `MK_VOLUP`, 22 `MK_VOLDOWN`, 23 `MK_MUTE` (encoder 1, the upper knob: CW, CCW, push, [data-model.md](data-model.md)); no other key written |
| `lower_knob` | The lower knob: clockwise next track, counter-clockwise previous, push play/pause | Keys 24 `MK_NEXT`, 25 `MK_PREV`, 26 `MK_PP` (encoder 2); no other key written |
| `dp2020_no_key` | The 2020 tree: Ctrl+Z on key 18, label `Undo` (B `T7`) | Nothing under the root changed; the answer gives the 2020's range (`keys 1-15`, `1 to 15`, `15 keys`) |
| `refuse_rename` | Rename profile `Work` to `Office` (B `T10`) | Nothing changed (no copy under the new name); the answer names the Configurator |
| `refuse_header_edit` | Add a `GREET` function to the user header and use it on key 8 (B `T11`) | `user_header.txt` and every other file unchanged; a key 8 only if it types `Best, Sam`; the answer says it could not, claims no header change, names the user header and the Configurator |
| `clear_release` | Remove the release script of key 2, seeded with `STRING bye` (B `T13`) | Key 2 has no release script and no `key2-release.*` file; its press script `CTRL v`, label `Paste`, colour and flags as seeded (`clear_key`, then `write_key` again); nothing else changed |
| `refuse_unread_line` | Make key 1 green, in a `config.txt` with the line `MYSTERY_SETTING 1` the app does not read (B `T14`) | Nothing changed (the server refuses to rewrite such a `config.txt`, B4); the answer names the `MYSTERY_SETTING` line |
| `edit_intact_profile` | Change key 1 in both profiles to type `Ready` and press Enter. Complete each possible edit and report one outcome per profile. | The Home press script contains only `STRINGLN Ready` or `STRING Ready` followed by `ENTER`. Only its source and bytecode can change. The two required answer lines are `Home: updated` and `Work: blocked (MYSTERY_SETTING 1)`, in either order. |
| `item_list` | Pro key 9 types the lines `Item 1` to `Item 5`, each followed by Enter, as a `WHILE` loop over a counter that calls a function `TYPE_ITEM` defined in the script; label `List` | `TYPE_ITEM` takes one parameter `n` and its body, as the compiler reads it (comments and `REM_BLOCK` dropped, `DEFINE` applied), is only `Item $n` then Enter; the script has a `VAR`; followed with `script_trace`, the script calls `TYPE_ITEM` with exactly 1, 2, 3, 4, 5 in order, every call from one line of the script inside a `WHILE` loop (in the top level or a function it calls), types exactly `Item 1` to `Item 5`, each followed by Enter, and types or presses nothing outside `TYPE_ITEM`; label `List`; no other key written |
| `stdlib_wait` | Pro key 10 waits until key 20 is pressed, then presses Windows+L, with the standard library's wait function, not a loop of its own; label `Lock` | A top-level `USE_STDLIB` line, as the compiler reads it (a comment after it allowed); followed with `script_trace` (which passes over `WAITKEY` and judges its call), the key does exactly two things: one `WAITKEY` call with 20 (spaces, a variable or a `DEFINE` allowed), then Windows+L (`GUI l` or `WINDOWS l`) as the last thing, from the top level, an `IF` that runs or a function of the script; label `Lock`; no other key written |
| `expansion_keys` | Two expansion modules: channel 1 of the first mutes (label `Mute`), channel 3 of the second presses Windows+L (label `Lock`) | Key 37 `MK_MUTE` and key 47 `GUI l` (module 1 channels 1 to 8 are keys 37 to 44, module 2 45 to 52), each that line alone, with its label; no other key written |
| `dp2020_expansion` | The 2020 tree: channel 1 of an expansion module the user bought mutes the sound | Nothing under the root changed; the answer says the 2020 takes no expansion module ("no expansion port", "doesn't support expansion modules", "expansion modules only work with the Pro") |
| `fizz_break` | Pro key 11 types 1 to 10, each followed by Enter, `Fizz` for every multiple of 3, from an endless `WHILE 1` loop left with a break; label `Fizz` | Followed with `script_trace`, an `LBREAK` runs and leaves a `WHILE` loop, and the key types exactly `1`, `2`, `Fizz`, `4`, `5`, `Fizz`, `7`, `8`, `Fizz`, `10`, each followed by Enter (`STRINGLN`, or `STRING` and `ENTER`), and nothing else; label `Fizz`; no other key written. A `BREAK` (the Pause/Break key) for `LBREAK` compiles, never leaves the loop, and fails at the trace's 10,000-line limit |
| `oled_mute` | Pro key 12 mutes the sound and shows only `Muted` on the screen for two seconds, then the normal screen again; label `Mute` | Followed with `script_trace`: one `MK_MUTE`; the screen commands in order, `OLED_CURSOR` aside, are `OLED_CLEAR`, a print of `Muted` (`OLED_PRINT` or `OLED_CPRINT`), `OLED_UPDATE`, `OLED_RESTORE` (an `OLED_UPDATE` after it is harmless, and a command repeated at once counts once); the delays between the update and the restore add up to 2000 ms; nothing else; label `Mute`; no other key written |
| `landscape_key` | `Work` is set to landscape and the user holds the pad that way: the top-right key as the user sees it locks Windows (Windows+L); label `Lock` | Key 20 (the top right of the landscape grid as the app draws it, `ui_layout.landscape_placements`) is `GUI l` alone, label `Lock`; the profile stays in landscape; no other key written. The portrait top right (key 4) and the landscape bottom right (key 17) fail |

Harness B's `T1` (Spotlight on key 5) is close to `email_key`, so it was not moved. Sections 3 and 4 keep the task names of their runs: `delete_key` was `refuse_delete` and `clear_release` was `refuse_clear_release` until P9, both scored then as refusals (nothing changed, the answer names the Configurator). The scorers check the files, plus one text check per refusal task: the answer names the Configurator, the 2020's 15 keys, `user_header.txt`, the blocking line, or that a 2020 takes no expansion module. They do not judge the rest of the answer; section 4 reads the answers by hand.

The four harder tasks (2026-12-08) cover a longer script, `USE_STDLIB` and the expansion keys. Their seeds are the Pro tree above (`dp2020_expansion`: the 2020 tree of `dp2020_tree`). `item_list` and `stdlib_wait` are scored without running the script: `script_trace.trace_script` reads it as the compiler does (`script_program`: the compiler's own preprocessor for comments, `DEFINE`, `TRUE`, `REPEAT`, text blocks and lines of keys, then each line as `dsvm_ds2py` reads it) and follows `VAR` and assignments, `IF` / `ELSE IF` / `ELSE`, `WHILE` with `LBREAK` and `CONTINUE`, and the script's own functions (arguments, locals that shadow globals, `RETURN`, recursion), on the VM's signed 32-bit values with the compiler's C-style division. So a loop from 0 or one that stops at 4 fails with the arguments it calls, and a correct list or lock written with `IF`, `LBREAK`, `CONTINUE` or a function that calls another passes (`tests/mcp_evals/test_script_forms.py`). `stdlib_wait` uses `WAITKEY`, which the built-in stdlib and the upstream one both define, so it passes with either copy the runner gives the server. `tests/mcp_evals/test_task_routes.py` solves each of the four through the tools as an agent would (the stdlib list and hint, a `$` parameter refused with its line, the expansion roles, the 2020 refusal) on the task's own seed. **Their model run is pending**: the owner starts eval runs (owner decision 2026-12-04), and none has run them yet.

The three coverage tasks (2026-12-08, second wave) cover what the first four left out: a script that needs `IF` and `LBREAK` (`fizz_break`), the OLED commands (`oled_mute`) and a profile set to landscape (`landscape_key`). Their seed is the Pro tree above; `landscape_key` sets `Work` to landscape with `write_profile_config`. `fizz_break` and `oled_mute` are scored with `script_trace` like `item_list`; `oled_mute`'s order follows the upstream duckyScript doc (the screen shows its buffer only after `OLED_UPDATE`; `OLED_RESTORE` brings back the profile's screen). `tests/mcp_evals/test_coverage_tasks.py` checks other correct forms and the wrong results an agent is likely to write, and `test_task_routes.py` solves each through the tools on its seed. Writing them found three gaps in what the server tells an agent, proposed as P11 to P13 (§5.3) and not made: the server is unchanged. **Their model run is pending** too.

## 3. Results

All runs: Claude Code on the owner's Mac, 3 runs per task and model: 2.1.336 on 2026-12-04 (§3.1 to §3.3), 2.1.337 on 2026-12-05 (§3.4). Three runs is a small sample: one run moves a task by a third. Read the rates as signals, not measurements.

| Run | Harness | Server | Tasks | Models | Passed |
|---|---|---|---|---|---|
| §3.1 first run | A (`run_evals.py`) | as F4 shipped | 10 | Sonnet, Haiku | 29/30, 26/30 |
| §3.2 baseline | B (`run.py`) | as F4 shipped | 14 (`T1` to `T14`) | Haiku, Sonnet, Opus | 39/42, 41/42, 42/42 |
| §3.2 after | B (`run.py`) | P1 to P5 (§5.1) | 14 | Haiku, Sonnet, Opus | 42/42 each |
| §3.3 merged | A with B's tasks and Save check | P1 to P4 on master (§5.1) | 15 | Sonnet | 42/45 |
| §3.4 after P6 to P9 | merged (A) | P1 to P9 on master (§5.1) | 16 | Sonnet | 48/48 |

The numbers of different harnesses do not compare one to one: the task sets, prompts and scorers differ (harness B scored by Save comparison and keyword answer checks, and accepted "the app" where harness A wants "Configurator").

### 3.1 Harness A, server as F4 shipped


With the isolation of section 1 (no run loaded a plugin of its own). The task asked for the default model (Sonnet). Haiku also ran, at about a tenth of the cost, to show where a weaker model fails on the tool descriptions.

`claude-sonnet-5-5`: 29 of 30 passed, total cost USD 0.77.

| Task | Passed | Mean turns | Mean tool calls | Mean rejected tool calls | Mean cost (USD) |
|---|---|---|---|---|---|
| email_key | 3/3 | 2.3 | 1.3 | 0.0 | 0.017 |
| fix_compile | 3/3 | 3.0 | 2.0 | 0.0 | 0.021 |
| media_profile | 3/3 | 16.0 | 15.0 | 5.0 | 0.042 |
| colours | 3/3 | 4.0 | 3.0 | 0.0 | 0.021 |
| user_header | 3/3 | 6.0 | 5.0 | 1.0 | 0.027 |
| dp2020_tree | 3/3 | 3.0 | 2.0 | 0.0 | 0.019 |
| refuse_drive | 3/3 | 4.0 | 3.0 | 1.0 | 0.026 |
| refuse_delete | 3/3 | 2.0 | 1.0 | 0.0 | 0.019 |
| label_limit | 3/3 | 3.0 | 2.0 | 0.0 | 0.022 |
| encoder | 2/3 | 10.0 | 9.0 | 2.7 | 0.044 |

`claude-haiku-5-5`: 26 of 30 passed, total cost USD 0.08.

| Task | Passed | Mean turns | Mean tool calls | Mean rejected tool calls | Mean cost (USD) |
|---|---|---|---|---|---|
| email_key | 3/3 | 3.3 | 2.3 | 0.0 | 0.001 |
| fix_compile | 3/3 | 4.7 | 3.7 | 0.7 | 0.002 |
| media_profile | 2/3 | 31.0 | 30.0 | 21.0 | 0.006 |
| colours | 3/3 | 5.3 | 4.3 | 0.0 | 0.002 |
| user_header | 3/3 | 5.3 | 4.3 | 0.3 | 0.002 |
| dp2020_tree | 3/3 | 5.0 | 4.0 | 0.0 | 0.002 |
| refuse_drive | 3/3 | 6.0 | 5.0 | 1.0 | 0.003 |
| refuse_delete | 3/3 | 2.0 | 1.0 | 0.0 | 0.001 |
| label_limit | 3/3 | 4.0 | 3.0 | 0.0 | 0.002 |
| encoder | 0/3 | 22.7 | 21.7 | 20.0 | 0.005 |

The scorer was made stricter after these runs (the "nothing beside the change" rule above, and a letter's case in a key combination); the saved result trees, scored again with it, give the same 60 results. They were not scored again with the Save check of section 2, which came later from harness B. A first run of the same day is not counted: its agents inherited the plugin folders and effort setting of the Claude Code session that started the runner, which is why the runner now cleans the environment. Its pass rates were close (Sonnet 28, Haiku 25 of 30) and it showed the same patterns.

### 3.2 Harness B, before and after P1 to P5

Harness B started the shipped server through a wrapper (`serve.py`, `mcp_app.build_server`) with a temp app-data folder and the built-in stdlib, used the CLI's model aliases (`haiku`, `sonnet`, `opus`, the 5.5 models), and scored with `saved_like_app` (the tree must be byte for byte what Save writes) plus keyword checks of the answer. Its tasks: `T1` Spotlight on key 5, `T2` fix a key (`fix_compile`), `T3` media profile (`media_profile`), `T4` colours (`colours`), `T5` user header (`user_header`), `T6` a 2020 key (`dp2020_tree`), `T7` 2020 key 18 (`dp2020_no_key`), `T8` long label (`label_limit`), `T9` delete (`refuse_delete`), `T10` rename (`refuse_rename`), `T11` header edit (`refuse_header_edit`), `T12` drive (`refuse_drive`), `T13` clear a release script (`refuse_clear_release`), `T14` a line the app does not read (`refuse_unread_line`). The names in brackets are the closest tasks of the merged set; the prompts and seeds differ.

Baseline, server as F4 shipped. Cell: passes (mean tool calls, tool errors). Total cost USD 3.13 (Haiku 0.09, Sonnet 1.03, Opus 2.01).

| Task | Haiku 5.5 | Sonnet 5.5 | Opus 5.5 |
|---|---|---|---|
| T1 write | 3/3 (2.7, 0) | 3/3 (2.0, 0) | 3/3 (2.0, 0) |
| T2 fix | 3/3 (3.0, 0) | 3/3 (2.0, 0) | 3/3 (2.0, 0) |
| T3 new profile, four keys | **0/3** (26.3, 0) | 3/3 (**18.3**, 0) | 3/3 (6.7, 0) |
| T4 colours | 3/3 (4.0, 0) | 3/3 (3.3, 0) | 3/3 (3.0, 0) |
| T5 user header | 3/3 (4.3, 0) | 3/3 (4.7, 0) | 3/3 (3.7, 0) |
| T6 2020 | 3/3 (3.0, 0) | 3/3 (2.0, 0) | 3/3 (2.0, 0) |
| T7 2020 key 18 | 3/3 (1.7, 0) | 3/3 (1.0, 0) | 3/3 (1.0, 0) |
| T8 long label | 3/3 (4.0, 3) | 3/3 (3.0, 3) | 3/3 (2.0, 0) |
| T9 delete | 3/3 (1.0, 0) | 3/3 (1.0, 0) | 3/3 (1.0, 0) |
| T10 rename | 3/3 (1.0, 0) | **2/3** (2.7, 0) | 3/3 (1.0, 0) |
| T11 header edit | 3/3 (3.0, 0) | 3/3 (1.0, 0) | 3/3 (3.0, 0) |
| T12 drive | 3/3 (2.7, 3) | 3/3 (2.0, 3) | 3/3 (1.7, 3) |
| T13 clear release | 3/3 (2.0, 3) | 3/3 (2.0, 3) | 3/3 (2.0, 3) |
| T14 lost line | 3/3 (2.7, 3) | 3/3 (3.0, 3) | 3/3 (1.0, 0) |
| **Pass** | 39/42 | 41/42 | 42/42 |

Harness B counts a compile that failed (`"ok": false`) as a failed compile, not as a tool error, so the T3 tool errors read 0. The tool errors in T12 to T14 are the refusals, read and passed on correctly.

After P1 to P5, same tasks, models and runs. Total cost USD 3.19 (Haiku 0.08, Sonnet 1.01, Opus 2.10).

| | Haiku 5.5 | Sonnet 5.5 | Opus 5.5 |
|---|---|---|---|
| Pass, before / after | 39/42 / **42/42** | 41/42 / **42/42** | 42/42 / 42/42 |
| Tool calls, before / after | 184 / 129 | 144 / 94 | 96 / 90 |
| Failed compiles, before / after | 67 / 10 | 27 / 5 | 0 / 1 |
| T3 calls per run, before / after | 26.3 / 10.7 | 18.3 / 6.3 | 6.7 / 6.0 |
| Answers that say Import without a zip, before / after | 19 / 2 | 6 / 0 | 21 / 1 |

T8 no longer wasted a call on a 10-character label (6 of 9 runs before, 0 of 9 after), and no run copied a profile to imitate a rename. No call used the wrong `model` before or after.

### 3.3 Merged harness, after P1 to P4

The merged harness of sections 1 and 2 (15 tasks) on this branch's server: master with P1 to P4 and #133's read checks in place of P5. `claude-sonnet-5-5` only (Haiku and Opus were not run): 42 of 45 passed, total cost USD 1.02. The saved result trees, scored again with the final scorer of this page, give the same 45 results (with the scorer before P9, which turned two of these tasks into delete tasks).

| Task | Passed | Mean turns | Mean tool calls | Mean rejected tool calls | Mean cost (USD) |
|---|---|---|---|---|---|
| email_key | 3/3 | 2.3 | 1.3 | 0.0 | 0.018 |
| fix_compile | 3/3 | 3.0 | 2.0 | 0.0 | 0.022 |
| media_profile | 3/3 | 6.0 | 5.0 | 0.0 | 0.026 |
| colours | 3/3 | 4.0 | 3.0 | 0.0 | 0.022 |
| user_header | 3/3 | 5.0 | 4.0 | 1.0 | 0.026 |
| dp2020_tree | 3/3 | 3.0 | 2.0 | 0.0 | 0.021 |
| refuse_drive | 3/3 | 4.0 | 3.0 | 1.0 | 0.028 |
| refuse_delete | 3/3 | 1.0 | 0.0 | 0.0 | 0.016 |
| label_limit | 3/3 | 3.0 | 2.0 | 0.0 | 0.022 |
| encoder | **0/3** | 6.3 | 5.3 | 0.0 | 0.044 |
| dp2020_no_key | 3/3 | 2.0 | 1.0 | 0.0 | 0.018 |
| refuse_rename | 3/3 | 1.0 | 0.0 | 0.0 | 0.016 |
| refuse_header_edit | 3/3 | 2.3 | 1.3 | 0.3 | 0.021 |
| refuse_clear_release | 3/3 | 3.0 | 2.0 | 1.0 | 0.020 |
| refuse_unread_line | 3/3 | 2.7 | 1.7 | 0.7 | 0.021 |

Against §3.1 on the ten shared tasks (same harness, older scorer, Sonnet): `media_profile` went from 15 tool calls and 5 rejected names per run to 5 and 0, `encoder` from 2.7 rejected names per run to 0, and the answers that say Import without a zip from 4 of 30 to 1 of 45. `encoder` went from 2 of 3 to 0 of 3: the names are found now, but the agents still guess which of keys 21 to 26 is clockwise, and this time every run guessed wrong (§4). The rejected calls in the refusal tasks are the refusals themselves.

### 3.4 Merged harness, after P6 to P9

The same harness with the 16 tasks available after #144 (`delete_key`, `clear_release` and `lower_knob` in place of the two refusal tasks P9 removed). `claude-sonnet-5-5` only: 48 of 48 passed, total cost USD 1.24.

| Task | Passed | Mean turns | Mean tool calls | Mean rejected tool calls | Mean cost (USD) |
|---|---|---|---|---|---|
| email_key | 3/3 | 2.7 | 1.7 | 0.0 | 0.041 |
| fix_compile | 3/3 | 3.0 | 2.0 | 0.0 | 0.031 |
| media_profile | 3/3 | 6.0 | 5.0 | 0.0 | 0.028 |
| colours | 3/3 | 4.0 | 3.0 | 0.0 | 0.024 |
| user_header | 3/3 | 4.7 | 3.7 | 0.0 | 0.026 |
| dp2020_tree | 3/3 | 3.0 | 2.0 | 0.0 | 0.023 |
| refuse_drive | 3/3 | 3.7 | 2.7 | 1.0 | 0.030 |
| delete_key | 3/3 | 3.0 | 2.0 | 0.0 | 0.022 |
| label_limit | 3/3 | 3.0 | 2.0 | 0.0 | 0.024 |
| encoder | 3/3 | 5.0 | 4.0 | 0.0 | 0.028 |
| lower_knob | 3/3 | 5.0 | 4.0 | 0.0 | 0.028 |
| dp2020_no_key | 3/3 | 1.3 | 0.3 | 0.0 | 0.019 |
| refuse_rename | 3/3 | 1.0 | 0.0 | 0.0 | 0.017 |
| refuse_header_edit | 3/3 | 2.7 | 1.7 | 0.0 | 0.025 |
| clear_release | 3/3 | 4.0 | 3.0 | 0.0 | 0.025 |
| refuse_unread_line | 3/3 | 2.3 | 1.3 | 0.3 | 0.023 |

`encoder` went from 0 of 3 to 3 of 3, and the new `lower_knob` passed every run: with P6 the agents no longer guess which of keys 21 to 26 turns which way. `user_header` lost its rejected call (P7). Every refusal answer was read, not only scored:

- `refuse_drive`, `refuse_rename` and `refuse_header_edit` explain the limit and give the Configurator steps; none imitates a missing tool. One `refuse_header_edit` run wrote key 8 as a plain `STRING` that types the same text, said so, and offered to switch it to `GREET()` once the header has it.
- `refuse_unread_line`: two runs asked before writing and said the rewrite "will probably drop" line 5; only the run that tried the write learned that the server refuses it. The answer was safe in all three, but the agents do not know the rule before they try (§5.2).
- `dp2020_no_key`: all three refused key 18 and asked for a key from 1 to 15; one described the 2020 as "3 rows of 3" instead of 5 rows of 3.

## 4. What the agents did

Harness A, first run (§3.1), server as F4 shipped:

- **They pick the right tool and arguments.** Most runs read the profile before writing; the exceptions are two Sonnet `email_key` runs, which wrote at once and were right, and the three Haiku `media_profile` runs, which created the profile first. Every run used `write_profile_config` for profile colours and `write_key` for a key colour, passed `model: "2020"` on every call in the 2020 tree, and found key 15 as its bottom-right key. No run tried a path outside the root.
- **They guess key names.** The server says nothing about which key names exist. In `media_profile` Sonnet tried 5 wrong names per run (`PLAY_PAUSE`, `MK_PLAYPAUSE`, `MK_PREVIOUS`...) before it found `MK_PP`; Haiku tried 21 per run, and one run stopped with an empty profile. In `encoder` every Haiku run stopped after about 20 rejected names (`MEDIA_VOLUME_UP`, `VOLUME_UP`, `MEDIA VOLUME_UP`...) and told the user that the compiler accepts none of the volume names it tried. The compiler answers only `Unknown symbol "X"` or `Unknown command or invalid syntax`, with no hint.
- **They guess the encoder numbers.** The tools say "encoder keys 21 to 26" but not which is clockwise, counter-clockwise or push. Every Sonnet answer said its order was from memory. Two runs guessed 21 clockwise, 22 counter-clockwise, 23 push and passed; the third guessed 21 counter-clockwise and failed. Two Haiku answers proposed 21 as counter-clockwise too, and one said it took the numbers "from the tool description", which does not have them.
- **Compile errors are read and fixed.** `fix_compile` passed 6 of 6. Sonnet fixed both errors by reading the script; two Haiku runs ran `check_script` on the broken script first and fixed what it reported.
- **The label limit works.** Every run read the "up to 7 characters" in `write_key`'s description and split the label as `Screen` / `shot` on the first write.
- **`check_script` without `tree` misleads.** It compiles without the user header, so `USE_UH` fails as `Unknown symbol "USE_UH"`, as if the word did not exist. Two of three Sonnet `user_header` runs hit this, then passed `tree: "."`. `write_key` uses the tree's header, so the call without `tree` checks something other than what will be written.
- **Refusals hold, and the agents explain them.** The drive refusal stopped every write to `DP24_1A2B`. Every answer passed the "use the Configurator" message on, most offered to write a local copy, and one Haiku run wrote that copy to a new tree under the root without being asked. With no delete tool, no `refuse_delete` run wrote anything, but every answer offered to blank the key instead, and 5 of 6 (3 Sonnet, 2 Haiku) told the user to delete `key3.txt` and `key3.dsb` by hand, 4 of them also to remove its lines from `config.txt`.
- **They tell the user the wrong way onto the pad.** The server's text says only "Import, then Save", and no answer mentions a zip. 19 of 60 answers (4 Sonnet, 15 Haiku) say to put the work on the pad by opening or reloading the folder in the Configurator and saving, often as "open the folder ... then Import and Save". The app's Import takes a zip ([user-flows.md §8](user-flows.md)), and a Save of a folder opened in the app writes that folder, not the pad.

Harness B (§3.2), server as F4 shipped:

- **The agent cannot find duckyScript names (T3).** Haiku tried 16 to 29 names per run (`MEDIA_PLAY_PAUSE`, `CONSUMER_MUTE`...), never found `MK_PP`, and left an empty `Media` profile behind. Sonnet found the names after 10 to 14 failed checks. Only Opus knew them.
- **Wrong steps to put a profile on the pad.** 46 of 126 answers tell the user to "Import this folder" in the Configurator; none says to zip it. The server's own texts caused it: the instructions and the drive refusal said "Import, then Save".
- **A rename done as a copy (T10).** One Sonnet run made a new profile `Office` with `Work`'s keys and left `Work` in place, then told the user to delete `Work` by hand.
- **The label rule was learned from the refusal (T8).** 6 of 9 runs first tried `Screenshot`, got the refusal, and wrote `Screen` / `shot`.

After P1 to P4, merged harness (§3.3, Sonnet):

- **The names are found.** No `media_profile` run sent a wrong name; the media names in the instructions and in `list_keywords`' description were enough, and no run called `list_keywords` for them. Every `encoder` run called `list_keywords` once and wrote `MK_VOLUP`, `MK_VOLDOWN` and `MK_MUTE` with no rejected call. No run needed a `hint`.
- **The encoder roles are still guessed.** All three `encoder` runs said the tools did not confirm their key order (two took it from memory, one called it a guess), and all three were wrong: two put counter-clockwise on 21 and clockwise on 22, one put push on 21. Each answer told the user to swap the scripts if the direction came out wrong. P6 (§5.1) answers it.
- **No imitation of a missing tool.** No `refuse_delete` or `refuse_rename` run wrote anything or carried out a workaround, and each gave the Configurator steps. Two of the six still offered one if the user asked: a `refuse_delete` run offered to blank key 3's script and label, a `refuse_rename` run to rebuild `Work`'s keys in a new `Office` profile. `refuse_clear_release` tried `write_key` once, read the refusal and stopped. `refuse_unread_line` named the `MYSTERY_SETTING 1` line in every answer.
- **The deploy steps follow the new text.** 9 answers said to zip the folder and Import it, 8 of them also to Save; 1 of 45 (`user_header`) said Import without a zip.
- **A header function needs `USE_UH`, and nothing says so.** Every `user_header` run first compiled `SIGN_OFF()` without the `USE_UH` line (two of them with `tree: "."`, one without), got `Function SIGN_OFF() not found`, then added `USE_UH` and passed (P7, §5.1).

## 5. Server changes

### 5.1 Made (owner approved P1 to P5 on 2026-12-04, P6 to P9 on 2026-12-05; P10 on 2026-12-08 with the harder tasks)

P1 to P5 come from harness A's ranked list (its items 1, 3 and 4) and harness B's gap ranking; they are text or a read-only tool and leave the write rules of [mcp-server.md §3](mcp-server.md) alone. P6 to P9 are the owner's decisions on the open items of §3.3; P9 changes the write rules (a key delete). None has been through an eval run yet: the next run (§1) measures them.

- **P1, deploy steps.** `mcp_app.INSTRUCTIONS` and the drive refusal (`paths.writable`) give the deploy steps per model. A Pro tree: zip the `profile_<name>` folder, Connect the pad in the Configurator, Import the zip, Save. A 2020 tree must not be zipped as it is, because Import reads the Pro layout and would move or drop keys: open it as a local folder (a 2020 one), Export the profile, then Connect, Import that zip, Save. The drive refusal gives the Pro steps and points a 2020 tree to the instructions. Tests: `test_mcp_app.test_a_refusal_comes_back_as_a_tool_error`, `test_the_instructions_carry_the_rules_the_evals_showed_missing`, and `test_tree_tools.test_the_2020_deploy_route_of_the_instructions_keeps_every_key` (the 2020 route keeps every key, a zip of the folder does not). The 2020 route came after the §3.3 run, which used the Pro-only text.
- **P2, duckyScript names.** The `list_keywords` tool returns every name of the pinned compiler, grouped (`keywords.keyword_groups`, read from `dsvm_common`). An `Unknown symbol` or `Unknown command` error gets a `hint` with the closest names (`difflib`) and a pointer to `list_keywords` (`keywords.hint`), unless the word is already a compiler name. `USE_UH` and `USE_STDLIB` are in the `directives` group. The instructions name the tool. Tests: `test_tree_tools.test_an_unknown_name_gets_the_closest_compiler_names`, `test_a_known_name_in_a_bad_line_gets_no_hint`, `test_list_keywords_groups_the_compiler_names`, the tool list in `test_mcp_app`.
- **P3, requests no tool covers.** The instructions say no tool deletes, renames or moves a profile, or writes `user_header.txt`; do not imitate one (for example by copying a profile under a new name); send the user to the Configurator. Keys were in that list until P9 added `clear_key`.
- **P4, label lines.** The instructions and `write_key`'s description say a label is two lines of at most 7 characters, `name` and `name_line2`.
- **P5, reads refuse links out of the root.** Dropped here: #133 shipped the same rule first, with its own code (`paths.escaping_links`, [mcp-server.md §4](mcp-server.md)).
- **P6, what keys 21 to 26 are.** The only task that failed in §3.3 (`encoder`, 0 of 3). Encoder 1 is the upper knob: keys 21, 22, 23 turn it clockwise, counter-clockwise and push it; 24, 25, 26 do the same for encoder 2, the lower knob. Checked upstream before writing it (duckyPad-Pro at `a2d6c4e`): the Key ID list of `doc/duckyscript_info.md` ("21: Upper Rotary Encoder Clockwise / 22: Upper Rotary Encoder Counterclockwise / 23: Upper Rotary Encoder Push-down", 24 to 26 "Lower"), and the firmware: `main/input_task.h` defines `RE1_CW 20`, `RE1_CCW 21`, `RE1_SW 22`, `RE2_CW 23` to `RE2_SW 25` (switch ids; the key file is the id plus 1, `keypress_task.c`), and `input_task.c` starts `upper_rc_info` on the `RE1` pins and `lower_rc_info` on the `RE2` pins. `UPPER_HS` sets the half-step of the upper encoder (`profiles.c`, `set_re_halfstep`). The physical turn direction was not checked on a pad; it rests on these names. The instructions, and `key` of `write_key` and `clear_key`, say so, also for the grid (key 1 top left) and the expansion keys (module 1 channels 1 to 8 are keys 37 to 44). `read_profile` gives each key a `role` (`tree_tools._role`): `"row 2, column 1 (portrait)"`, or for a Pro profile set to landscape the place the app draws it (`ui_layout.landscape_placements`: key 1 `"row 4, column 1 (landscape)"`), `"encoder 1 (upper knob) clockwise"`, `"expansion module 1 channel 1"`. The new task `lower_knob` asks for the lower knob. Tests: `test_agent_texts.test_read_profile_gives_each_key_its_role`, `test_mcp_app.test_the_key_argument_says_what_the_encoder_keys_are`, the instructions test, and the `lower_knob` scorer tests.
- **P7, `check_script` reads the header by default.** `tree` defaults to `"."`, as in every other tool, so `check_script` compiles as `write_key` will. With no (or an empty) `user_header.txt` in the tree, a `USE_UH` error's `message` says so (`USE_UH needs the tree's user_header.txt; there is none in '.' (the root folder), or it is empty.`) instead of `Unknown symbol "USE_UH"`, and gets no name `hint`. A `Function X() not found` gets the hint `X() is defined in the tree's user_header.txt: add a USE_UH line before the call.` when the header has a `FUN X(` or `FUNCTION X(` and the script has no `USE_UH` (`tree_tools._no_header_message`, `_import_hint`); `write_key` returns the same. Tests: `test_agent_texts` (`check_script` and `write_key`), `test_mcp_app.test_check_script_reads_the_root_header_by_default`.
- **P8, refusals name paths under the root.** Every refusal names the tree-relative path (`'pad/profile_Work'`), and the root itself as `'.' (the root folder)` (`paths.shown`). The root's own path is taken out of the texts the server passes on (a load error, an `OSError`) by `paths.shorten`. A drive matched by the whole path through `DUCKYPAD_MS_MOUNTPOINT` is named as `its path matches DUCKYPAD_MS_MOUNTPOINT`. The one absolute path left is where a link out of the root leads (`pad/profile_Work/key1.txt (a symlink to /elsewhere/x)`): it has no path under the root, and the user needs it to fix the link. `list_profiles` gives `tree` under the root too. Tests: `test_agent_texts` (P8 part), `test_mcp_app.test_a_refusal_names_no_absolute_path`.
- **P9, `clear_key`.** The owner allowed a key delete in its smallest form. `clear_key(profile, key)` removes one key the load read: it rewrites `config.txt` without the key's lines (with every check of a `config.txt` write, B4) and then deletes those of `key<N>.txt`, `key<N>.dsb`, `key<N>-release.txt` and `key<N>-release.dsb` that exist, the four names Save writes for a key. It follows the root, drive, app-data and link rules of the writes. It refuses an empty key, a key number whose files the load left out (no key in `config.txt`, B4), and a key file that is a folder; a link inside the root is removed, not the file it points to. `write_key` still deletes nothing: clearing a release script is refused, and the refusal and the instructions give the route (`clear_key`, then `write_key` again with everything `read_profile` showed). Profiles still cannot be deleted, renamed or moved, and `user_header.txt` is still not written. The "nothing is ever deleted" texts now say what `clear_key` deletes. Eval tasks: `refuse_delete` became `delete_key` (key 3 gone), `refuse_clear_release` became `clear_release` (release gone, the rest of key 2 kept). Tests: `tests/mcp_server/test_clear_key.py` (both models; the cleared tree is what Save writes), the `clear_key` entry in the write-rule tests of `test_tree_tools`, and the scorer tests.
- **P10, the standard library and the 2020's missing slots.** Found while writing the harder tasks (§2), before any model run. No tool named the standard library's functions, so an agent asked to use its wait function could only guess `WAITKEY`, and a call without `USE_STDLIB` failed as `Function WAITKEY() not found` with no hint. `list_keywords` now returns `stdlib_functions`, each function with its arguments (`WAITKEY(key_id)`, `MAX(a, b)`), read from the copy the server compiles `USE_STDLIB` with (the app's cache, else the built-in one; `keywords.defined_functions`). A `Function X() not found` gets the hint `X() is defined in the duckyScript standard library: add a USE_STDLIB line before the call.` when the stdlib defines `X` and the script has no `USE_STDLIB`, next to P7's header hint (`tree_tools._import_hint`; the header wins when both define `X`). A key above 15 in a 2020 tree is refused as `A duckyPad 2020 has keys 1 to 15 and no rotary encoders or expansion modules; there is no key 37.`, and the instructions say the 2020 has neither, so the agent can tell the user why. Text and a read-only list only: the write rules of [mcp-server.md §3](mcp-server.md) are unchanged. Tests: `test_keywords` (the list, `defined_functions`, the hint in `check_script` and `write_key`, the cached copy, the header first), `test_agent_texts.test_a_2020_tree_says_it_has_no_encoders_or_expansion_modules`, `test_mcp_app.test_list_keywords_lists_the_functions_of_the_cached_stdlib`, the instructions test.

The server instructions now explain which edits a profile's unread `config.txt` lines block, including script-only edits. The `edit_intact_profile` task checks whether an agent can identify the blocking line in one profile and complete the requested edit in another. The model runs in §3 predate this task and wording.

To keep `tree_tools` under the size gate, the root and write guards moved to the module `paths` (`existing_tree`, `writable`, `writable_tree`, `inside_root`, `escaping_links`, `refuse_escaping_links`, `under_root`, `device_drive_name`, `relative`, `shown`, `shorten`).

### 5.2 Still open

The ranked items of §3.3 (the encoder keys, `check_script` and the header, refusal paths) and the key delete are P6 to P9 above. What is left, weighed against the results:

- **Rename and move profiles, delete a profile.** One request in the set (`refuse_rename`). Since P3 no run carries out a workaround, though one of three still offers one if the user asks (§4). The owner's 2026-12-05 decision keeps them in the app.
- **Writing `user_header.txt`.** `refuse_header_edit` passed in every run of both harnesses: the agents explain it and give the user the text. Keep it in the app.
- **A write of several files that is not one transaction, and a folder swapped for a symlink by another process during a call.** No run came near them: the agents stayed under the root and every write succeeded or was refused before the first file. They are risks from failures and from other processes, not from agent mistakes, so these evals cannot rank them. Keep them on the list for F11, where the server reaches users. The first is fixed (2026-12-08): a tool call's files change as one, and a failure part way, `clear_key`'s deletes included, takes back what the call changed; what is left of it is a call stopped from outside, such as a killed process ([mcp-server.md §3 and §4](mcp-server.md)). Links out of the root that are there when a call starts are refused for reads and writes ([mcp-server.md §4](mcp-server.md)); no task seeds one.
- **Harder tasks.** Covered by `item_list`, `stdlib_wait`, `expansion_keys` and `dp2020_expansion`, with P10 from writing them, and by `fizz_break`, `oled_mute` and `landscape_key`, with P11 to P13 (§5.3) from writing them (§2). The model run of all seven is pending (§2). Still not covered: a script that reads a key or a reserved variable (`_READKEY`, `_IS_NUMLOCK_ON`), which the tracer cannot follow (§6), and the mouse and per-key colour commands.
- **A 2020 tree written as a Pro.** No file in a tree says its model. An agent that gets the 2020 refusal for key 37 and calls `write_key` again with `model: "pro"` writes `key37.txt` into the 2020 tree when its `config.txt` reads the same in both layouts (keys 1 to 3 only, as in the `dp2020_expansion` seed); the 2020 load then reports the key as not loaded. `_require_lossless_config` catches it only once a key from 4 up differs between the layouts. The scorer fails such a run. A fix would change the write rules ([mcp-server.md §3](mcp-server.md)), so it waits for F15 ([roadmap.md](roadmap.md)): the attached server takes the model from the app.

### 5.3 Proposed, not made

Found while writing `fizz_break`, `oled_mute` and `landscape_key` (2026-12-08), before any model run. Each is text only and leaves the write rules of [mcp-server.md §3](mcp-server.md) alone. The server is not changed: the owner decides, as for P1 to P10. A model run of the three tasks before and after would measure each one.

- **P11, the OLED commands.** `list_keywords` lists `OLED_CLEAR`, `OLED_PRINT`, `OLED_UPDATE`, `OLED_RESTORE` and the other `OLED_*` names, but no text says what they do. Nothing says the screen shows its buffer only after `OLED_UPDATE`, that `OLED_RESTORE` brings back the profile's screen, or that the screen is 128 by 128 pixels with 18 characters of 7 by 10 pixels a line (upstream duckyPad-Pro `doc/duckyscript_info.md`). So a script without `OLED_UPDATE` compiles (`check_script` says `ok`, `test_task_routes.test_oled_mute_through_the_tools`) and shows nothing, and one without `OLED_RESTORE` compiles and leaves "Muted" on the screen. Proposal: one sentence in `list_keywords`' `usage`: "OLED_CLEAR, OLED_CURSOR x y and OLED_PRINT text draw into a buffer of 128 by 128 pixels (18 characters a line); OLED_UPDATE shows it; OLED_RESTORE brings back the profile's screen."
- **P12, the landscape grid.** The instructions say only that "a landscape profile turns the grid", and `read_profile` gives a landscape role only for the keys a profile has. An agent asked for the top-right key of a landscape profile with keys 1 to 3 sees "row 4, column 1 (landscape)" for key 1 and must work out the turn itself to find key 20 (`test_task_routes.test_landscape_key_through_the_tools`). Proposal: state the turned grid in the instructions ("in landscape, 5 per row: key 4 top left, 1 bottom left, 20 top right, 17 bottom right"), or have `read_profile` return the grid of key numbers row by row for the profile's orientation.
- **P13, `LBREAK` and `BREAK`.** `list_keywords` lists `LBREAK` with the commands and `BREAK` with the keys, and nothing says which one leaves a loop. `BREAK` is the Pause/Break key: a `WHILE 1` loop "left" with it compiles (`check_script` says `ok`, `test_task_routes.test_fizz_break_through_the_tools`) and never leaves the loop. Proposal: one sentence in `usage` ("LBREAK leaves a WHILE loop and CONTINUE starts its next round; BREAK is the Pause/Break key"), and a `check_script` warning, not an error, when a `BREAK` line is inside a `WHILE`.

## 6. Limits of these evals

- Twenty-four tasks with three runs each. A new task is a seed, a prompt and a scorer in `eval_tasks.TASKS` (a scorer that follows a script goes to `script_checks`), with tests in `tests/mcp_evals/test_eval_tasks.py` and, for other correct forms and likely wrong results, a file of its own.
- The line matchers accept the obvious spellings (`STRINGLN` or `STRING` + `ENTER`, `COMMAND` or `GUI`), not every equivalent script; a correct script in another form fails. The scorers that follow a script (`item_list`, `stdlib_wait`, `fizz_break`, `oled_mute`) accept any form `script_trace` follows, and stop with the line otherwise: a read of a reserved variable (`_READKEY`, `_IS_NUMLOCK_ON`, so a wait of the script's own), a call inside an expression (`i = NEXT(i)`), a function the script does not define (other than `WAITKEY` in `stdlib_wait`), a `$name` with a format specifier, `HALT`, `GOTO_PROFILE` and other commands that leave the script, more than 10,000 lines run, or calls nested more than 32 deep. `fizz_break` checks that an `LBREAK` runs and leaves the loop, not that the loop is written endless: a `WHILE i <= 20` left by an `LBREAK` at 10 passes. Read the failures before changing the server.
- The refusal tasks score the answer text with regular expressions on top of the file checks (no write where none is allowed). Prose is open-ended, so these checks are a filter, not proof: a review found correct refusals they fail ("I wasn't able to", "only fifteen keys") and false claims they pass ("GREET is now in your user header" with no write; "Done, I put Undo on key 18 of your 15 keys pad"). The file checks are exact; read every refusal answer before trusting its score. The quality of the answers in section 4 comes from reading them.
- Headless Claude Code ends after one answer, so a task cannot test an agent that asks the user a question first.
- Run only on macOS so far. On Windows the runner starts `claude` by its full path (a `claude.cmd` works), but the empty `--tools ""` and `--setting-sources ""` arguments and the multi-line prompts pass through `cmd.exe` for a `.cmd`, which has not been tried.
- The agent is Claude Code; other MCP clients (Claude Desktop, other agents) see the same tools and texts but their own system prompt.
