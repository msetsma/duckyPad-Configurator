// Generated from src/dpconfig/entrypoints/core_process/protocol.py by
// dpconfig.entrypoints.core_process.ts_types. Do not edit; regenerate from the repo root with
// uv --directory src run python -m dpconfig.entrypoints.core_process.ts_types

export const PROTOCOL = 1;

export type ClientMessage = Hello | CommandMessage;

export type Command = GetState;

export type CoreMessage = HelloReply | State | Reply | ErrorMessage;

/** First message of a UI: the protocol it speaks. Commands before an accepted hello are refused. */
export interface Hello {
  readonly type: 'hello';
  readonly protocol: number;
}

/** A command with the id its ``Reply`` carries. Send the next one only after that reply. */
export interface CommandMessage {
  readonly type: 'cmd';
  readonly id: number;
  readonly command: Command;
}

/** Send the current ``State`` again, operation included. A UI sends it on every page load. */
export interface GetState {
  readonly name: 'get_state';
}

/** The core's answer to ``Hello``. ``accepted`` is False when the protocols differ; the UI then stays detached. */
export interface HelloReply {
  readonly type: 'hello';
  readonly protocol: number;
  readonly accepted: boolean;
  readonly pid: number;
  readonly frozen: boolean;
}

/**
 * What the UI shows. ``version`` grows with every state the core sends; a lower one is stale.
 *
 * ``operation`` names the running operation, None when idle. ``unsaved`` is
 * ``Session.has_unsaved_changes``.
 */
export interface State {
  readonly type: 'state';
  readonly version: number;
  readonly operation: string | null;
  readonly unsaved: boolean;
  readonly root_path: string;
  readonly device_model: DeviceModel;
  readonly connection: ConnectionKind;
  readonly profile_names: readonly string[];
}

/** The end of command ``id``. The state it caused was sent before it. */
export interface Reply {
  readonly type: 'reply';
  readonly id: number;
  readonly ok: boolean;
  readonly error: ErrorInfo | null;
}

/** A line the core could not tie to a command id. */
export interface ErrorMessage {
  readonly type: 'error';
  readonly error: ErrorInfo;
}

/**
 * How the core runs a command.
 *
 * ``QUERY`` is answered at once, also during an operation. ``EDIT`` changes the
 * model on the flow thread and is refused while an operation runs.
 * ``OPERATION`` (Connect, Save, ...) runs on the flow thread, one at a time; while
 * it runs, every edit and operation is refused, never queued.
 */
export type CommandKind = 'query' | 'edit' | 'operation';

/** How the loaded profiles reach their target: none yet, a local folder, the Pro's drive, or 2020 HID files. */
export type ConnectionKind = 'none' | 'local_dir' | 'usb_drive' | 'hid';

export type DeviceModel = 'unknown' | 'pro' | 'dp20';

/**
 * ``refused``: another operation runs. ``no_hello``: no accepted ``Hello`` yet.
 * ``bad_message``: the line is not a valid message. ``internal``: a bug in the core; the core keeps running.
 */
export type ErrorCode = 'refused' | 'no_hello' | 'bad_message' | 'internal';

export interface ErrorInfo {
  readonly code: ErrorCode;
  readonly message: string;
}
