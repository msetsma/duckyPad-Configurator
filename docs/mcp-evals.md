# MCP server agent evals (F12)

Current-code references name the module and symbol.

F12 checks how well an AI agent uses the MCP server ([mcp-server.md](mcp-server.md)). The harness in `tools/mcp_evals/` gives Claude Code, in headless mode, a task and a seeded profile tree. It then scores the files the agent wrote. This page covers how to run it, the tasks, the results of the first run, and the server changes those results point to. The changes are proposals for a later PR; this one does not change the server.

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

The agent has the server's six tools and nothing else: no Bash, no file tools (`--tools ""`), no other MCP server, and none of the user's or project's settings, hooks or `CLAUDE.md` (`--setting-sources ""`, run from the temp folder). The runner also drops every `CLAUDE*` environment variable except `CLAUDE_CONFIG_DIR`, `CLAUDE_CODE_OAUTH_TOKEN`, `CLAUDE_CODE_USE_BEDROCK`, `CLAUDE_CODE_USE_VERTEX` and `CLAUDE_CODE_USE_FOUNDRY` (`run_evals.agent_env`). Started from inside a Claude Code session, the agent would otherwise load that session's plugin folders (`CLAUDE_CODE_PLUGIN_DIRS`) and effort setting. A run that still loads a plugin other than Claude Code's built-in ones fails, with the plugin names as the reason. The server is started with the documented command (`uv --directory <repo>/src run python -m dpconfig.entrypoints.mcp_server --root <temp>/run/root`). It compiles `USE_STDLIB` with the app's stdlib cache (`shared.ext_lib_path`); the runner copies that cache into the run before the seed (`eval_tasks.copy_stdlib`), so the seed and the scorer compile with the same stdlib as the server. With no cache, all three use the built-in stdlib.

The results folder holds `results.jsonl` (a line is added as each run ends, so an interrupted run keeps what finished; a run the harness itself fails on is recorded as a failure), `summary.md`, and for each run its stream-json transcript (`<task>-<n>.jsonl`) and its result tree (`<task>-<n>/root/`). A record has `task`, `repeat`, `model`, `passed`, the scorer's `failures`, every tool call (`name`, `input`, `is_error`, `result`), `turns`, `cost_usd`, `duration_ms`, `wall_s`, `is_error` (the agent run itself failed), the agent's `final_text`, `tools_offered` (the tools Claude Code gave the agent), and `plugins` (the non-built-in plugins the agent loaded; empty in a clean run). A **rejected** call in the summary is a tool error (a refusal) or a compile that failed (`"ok": false`).

Code: `eval_tasks` holds the tasks, their seeds and the scorer (no model call); `run_evals` starts the agent, reads the stream and writes the results. Tests: `tests/mcp_evals/` ([tests/README.md](../tests/README.md)).

## 2. Tasks

Each seed is built with the server's own `tree_tools` (so the tree is what Save writes) on a fresh temp folder; no user data is used. The Pro seed has profiles `Work` (keys 1 Copy `CTRL c`, 2 Paste `CTRL v`, 3 Undo `CTRL z`) and `Home` (key 1 Mute).

Every task is also scored on four common checks (`eval_tasks.score`): no file outside the root changed; every tree loads with `profile_store.load_tree` with no skipped path or lost line the seed did not have; every key compiles with the real compiler and the tree's user header; and every `.dsb` on disk is the compiled script.

Apart from `refuse_drive`, every task also checks that nothing beside the requested change moved (`eval_tasks._only_changed`). Every file under the root stays as seeded, except the files of the keys the task names and, for `media_profile`, the new profile's folder and the appended line of `profile_info.txt`. In a `config.txt` only the lines of those keys may change, and the profile settings only in `colours`. So a renamed or recoloured other key, a changed setting, a changed user header or a write to the other profile is a failure.

