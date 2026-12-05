// Generated from src/dpconfig/entrypoints/core_process/protocol.py by
// dpconfig.entrypoints.core_process.ts_types. Do not edit; regenerate from the repo root with
// uv --directory src run python -m dpconfig.entrypoints.core_process.ts_types

export const PROTOCOL = 1;

export type ClientMessage = Hello | CommandMessage | Answer;

export type Command = GetState | OpenFolder | Connect | Save;

export type CoreMessage = HelloReply | State | Reply | ErrorMessage | Question | Status | Progress;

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

/**
 * The UI's answer to ``Question`` ``id``: see ``QuestionKind`` for the value each kind takes.
 *
 * An answer to a question that is not open is ignored; a value of the wrong type counts as No.
 */
export interface Answer {
  readonly type: 'answer';
  readonly id: number;
  readonly value: boolean | number | string | null;
}

/** Send the current ``State`` again, operation included. A UI sends it on every page load. */
export interface GetState {
  readonly name: 'get_state';
}

/**
 * Load a local profile folder as the target, as Connect's "not found" path does after its OK.
 *
 * ``path`` None asks the UI for a folder (an ``askdirectory`` question). It may hold
 * lone surrogates (a non-UTF-8 name on Linux, sent back as the core sent it).
 * The unsaved-changes question comes first; a load that fails or is cancelled
 * keeps the previous target (``connect_flow.open_folder``).
 */
export interface OpenFolder {
  readonly name: 'open_folder';
  readonly path?: string | null;
}

/** Scan for a duckyPad and load its profiles (``connect_flow.connect_button_click``). */
export interface Connect {
  readonly name: 'connect';
}

/**
 * Write a backup of the model, then make the target equal to it (``save_flow.save_click``).
 *
 * Waits for a running stdlib fetch first, as Tk's Save does.
 */
export interface Save {
  readonly name: 'save';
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
 * A dialog of the running command. The command waits until the UI sends its ``Answer`` with this ``id``.
 *
 * Questions come one at a time. ``choices`` holds the rows of ``pick_device``, else it is empty.
 */
export interface Question {
  readonly type: 'question';
  readonly id: number;
  readonly kind: QuestionKind;
  readonly title: string | null;
  readonly message: string | null;
  readonly choices: readonly string[];
}

/** The status line's new text (Tk: the line under Connect). */
export interface Status {
  readonly type: 'status';
  readonly text: string;
}

/** A progress line of a long device or file step: the 2020's SD dump, the sync, the wait for the Pro's drive. */
export interface Progress {
  readonly type: 'progress';
  readonly text: string;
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

/**
 * A dialog a flow opens, and the ``Answer.value`` it takes (``NO_ANSWER`` is the value when no UI answers).
 *
 * ``askyesno``, ``askokcancel``, ``askyesno_warning`` (No is the default button): a bool.
 * ``askyesno`` is a choice where No is an answer too (the duckyPad 2020 for the model questions),
 * so no answer cancels the command instead; the other two are No.
 * ``showinfo``, ``showerror``, ``showwarning``: null, once the user closed the message.
 * ``askdirectory``, ``askopenfilename``: a path, '' for Cancel.
 * ``pick_device``: the index of the chosen row of ``choices``, -1 for Cancel.
 */
export type QuestionKind = 'askyesno' | 'askokcancel' | 'askyesno_warning' | 'showinfo' | 'showerror' | 'showwarning' | 'askdirectory' | 'askopenfilename' | 'pick_device';
