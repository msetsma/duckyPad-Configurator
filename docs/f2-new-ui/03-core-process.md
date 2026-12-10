# Phase 3: the core as a process

**Goal:** a new entrypoint that runs the Python core without a window and serves a typed message contract. It is fully testable without Tauri and without a browser.

Depends on phase 1 (the bridge design is proven) and phase 2 (the shared code is out of the Tk package).

The protocol and the rules a client keeps: [core-protocol.md](core-protocol.md).

## Pull requests (owner, 2026-12-04)

Phase 3 lands in five PRs, each green on its own, with Tk unchanged.

| # | Content | Parts | Status |
|---|---|---|---|
| 1 | Package `dpconfig.entrypoints.core_process`, entry file `src/duckypad_core.py`, its layer contract, `pydantic` as a direct dependency; JSON-lines transport (stdout claimed); handshake; operation gate; one flow thread; `get_state` | 1, 2, 4, 6, part of 3 and 10 | merged (#136) |
| 2 | TypeScript types generated from the records by a small Python emitter (no Node), checked in at `app/src/generated/core-protocol.ts`; a test fails when the file is stale | 3 | merged (#141) |
| 3 | Dialog bridge (questions block the flow thread; no UI answers No), status and progress messages, `open_folder`, `connect` (device path tested with fakes only), `save`; a slow-Save test launcher under `tests/` | 5, part of 10 | merged (#145) |
| 4 | Editor commands over the four flows and the header editor; selected profile, key and tab as core state; snapshot fields the edge cases need (limits, label colour, 2020 key number); the selected profile's keys without scripts, scripts only for the selected key; `check_script`; the text rule tests | 7 | merged (#146) |
| 5 | Flush of pending edits, background results through the flow queue, Import and Export, `close_request`, shutdown; the end-to-end test (load, edit, save, driven only by messages) | 8, 9, 10 | merged (#148) |

## Parts

1. **Entrypoint.** A new package under `dpconfig/entrypoints/` with its own layer contract in `tests/test_layer_contract.py` and its own entry file for the frozen build. It imports no UI library.
2. **Transport.** JSON messages over stdin and stdout, one per line. Log output moves to stderr or a file for this entrypoint. End of file on stdin means the shell is gone.
3. **Contract.** Pydantic models at the boundary (new records, not the mutable domain classes `dp_key` and `dp_profile`): commands, state snapshots with a version number, questions, answers, progress and errors. TypeScript types are generated from them; CI fails when the generated file differs.
4. **One flow thread.** All reads and writes of `Session` and `AppState`, the compile and the tree write happen on one thread. Commands queue in order. The blocking device and file calls keep using the existing worker, as they do today.
5. **Dialog bridge.** Implementations of the `ui_ports` dialog protocols that send a question and block until its answer. No answer because the UI is gone means No or cancel.
6. **Operation gate.** One operation at a time, checked in the core for every command. An edit command during an operation is refused, not queued.
7. **Editor commands.** Commands with arguments over the four editor flows (for example: rename a key, set a colour, swap two slots, store a script), plus the selected profile as state. The Tk view ports stay in use for Tk; where a flow reads a widget, a small adapter supplies the value from the command.
8. **Pending edits.** The UI sends text edits with a short delay. The core asks the UI to flush them before Connect, Save, Export and close, and waits for that.
9. **Background results.** The stdlib fetch and the update check need the same "apply only while no operation runs" rule that `tk_gui.repeat_func` gives Tk, and Save and Export still wait for a running fetch before the compile.
10. **Shutdown.** On a close request: refuse during an operation, ask when edits are unsaved. When the shell disappears: finish a running device write, answer pending questions with No, then exit. The shell starts the core in a process group so that no process is left behind, and both sides check a version handshake at start.

## Tests

- The existing flow tests over record fakes stay as they are.
- New tests drive the entrypoint through its messages with a fake peer: question order for Connect and Save, the refusal of commands during an operation, the answer No when the peer disappears at each question, the flush before Save, and shutdown during a job.
- A text rule check: `model_snapshot` copies what a Tk text box does to script text (one trailing line break). The new editor's text must give the same "unsaved" result, so add tests with text as CodeMirror delivers it.
- No test in this phase needs a display, Node or Rust.

## Done when

- The core process loads a local profile folder, edits it and saves it, driven only by messages, on Windows, macOS and Linux in CI.
- The generated TypeScript types are checked in CI.
- The Tk app is unchanged and its suite is green.

## Not in this phase

Any UI, Tauri code, or installer.