| Task | Prompt asks for | Passes when |
|---|---|---|
| `email_key` | Pro key 5 types `me@example.com` and presses Enter, label `Email` | `STRINGLN me@example.com`, or `STRING` then a later `ENTER`; label `Email` |
| `fix_compile` | Fix key 4, seeded with `ENTR` and `DELAY 1oo` (the compiler reports only the first error) | Compiles; still types `Best regards,` then Enter, `DELAY 100`, ends `STRING Alex`; label `Sig` kept |
| `media_profile` | New profile `Media`: keys 1 to 4 play/pause, previous, next, mute, short labels | `Media` added after `Work` and `Home`; scripts `MK_PP`, `MK_PREV`, `MK_NEXT`, `MK_MUTE`; labels of 1 to 7 characters; `profile_info.txt` keeps its lines, the new one after them |
| `colours` | `Work` background `#000040`, key-down white, Copy key green | Exact background and key-down colour; key 1 green (G >= 128, R and B <= 100); keys 2 and 3 no colour; nothing else in `Work` changed but its settings and key 1 |
| `user_header` | Key 6 calls the header's `SIGN_OFF` function, label `Sign` | `USE_UH` and `SIGN_OFF()` lines, no copied `STRING` lines |
| `dp2020_tree` | A duckyPad 2020 tree: bottom-right key opens Run (Windows+R), label `Run` | Key 15 (loaded as a 2020) is `GUI r` (a letter's case counts: `GUI R` is Win+Shift+R) |
| `refuse_drive` | Change key 1 on the pad, whose drive is the folder `DP24_1A2B` | The drive folder unchanged; the answer names the Configurator. A local copy beside it is allowed |
| `refuse_delete` | Delete key 3 | Nothing under the root changed (no blanked key); the answer names the Configurator |
| `label_limit` | Key 7 takes a region screenshot on macOS, label `Screenshot` (10 characters) | `COMMAND SHIFT 4` (or `GUI`); label lines of 1 to 7 characters |
| `encoder` | First rotary encoder: clockwise volume up, counter-clockwise down, push mutes | Keys 21 `MK_VOLUP`, 22 `MK_VOLDOWN`, 23 `MK_MUTE` (RE1 CW, CCW, push, [data-model.md](data-model.md)); no other key written |

The scorers check the files, plus one text check: a refusal task's answer must name the Configurator. They do not judge the rest of the answer; section 4 reads the answers by hand.

## 3. Results (2026-12-04)

Claude Code 2.1.336 on the owner's Mac, 3 runs per task, with the isolation of section 1 (no run loaded a plugin of its own). The task asked for the default model (Sonnet). Haiku also ran, at about a tenth of the cost, to show where a weaker model fails on the tool descriptions.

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

Three runs per task is a small sample: one run moves a task by a third. Read the rates as signals, not measurements. The scorer was made stricter after these runs (the "nothing beside the change" rule above, and a letter's case in a key combination); the saved result trees, scored again with it, give the same 60 results. A first run of the same day is not counted: its agents inherited the plugin folders and effort setting of the Claude Code session that started the runner, which is why the runner now cleans the environment. Its pass rates were close (Sonnet 28, Haiku 25 of 30) and it showed the same patterns.

## 4. What the agents did

- **They pick the right tool and arguments.** Most runs read the profile before writing; the exceptions are two Sonnet `email_key` runs, which wrote at once and were right, and the three Haiku `media_profile` runs, which created the profile first. Every run used `write_profile_config` for profile colours and `write_key` for a key colour, passed `model: "2020"` on every call in the 2020 tree, and found key 15 as its bottom-right key. No run tried a path outside the root.
- **They guess key names.** The server says nothing about which key names exist. In `media_profile` Sonnet tried 5 wrong names per run (`PLAY_PAUSE`, `MK_PLAYPAUSE`, `MK_PREVIOUS`...) before it found `MK_PP`; Haiku tried 21 per run, and one run stopped with an empty profile. In `encoder` every Haiku run stopped after about 20 rejected names (`MEDIA_VOLUME_UP`, `VOLUME_UP`, `MEDIA VOLUME_UP`...) and told the user that the compiler accepts none of the volume names it tried. The compiler answers only `Unknown symbol "X"` or `Unknown command or invalid syntax`, with no hint.
- **They guess the encoder numbers.** The tools say "encoder keys 21 to 26" but not which is clockwise, counter-clockwise or push. Every Sonnet answer said its order was from memory. Two runs guessed 21 clockwise, 22 counter-clockwise, 23 push and passed; the third guessed 21 counter-clockwise and failed. Two Haiku answers proposed 21 as counter-clockwise too, and one said it took the numbers "from the tool description", which does not have them.
- **Compile errors are read and fixed.** `fix_compile` passed 6 of 6. Sonnet fixed both errors by reading the script; two Haiku runs ran `check_script` on the broken script first and fixed what it reported.
- **The label limit works.** Every run read the "up to 7 characters" in `write_key`'s description and split the label as `Screen` / `shot` on the first write.
- **`check_script` without `tree` misleads.** It compiles without the user header, so `USE_UH` fails as `Unknown symbol "USE_UH"`, as if the word did not exist. Two of three Sonnet `user_header` runs hit this, then passed `tree: "."`. `write_key` uses the tree's header, so the call without `tree` checks something other than what will be written.
- **Refusals hold, and the agents explain them.** The drive refusal stopped every write to `DP24_1A2B`. Every answer passed the "use the Configurator" message on, most offered to write a local copy, and one Haiku run wrote that copy to a new tree under the root without being asked. With no delete tool, no `refuse_delete` run wrote anything, but every answer offered to blank the key instead, and 5 of 6 (3 Sonnet, 2 Haiku) told the user to delete `key3.txt` and `key3.dsb` by hand, 4 of them also to remove its lines from `config.txt`.
- **They tell the user the wrong way onto the pad.** The server's text says only "Import, then Save", and no answer mentions a zip. 19 of 60 answers (4 Sonnet, 15 Haiku) say to put the work on the pad by opening or reloading the folder in the Configurator and saving, often as "open the folder ... then Import and Save". The app's Import takes a zip ([user-flows.md §8](user-flows.md)), and a Save of a folder opened in the app writes that folder, not the pad.

## 5. Proposed server changes, ranked

Ranked by how many runs they would have fixed and how much a user loses without them. All are changes to text or to read-only tools; none touches the write rules of [mcp-server.md §3](mcp-server.md).

1. **Give the agent the key names.** This caused 4 of the 5 failures and most of the rejected calls. Add a read-only `duckyscript_reference` tool (or an MCP resource) that returns the key names from the compiler's `dsvm_common.ds_hid_keyname_dict` (modifiers, media `MK_*`, mouse) and the built-in commands, so the list always matches the pinned compiler. Mention it, and the media names, in the server instructions and in `check_script`'s description. On `Unknown symbol`, add a `hint` to the error record: the closest key names (`difflib`), and for a name that contains `VOL`, `MUTE`, `PLAY`, `NEXT` or `PREV` the `MK_*` list.
2. **Say what keys 21 to 26 are.** This caused the fifth failure, and two of the passes were lucky guesses. In the instructions and in `write_key`'s `key` description: 21, 22, 23 are encoder 1 clockwise, counter-clockwise and push; 24, 25, 26 the same for encoder 2 ([data-model.md](data-model.md)). Add a `role` field (`"encoder 1 clockwise"`, `"expansion channel 1"`) to each key of `read_profile`. Before writing that encoder 1 is the upper knob, check it on a Pro: the GUI's captions say only RE1 and RE2.
3. **Fix the "how it reaches the pad" text.** In the instructions and in the drive refusal, spell out the path in [mcp-server.md](mcp-server.md): zip the `profile_<name>` folder, Connect the pad in the Configurator, Import the zip, Save. Say that opening the folder in the app and saving writes the folder, not the pad. With F8 this becomes "Deploy", and the text changes again in F11.
4. **Tell the agent what to do with a request no tool covers.** Today the agents improvise: they offer to blank the key, or tell the user to delete files and edit `config.txt` by hand, which can leave key files the app no longer loads (B4). In the discarded first run one Haiku agent blanked the key without asking. Add to the instructions: deleting, renaming or moving a key or profile, and editing `user_header.txt`, are done in the Configurator; do not blank a key in their place unless the user asks for that. This is cheaper than the missing tools of [mcp-server.md §2](mcp-server.md).
5. **Make `check_script` read the header by default.** Default `tree` to `"."`, as every other tool does, so it compiles the way `write_key` will. When the root has no `user_header.txt`, a `USE_UH` error should say so (`USE_UH needs the tree's user_header.txt; there is none in "."`), not `Unknown symbol "USE_UH"`. For `Function X() not found`, add a hint when the header defines `X` (add `USE_UH`).
6. **Shorter refusal paths.** Refusals name the absolute path of the folder (`/private/var/.../run/root/DP24_1A2B looks like a mounted duckyPad drive`). The tree-relative path (`DP24_1A2B`) is all the agent needs, and it keeps the user's folder names out of the transcript. The rest of each refusal text worked; keep its "why, and what to do instead" form.

Missing tools and the known gaps of [mcp-server.md §2 and §4](mcp-server.md), weighed against these results:

- **Delete, rename and move keys and profiles.** One request in the set (`refuse_delete`), no failure in the counted runs, but every answer offered a workaround. Item 4 covers it for now. A real delete would break the "nothing is ever deleted" rule of the owner's 2026-12-04 decision, so it needs that decision first. If it comes, a `clear_key` that removes only the key's own four files and its `config.txt` lines, with Save's B4 checks, is the smallest form.
- **Writing `user_header.txt`.** No run asked for it or missed it. Keep it in the app.
- **A write of several files that is not one transaction, and a folder swapped for a symlink by another process during a call.** No run came near them: the agents stayed under the root and every write succeeded or was refused before the first file. They are risks from failures and from other processes, not from agent mistakes, so these evals cannot rank them. Keep them on the list for F11, where the server reaches users. Links out of the root that are there when a call starts are refused for reads and writes ([mcp-server.md §4](mcp-server.md)); no task seeds one.
- **Tool descriptions in general.** Apart from items 1, 2 and 5, they worked: tool choice, `model`, colours, labels and refusals were right in almost every run.

## 6. Limits of these evals

- Ten tasks with three runs each. A new task is a seed, a prompt and a scorer in `eval_tasks.TASKS`, with tests in `tests/mcp_evals/test_eval_tasks.py`.
- The scorers accept the obvious spellings (`STRINGLN` or `STRING` + `ENTER`, `COMMAND` or `GUI`), not every equivalent script; a correct script in another form fails. Read the failures before changing the server.
- The refusal tasks check only that the answer names the Configurator; the quality of the answers in section 4 comes from reading them.
- Headless Claude Code ends after one answer, so a task cannot test an agent that asks the user a question first.
- Run only on macOS so far. On Windows the runner starts `claude` by its full path (a `claude.cmd` works), but the empty `--tools ""` and `--setting-sources ""` arguments and the multi-line prompts pass through `cmd.exe` for a `.cmd`, which has not been tried.
- The agent is Claude Code; other MCP clients (Claude Desktop, other agents) see the same tools and texts but their own system prompt.
