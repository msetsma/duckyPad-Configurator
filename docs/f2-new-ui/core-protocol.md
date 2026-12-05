# The core process and its message protocol (F2 phase 3)

The core is the app without a window: `dpconfig.entrypoints.core_process`. The new UI's shell starts it as a child process and talks to it in JSON lines over stdio. The records are Pydantic models in `core_process.protocol`; this page states the rules a client must keep, which the types alone cannot say.

Run from source: `cd src`, then `uv run python duckypad_core.py` (the entry file of the frozen build) or `uv run python -m dpconfig.entrypoints.core_process`.

## Transport

- One JSON object per line, UTF-8, each way. `type` tells the messages apart. The core writes ASCII only: `json.dumps` with `ensure_ascii` escapes every other character, a lone surrogate included, so a path Python decoded with `surrogateescape` (a file name that is not UTF-8 on Linux) goes out as `\udcxx`. This works one way only: the core parses incoming lines with pydantic, which rejects a lone-surrogate escape as invalid JSON, so a command that sends such a path back gets `bad_message`. No command takes a path yet; the first one that does must parse with `json.loads` and then validate, or the path stays unusable.
- stdout carries protocol lines only. At start the core keeps a duplicate of fd 1 for the protocol and points fd 1 at stderr, so `print`, `console_log`, `os.write(1, ...)` and C libraries all write to stderr (spike check S10). The shell sends stderr to a log file.
- End of file on stdin means the UI is gone. The core finishes the command it runs and the ones it already accepted, then exits with code 0. A Save in its writes completes (rule 4). The shell never kills the core, and it uses no Windows job object with kill-on-close for it (that would break rule 4).
- A failed write to stdout marks the UI gone. The core drops later messages and keeps running its commands until end of file.

## Messages

| Direction | `type` | Record | Meaning |
|---|---|---|---|
| UI to core | `hello` | `Hello` | First message: the protocol the UI speaks. |
| UI to core | `cmd` | `CommandMessage` | A command (`command.name` tells which) with an `id` the reply carries. |
| core to UI | `hello` | `HelloReply` | `accepted` is False when the protocols differ. Then the core refuses every command with `no_hello`. The last `hello` decides: a refused one also detaches a UI that an earlier one attached. |
| core to UI | `state` | `State` | Everything the UI shows. `version` grows by one with each state; drop a state whose version is lower than one already shown. |
| core to UI | `reply` | `Reply` | The end of command `id`: `ok`, or an `error` with a `code`. |
| core to UI | `error` | `ErrorMessage` | A line the core could not tie to a command id. |

## Rules for a client

1. **Hello first.** Send `hello` with `PROTOCOL`. Until the core accepts it, every command gets `no_hello`. The core answers with its own `hello` and the current state.
2. **Ask for the state on every page load.** A reloaded page knows nothing: send `get_state` and keep the controls disabled until the state arrives. It says whether an operation runs (`operation`), so a page reloaded during a Save shows the Save at once.
3. **Wait for each reply.** Send the next edit or operation only after the reply to the last one. The core refuses an edit or an operation that arrives while an operation runs (`refused`); it never queues one. A client that pipelines commands (Open folder, then an edit at once) gets refusals.
4. **The state comes before the reply.** When a reply arrives, the state it caused has already arrived.
5. **Queries never wait.** A query (`get_state`) is answered at once, also during an operation. It reads the last state sent, never the model while a flow changes it.

## Command kinds

Each command record has a `kind` (`protocol.CommandKind`):

- `query`: answered at once on the reading thread.
- `edit`: runs on the flow thread in order. Refused while an operation runs.
- `operation` (Connect, Save, Import, Export): runs on the flow thread, one at a time. Accepting one sends a state with `operation` set. While it runs, every edit and operation is refused.

## Errors

| `code` | When |
|---|---|
| `no_hello` | No accepted `hello` yet, or the last `hello` was refused. |
| `refused` | An operation runs; the message names it. |
| `bad_message` | The line is not a valid message. With a readable integer `id`, the error comes as that command's `reply`, else as an `error` message. |
| `internal` | A bug in a command, or a state that could not be built after it (then the last state goes out again with `operation` cleared). The core logs it to stderr and keeps running; the gate never stays shut. |

## Threads in the core

The main thread reads stdin, answers `hello`, queries and refusals, and queues edits and operations. One flow thread runs them in order, so every read and write of the model (the `Session` and the `AppState` UI fields) happens on that thread. The one exception is `AppState.operation`: the main thread sets it when it accepts an operation and the flow thread clears it at the end, both under one lock. The blocking device and file calls keep using the `AppState.jobs` worker, as in Tk.
