// Generated from src/dpconfig/entrypoints/core_process/protocol.py by
// dpconfig.entrypoints.core_process.ts_types. Do not edit; regenerate from the repo root with
// uv --directory src run python -m dpconfig.entrypoints.core_process.ts_types

export const PROTOCOL = 17;

/** `State.operation` while another core holds the one-core lock: every edit and operation is refused. */
export const OTHER_SESSION = 'other_session';

export type ClientMessage = Hello | CommandMessage | Answer | Flushed;

export type Command = GetState | GitCommit | GitInit | GitPull | GitPush | GitRefresh | OpenFolder | Connect | Save | Deploy | OpenPadCopy | NewPadCopy | RenamePadCopy | SetLibraryRoot | ImportProfile | ExportProfiles | CloseRequest | FlashFirmware | FetchStdlib | OpenLink | OpenAppFolder | SetBackupKeep | SetSavePreview | SetDeployPreview | SelectProfile | NewProfile | DuplicateProfile | RenameProfile | RemoveProfile | MoveProfile | MoveProfileTo | SetProfileColor | SetKeydownColor | SetKeydownColorEnabled | SetDimUnused | SetHalfstep | SetLandscape | SelectKey | MoveKey | TurnPage | RenameKey | RemoveKey | Undo | Redo | CopyKey | PasteKey | DuplicateKey | SaveSnippet | InsertSnippet | RenameSnippet | RemoveSnippet | SetKeyColor | SetKeyCustomColor | SetAllowAbort | SetDontRepeat | SelectTab | StoreScript | CheckScript | StoreHeader;

export type CoreMessage = HelloReply | State | Reply | ErrorMessage | Question | FlushRequest | Status | Progress | SaveStep | SaveResult;

export type FlushEdit = StoreScript | RenameKey | StoreHeader;

export type HexColor = string;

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

/**
 * The answer to ``FlushRequest`` ``id``: every text edit the UI has not sent yet, in order (often none).
 *
 * The core runs them before its operation goes on, as if they had come as commands; one whose
 * selection changed since is dropped, as its command would be ``invalid``.
 */
export interface Flushed {
  readonly type: 'flushed';
  readonly id: number;
  readonly edits: readonly FlushEdit[];
}

/** Send the current ``State`` again, operation included. A UI sends it on every page load. */
export interface GetState {
  readonly name: 'get_state';
}

/** Commit every change in the open folder. */
export interface GitCommit {
  readonly name: 'git_commit';
  readonly message: string;
}

export interface GitInit {
  readonly name: 'git_init';
}

export interface GitPull {
  readonly name: 'git_pull';
}

export interface GitPush {
  readonly name: 'git_push';
}

export interface GitRefresh {
  readonly name: 'git_refresh';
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
 * Waits for a running stdlib fetch first, so the compile uses the fetched stdlib.
 */
export interface Save {
  readonly name: 'save';
}

/**
 * Write the open pad copy to its duckyPad (F8 §4), through every check and question of Save.
 *
 * Unsaved edits are saved into the copy first; a Save that fails or is cancelled stops Deploy. The
 * scan looks only for the copy's pad: none found shows "Connect failed" and writes nothing. Then
 * the questions of a Save to a duckyPad (``Delete profiles?``, the stale key files, ``save_preview``
 * with ``SavePreview.pad_changed``), the device backup, the sync, the reboot. The editor stays on the
 * copy. Refused with a ``showerror`` when no linked copy is open, or its files did not load after a pull.
 */
export interface Deploy {
  readonly name: 'deploy';
}

/** Open the pad copy whose folder under ``pads/`` is ``folder`` (F8 §6); asks about unsaved edits first. */
export interface OpenPadCopy {
  readonly name: 'open_pad_copy';
  readonly folder: string;
}

/** "New pad copy": an empty copy of ``model`` named ``name`` (the model's name when null), then open it. */
export interface NewPadCopy {
  readonly name: 'new_pad_copy';
  readonly model: 'pro' | '2020';
  readonly pad_name?: string | null;
}

/** "Rename pad copy": the open copy's name (``pad.json``); its folder keeps its name. */
export interface RenamePadCopy {
  readonly name: 'rename_pad_copy';
  readonly pad_name: string;
}

/**
 * Settings "Profile library folder" (F8 §1): the folder of the pad copies; null for the default.
 *
 * The page sends it at every start. While nothing is open, the core then reopens the copy that
 * ``last_open.json`` names under that folder (F8 §8). It moves and deletes nothing.
 */
export interface SetLibraryRoot {
  readonly name: 'set_library_root';
  readonly path?: string | null;
}

/**
 * Import: ask for a ``duckyPad_Profile.zip`` and add its profile at the end (``save_flow.import_profile``).
 *
 * The questions are a ``showinfo``, then an ``askopenfilename``. While ``State.editable`` is
 * False it shows one ``showerror`` and changes nothing.
 */
export interface ImportProfile {
  readonly name: 'import_profile';
}

/**
 * Export: save every profile to the temp folder, zip the ``profiles`` rows into ``folder`` (``export_flow.save_and_zip``).
 *
 * ``profiles`` are rows of ``State.profile_names`` (the rows the user picked to export); an
 * empty list does nothing. ``folder`` None asks the UI for one (an ``askdirectory`` question titled
 * ``Export Location``); Cancel does nothing. Waits for a running stdlib fetch first, as Save does.
 */
export interface ExportProfiles {
  readonly name: 'export_profiles';
  readonly profiles: readonly number[];
  readonly folder?: string | null;
}

/**
 * May the window close? The shell sends it when the user closes the window, and closes only on ``ok``.
 *
 * An operation like the others, so while one runs it is refused (``refused``). Otherwise the
 * core asks the UI to flush its pending text (``FlushRequest``), then, with unsaved changes,
 * asks the close question (``askyesno_warning``, No by default). ``ok`` means close now; No,
 * or no answer, replies ``cancelled``. The only command taken without an accepted ``hello``:
 * with no page attached there is no flush, and unsaved changes reply ``cancelled`` (reload the
 * page to answer). The core does not exit: it ends at end of file on stdin.
 */
export interface CloseRequest {
  readonly name: 'close_request';
}

/**
 * F17: put a firmware file on a duckyPad, with every check of the CLI's ``flash`` first (``flash.flash``).
 *
 * ``source`` ``latest`` downloads upstream's newest official file for the pad's model; ``file`` takes the
 * local file ``path``, and ``path`` None asks the UI for one (an ``askopenfilename`` titled
 * ``Select a firmware file``; Cancel does nothing). The pad is the connected duckyPad while one is
 * connected, else the one duckyPad the scan finds, so a pad whose firmware the gate refused can be
 * updated too. It flushes first, as every operation. ``flash``'s questions are ``askyesno_warning`` (no
 * answer is No, which writes nothing); a Pro gets ``Update firmware`` last, before its first write, and
 * before it ``Unsaved changes`` when the connected Pro is the target and the model has unsaved changes.
 * A Pro then gets the file on its card and restarts; the core waits up to 300 s for a key press on the
 * pad, and each step comes as a ``progress`` line. A duckyPad 2020 gets its file checked and the
 * manual DFU steps in a ``showinfo``; nothing is written to it. The end is one ``showinfo`` (the new
 * version answered) or ``showerror`` (it stopped, and how to recover); a question answered No ends with
 * no message. Once the copy to a Pro's card started, ended well or not, the firmware label is
 * "Firmware: Unknown"; when that Pro is the connected one, ``State.editable`` goes False (the model stays
 * loaded) and Save is refused until the next Connect or folder load. A flash that wrote nothing leaves
 * the state as it was.
 */
export interface FlashFirmware {
  readonly name: 'flash_firmware';
  readonly source: 'latest' | 'file';
  readonly path?: string | null;
}

/**
 * The header editor's "Fetch Latest": download the latest stdlib in the background (``fetch_latest_stdlib``).
 *
 * Returns at once; ``State.stdlib_fetch`` shows it running, then its result. Nothing while one runs.
 * It needs nothing loaded.
 */
export interface FetchStdlib {
  readonly name: 'fetch_stdlib';
}

/**
 * Open one of the app's web pages in the browser (``web_links``): a resource link, a doc, the release list.
 *
 * On Linux as root no browser starts: the URL goes to the console and a ``showinfo`` says so (B70).
 * It needs nothing loaded. ``firmware_update`` is the firmware label's click (D8): the connected
 * duckyPad's update page while ``State.fw_update`` offers one, else nothing.
 */
export interface OpenLink {
  readonly name: 'open_link';
  readonly link: 'user_manual' | 'autoswitcher' | 'discord' | 'troubleshooting' | 'store' | 'duckypad_pro' | 'duckyscript_docs' | 'stdlib_docs' | 'releases' | 'firmware_update';
}

/**
 * Show an app-data folder in the OS file browser: ``backups``, the ``stdlib`` cache or ``logs``.
 *
 * ``backups`` first shows a ``showinfo`` ("All your backups are here!"). ``logs`` is ``log_setup.LOG_DIR``,
 * where the core writes its log (F16). It needs nothing loaded.
 */
export interface OpenAppFolder {
  readonly name: 'open_app_folder';
  readonly folder: 'backups' | 'stdlib' | 'logs';
}

/**
 * How many model backups a finished Save keeps (F10, an app setting).
 *
 * The core starts with ``DUCKYPAD_BACKUP_KEEP`` or its default; this replaces it for every later
 * Save until the core ends (``State.settings``). It needs nothing loaded.
 */
export interface SetBackupKeep {
  readonly name: 'set_backup_keep';
  readonly keep: number;
}

/**
 * Whether Save shows what it will change and waits for an OK before it writes (F21, an app setting).
 *
 * The core starts with it on; this replaces it for every later Save until the core ends
 * (``State.settings``). Off, Save asks no preview question. It needs nothing loaded.
 */
export interface SetSavePreview {
  readonly name: 'set_save_preview';
  readonly on: boolean;
}

/**
 * Settings "Show Deploy preview" (F8 S4): whether Deploy shows what it will change and waits for an OK.
 *
 * The core starts with it on; this replaces it for every later Deploy until the core ends
 * (``State.settings``). Off, Deploy still shows the preview when the pad changed since the last
 * Deploy. It needs nothing loaded.
 */
export interface SetDeployPreview {
  readonly name: 'set_deploy_preview';
  readonly on: boolean;
}

/** Select profile ``index`` (0-based): expansion module 1, no key selected (``key_grid_flow.select_profile``). */
export interface SelectProfile {
  readonly name: 'select_profile';
  readonly index: number;
}

/**
 * New: insert an empty profile after the selected one (or at the end) and select it (``add_profile``).
 *
 * ``new_name`` is cleaned by ``profile_store.clean_input`` (15 bytes); a name
 * that cleans to nothing or clashes with another profile, or a full list, changes nothing.
 */
export interface NewProfile {
  readonly name: 'new_profile';
  readonly new_name: string;
}

/** Duplicate: copy the selected profile under ``new_name`` right after it, and select the copy (``duplicate_selected``). */
export interface DuplicateProfile {
  readonly name: 'duplicate_profile';
  readonly new_name: string;
}

/** Rename the selected profile (``rename_selected``); a clash with another profile changes nothing. */
export interface RenameProfile {
  readonly name: 'rename_profile';
  readonly new_name: string;
}

/**
 * Remove the selected profile after an ``askyesno_warning`` question (``remove_selected``).
 *
 * The row that took its place is selected; after removing the last row the new last row is
 * selected (owner decision, edge case PR-7). Removing the only profile selects nothing.
 */
export interface RemoveProfile {
  readonly name: 'remove_profile';
}

/** Move the selected profile one row up or down, keeping it selected (``shift_up``, ``shift_down``). */
export interface MoveProfile {
  readonly name: 'move_profile';
  readonly direction: 'up' | 'down';
}

/**
 * Select profile ``source``, then move it to row ``target`` one row at a time (``shift_up``, ``shift_down``).
 *
 * The drag reorder, "Move to position" and the keyboard move of the new UI (edge case PR-17).
 * Both rows are 0-based and must exist; the moved profile stays selected.
 */
export interface MoveProfileTo {
  readonly name: 'move_profile_to';
  readonly source: number;
  readonly target: number;
}

/** The selected profile's background colour (``pick_bg_color``); it becomes the colour "Custom Key Color" uses. */
export interface SetProfileColor {
  readonly name: 'set_profile_color';
  readonly color: HexColor;
}

/** The selected profile's key-down colour (``pick_kd_color``); nothing while the custom key-down colour is off. */
export interface SetKeydownColor {
  readonly name: 'set_keydown_color';
  readonly color: HexColor;
}

/** "Custom Key-down Color": on takes the last picked colour, off the firmware default (``set_kd_color_enabled``). */
export interface SetKeydownColorEnabled {
  readonly name: 'set_keydown_color_enabled';
  readonly enabled: boolean;
}

/** "Dim Unused Keys" of the selected profile (``set_dim_unused``). */
export interface SetDimUnused {
  readonly name: 'set_dim_unused';
  readonly value: boolean;
}

/** Both half-step boxes of the selected profile (``set_halfstep``); the first one asks a one-time ``showinfo``. */
export interface SetHalfstep {
  readonly name: 'set_halfstep';
  readonly upper: boolean;
  readonly lower: boolean;
}

/** Rotate: the selected profile's layout, then the selected key is clicked again (``key_grid_flow.rotate``). */
export interface SetLandscape {
  readonly name: 'set_landscape';
  readonly value: boolean;
}

/**
 * Click slot ``slot`` (``key_grid_flow.click_key``): select it, the On Press tab, and check its script.
 *
 * ``slot`` is one of ``State.visible_slots``. An empty slot is selected too: a ``rename_key`` then makes a key.
 */
export interface SelectKey {
  readonly name: 'select_key';
  readonly slot: number;
}

/**
 * Drag the key in ``source`` onto ``destination`` (both in ``State.visible_slots``): the two slots swap.
 *
 * ``destination`` is then selected (``key_grid_flow.start_drag`` and ``release_drag``).
 */
export interface MoveKey {
  readonly name: 'move_key';
  readonly source: number;
  readonly destination: number;
}

/** The expansion module's + and - buttons; after the last module comes the first (``next_page``, ``previous_page``). */
export interface TurnPage {
  readonly name: 'turn_page';
  readonly direction: 'next' | 'previous';
}

/**
 * The key name box's text: name the selected key, or make a key in an empty slot (``key_config_flow.rename_key``).
 *
 * Two lines, each cleaned and cut to 7 characters; line 2 is ignored on a 2020; an
 * empty line 1 changes nothing (use ``remove_key``). ``profile`` and ``slot`` are the
 * selection the text was typed for: when it changed since, the command is ``invalid``
 * and changes nothing (a late debounced text never lands on another key).
 */
export interface RenameKey {
  readonly name: 'rename_key';
  readonly profile: number;
  readonly slot: number;
  readonly text: string;
}

/** Empty the selected slot, without a question (``key_config_flow.remove_key``). */
export interface RemoveKey {
  readonly name: 'remove_key';
}

/**
 * Undo the last model edit, shown as ``State.history.undo`` (owner round 2, items 20 and 35; ``history``).
 *
 * Every profile and key edit is undoable: a key made on an empty slot (with the text typed into it), Remove key,
 * a rename, a colour, the options, a key moved or pasted, a profile added, imported, duplicated, renamed, moved or
 * removed, and the profile settings. The model goes back as it was and the selection goes where the edit was.
 * ``invalid`` when ``State.history.undo`` is None.
 */
export interface Undo {
  readonly name: 'undo';
}

/** Redo the last undone edit, shown as ``State.history.redo``; a new edit clears it. ``invalid`` when None. */
export interface Redo {
  readonly name: 'redo';
}

/**
 * Put the key in ``slot`` (one of ``State.visible_slots``) of the selected profile on the in-app clipboard (F22b).
 *
 * The key's label lines, colour, options and both scripts; ``State.clipboard`` then shows it.
 * Nothing goes on the OS clipboard. ``invalid`` for an empty slot; the model does not change.
 */
export interface CopyKey {
  readonly name: 'copy_key';
  readonly slot: number;
}

/**
 * Put the clipboard's key in ``slot`` (one of ``State.visible_slots``) of the selected profile, then select it (F22b).
 *
 * A key in ``slot`` is replaced; ``undo`` brings it back.
 * The pasted key compiles and saves as its new slot's key. ``invalid`` while ``State.clipboard`` is None.
 */
export interface PasteKey {
  readonly name: 'paste_key';
  readonly slot: number;
}

/**
 * Copy the key in ``slot`` of the selected profile into the next empty shown key slot after it (owner round 2, 36).
 *
 * The copy has the key's label lines, colour, options and both scripts; it is selected and ``undo`` takes it back.
 * The clipboard does not change. Knob slots are skipped. ``invalid`` for an empty slot or with no empty slot left.
 */
export interface DuplicateKey {
  readonly name: 'duplicate_key';
  readonly slot: number;
}

/**
 * Keep a key in the snippet library as ``snippet_name``: the key in ``slot`` of the selected profile, or with ``slot``
 * None the clipboard's key (``State.clipboard``).
 *
 * ``snippet_name`` is taken in NFC without its outer spaces; it must be 1 to 40 characters on one line, and no
 * other snippet may have it (case ignored). ``invalid`` for a bad or taken name, an empty slot, an empty
 * clipboard, a key too large for a snippet file (1 MiB), or a disk error;
 * then the library is as it was. A save from the clipboard works with nothing loaded.
 */
export interface SaveSnippet {
  readonly name: 'save_snippet';
  readonly snippet_name: string;
  readonly slot: number | null;
}

/**
 * Put snippet ``id``'s key in ``slot`` of the selected profile and select it, as ``paste_key`` does.
 *
 * A key in ``slot`` is replaced; ``undo`` brings it back.
 * The clipboard does not change. ``invalid`` for an unknown ``id`` or a slot the grid does not show.
 */
export interface InsertSnippet {
  readonly name: 'insert_snippet';
  readonly id: string;
  readonly slot: number;
}

/** Rename snippet ``id`` to ``snippet_name`` (the rules of ``SaveSnippet``). Works with nothing loaded. */
export interface RenameSnippet {
  readonly name: 'rename_snippet';
  readonly id: string;
  readonly snippet_name: string;
}

/** Delete snippet ``id`` from the library and its file. No undo. Works with nothing loaded. */
export interface RemoveSnippet {
  readonly name: 'remove_snippet';
  readonly id: string;
}

/** The selected key's colour (``pick_key_color``); it becomes the colour "Custom Key Color" uses. */
export interface SetKeyColor {
  readonly name: 'set_key_color';
  readonly color: HexColor;
}

/** "Custom Key Color": on takes the last picked colour, off the profile's background (``set_custom_color``). */
export interface SetKeyCustomColor {
  readonly name: 'set_key_custom_color';
  readonly enabled: boolean;
}

/** "Press Any Key to Abort" of the selected key (``set_allow_abort``). */
export interface SetAllowAbort {
  readonly name: 'set_allow_abort';
  readonly value: boolean;
}

/** "Disable Auto-Repeat" of the selected key (``set_dont_repeat``). */
export interface SetDontRepeat {
  readonly name: 'set_dont_repeat';
  readonly value: boolean;
}

/**
 * The On Press or On Release tab (``show_press_script``, ``show_release_script``; the first release asks a ``showinfo``).
 *
 * It runs no check: send ``check_script`` after it to check the shown script.
 */
export interface SelectTab {
  readonly name: 'select_tab';
  readonly tab: 'press' | 'release';
}

/**
 * The script box's text, as CodeMirror gives it, into the shown script of the selected key (``store_edit``).
 *
 * The core adds one line break at the end, the form the model keeps a script in.
 * ``profile``, ``slot`` and ``tab`` are the selection the text was typed for: when any changed
 * since (a key command clicks the key again, which shows On Press), the command is ``invalid``
 * and changes nothing. Send it once per pause in typing, then ``check_script``.
 */
export interface StoreScript {
  readonly name: 'store_script';
  readonly profile: number;
  readonly slot: number;
  readonly tab: 'press' | 'release';
  readonly text: string;
}

/**
 * Compile the shown script and put the result in ``KeyEditor.check`` (``script_editor_flow.check_syntax``).
 *
 * An edit, not a query: it reads the live model and compiles on the flow thread, after the
 * ``store_script`` before it. Unless ``force``, a listing that was checked last is not checked
 * again; send ``force`` after the user header changed.
 */
export interface CheckScript {
  readonly name: 'check_script';
  readonly force?: boolean;
}

/** The header editor's text: store it as the user header and check it (``header_check.store_and_check``). */
export interface StoreHeader {
  readonly name: 'store_header';
  readonly text: string;
}

/**
 * The core's answer to ``Hello``. ``accepted`` is False when the protocols differ; the UI then stays detached.
 *
 * ``keywords``: the compiler's names, sent once per hello, since they change only with the compiler pin.
 */
export interface HelloReply {
  readonly type: 'hello';
  readonly protocol: number;
  readonly accepted: boolean;
  readonly pid: number;
  readonly frozen: boolean;
  readonly keywords: Keywords;
}

/**
 * What the UI shows. ``version`` grows with every state the core sends; a lower one is stale.
 *
 * ``operation`` names the running operation, None when idle; ``other_session`` (``OTHER_SESSION``)
 * while another core holds the one-core lock, until this core gets it. ``unsaved`` is
 * ``Session.has_unsaved_changes``. ``target_unknown`` is True from the start of a Save's sync
 * until a Save ends well (``session.TargetUnknown``, B144): the target may hold old and new
 * files, so the UI says to Save again. ``editable`` is False until a load and after a failed
 * Connect (the UI disables its edit controls and Save then); every edit is refused meanwhile.
 * ``loads`` counts the loads: when it grows, the UI drops the text it kept, also for the same ``root_path``.
 * ``max_profiles`` is the target model's profile limit (63 on a Pro, 31 on a 2020).
 * ``profile_summaries`` has a row per row of ``profile_names``.
 * ``visible_slots`` are the slots the grid shows: the model's (B13) and the shown expansion
 * module's (``expansion_page``, 0 to 3). ``key_name_limit`` is None while no profile is selected.
 * ``user_header`` is the user header as the header editor shows it; ``header_check`` the
 * result of the last ``store_header``. ``app_update`` is None when the core runs no update
 * check (no ``--app-version`` at start); ``stdlib_fetch`` is None before the first "Fetch Latest".
 * ``history`` is what ``undo`` and ``redo`` would do.
 * ``clipboard`` is the key ``paste_key`` pastes, None until a ``copy_key`` (in-app only, kept across loads).
 * ``snippets`` is the snippet library (F22d), by name without case; it outlasts loads and restarts.
 * ``fw_update`` is the firmware update label of the connected duckyPad (D8).
 * ``connect_hint`` is set by a Connect whose scan found no duckyPad it could open, and cleared by
 * one whose scan found one (F18 R8). ``backups_dir`` is the folder Save writes its backups to.
 * ``settings`` are the app settings (``AppSettings``).
 * F8: ``pad_copy`` is the open pad copy, null for an opened folder or nothing; Save then writes the copy
 * and ``deploy`` writes its pad. ``pad_connected``: the last Connect or Deploy found the copy's pad.
 * ``deploy_line`` is the status bar's Deploy line (null without a copy); ``marks`` the unsaved marks.
 * ``pad_copies`` is the pad list: every copy in the library folder, as read after the last F8 command.
 */
export interface State {
  readonly type: 'state';
  readonly version: number;
  readonly operation: string | null;
  readonly unsaved: boolean;
  readonly target_unknown: boolean;
  readonly root_path: string;
  readonly loads: number;
  readonly device_model: DeviceModel;
  readonly connection: ConnectionKind;
  readonly profile_names: readonly string[];
  readonly profile_summaries: readonly ProfileSummary[];
  readonly editable: boolean;
  readonly max_profiles: number;
  readonly selected_profile: number | null;
  readonly profile: ProfileView | null;
  readonly expansion_page: number;
  readonly visible_slots: readonly number[];
  readonly key_name_limit: KeyNameLimitKind | null;
  readonly selected_key: number | null;
  readonly tab: ScriptTab;
  readonly key_editor: KeyEditor | null;
  readonly history: EditHistory;
  readonly clipboard: KeyClipView | null;
  readonly snippets: readonly SnippetView[];
  readonly user_header: string;
  readonly header_check: EditorCheck | null;
  readonly app_update: AppUpdate | null;
  readonly stdlib_fetch: StdlibFetch | null;
  readonly fw_update: FirmwareUpdate;
  readonly connect_hint: ConnectHint | null;
  readonly backups_dir: string;
  readonly settings: AppSettings;
  readonly git: GitView | null;
  readonly pad_copy: PadCopyView | null;
  readonly pad_connected: boolean;
  readonly deploy_line: DeployLineView | null;
  readonly marks: UnsavedMarksView;
  readonly pad_copies: readonly LibraryCopyView[];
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
 * Questions come one at a time. ``choices`` holds the rows of ``pick_device`` as text, and
 * ``devices`` the same rows as columns; both are empty for every other kind. ``buttons``: what the
 * buttons say; null leaves the UI's Yes and No, OK and Cancel, or OK. ``preview``: what Save will change,
 * for ``save_preview`` only (F21). ``diff``: the profile lists of ``connect_diff`` only (F8); its ``choices``
 * are the answers' labels.
 */
export interface Question {
  readonly type: 'question';
  readonly id: number;
  readonly kind: QuestionKind;
  readonly title: string | null;
  readonly message: string | null;
  readonly choices: readonly string[];
  readonly devices: readonly DeviceChoice[];
  readonly buttons: QuestionButtons | null;
  readonly preview: SavePreview | null;
  readonly diff: ConnectDiff | null;
}

/**
 * Before an operation (and a close) the core asks for the UI's pending text edits; answer with ``Flushed``.
 *
 * The operation waits for the answer. Like a question, no answer (end of file, a new ``hello``,
 * a failed write) cancels the operation (D17): a Save never writes without the text the UI held.
 */
export interface FlushRequest {
  readonly type: 'flush';
  readonly id: number;
}

/** The status line's new text. */
export interface Status {
  readonly type: 'status';
  readonly text: string;
}

/** A progress line of a long device or file step: the 2020's SD dump, the sync, the wait for the Pro's drive. */
export interface Progress {
  readonly type: 'progress';
  readonly text: string;
}

/** Save started ``step``. ``steps`` are the steps a Save to this target runs when it ends well, in order. */
export interface SaveStep {
  readonly type: 'save_step';
  readonly step: SaveStepName;
  readonly steps: readonly SaveStepName[];
}

/**
 * What Save's sync changed on the target, sent once it ended: the profile names it added, changed and removed,
 * each sorted; ``other``: it also changed files outside the profile folders (the profile list, the user header).
 */
export interface SaveResult {
  readonly type: 'save_result';
  readonly added: readonly string[];
  readonly changed: readonly string[];
  readonly removed: readonly string[];
  readonly other: boolean;
}

/**
 * The app settings the core holds: ``backup_keep``, how many model backups a finished Save keeps
 * (``SetBackupKeep``; at start ``DUCKYPAD_BACKUP_KEEP`` or 20), ``ui_scale``, ``DUCKYPAD_UI_SCALE``
 * or 1 (A4), which the UI takes as its default zoom, ``save_preview``, whether Save to an opened folder
 * asks the ``save_preview`` question before it writes (``SetSavePreview``; on at start, F21),
 * ``deploy_preview``, whether Deploy asks it (``SetDeployPreview``; on at start, F8 S4; a pad changed since
 * the last Deploy is always shown), and ``library_root``, the folder of the pad copies (``SetLibraryRoot``;
 * ``~/.duckypad_config`` at start, F8).
 */
export interface AppSettings {
  readonly backup_keep: number;
  readonly ui_scale: number;
  readonly save_preview: boolean;
  readonly deploy_preview: boolean;
  readonly library_root: string;
}

/**
 * The app update label: "This app (<version>): Checking...", then the check's result.
 *
 * ``update_available`` marks the label that offers the update. ``tag`` is the newest release's tag while
 * ``update_available``, else None: the shell installs that release (F2 6.1).
 */
export interface AppUpdate {
  readonly text: string;
  readonly update_available: boolean;
  readonly tag: string | null;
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

/**
 * Connect's ``connect_diff`` question (F8 §3, case D): the profiles changed on the duckyPad and in the copy
 * since the last Deploy, and the ones only on one side; each list is cut at 12 with "and N more".
 */
export interface ConnectDiff {
  readonly changed_on_pad: readonly string[];
  readonly only_on_pad: readonly string[];
  readonly only_in_copy: readonly string[];
  readonly changed_in_copy: readonly string[];
}

/**
 * Why the last Connect's scan loaded nothing (``title``) and what to try (``text``) (``connect_prompts.scan_hint``).
 *
 * No duckyPad found, or one found that could not be opened: then ``text`` is the Input Monitoring
 * hint on macOS, the udev rule hint on Linux, and the core's tips on Windows.
 */
export interface ConnectHint {
  readonly title: string;
  readonly text: string;
}

/** How the loaded profiles reach their target: none yet, a local folder, the Pro's drive, or 2020 HID files. */
export type ConnectionKind = 'none' | 'local_dir' | 'usb_drive' | 'hid';

/**
 * The status bar's Deploy line (F8 §7): ``on_pad``, ``not_deployed`` (``profiles`` differ from the pad as
 * the last Deploy left it), ``pad_changed`` (since the last Deploy) or ``never_deployed``.
 */
export interface DeployLineView {
  readonly state: 'on_pad' | 'not_deployed' | 'pad_changed' | 'never_deployed';
  readonly profiles: number;
}

/** A row of the device picker as its columns: the model's name, the serial and the firmware version. */
export interface DeviceChoice {
  readonly model: string;
  readonly serial: string;
  readonly firmware: string;
}

export type DeviceModel = 'unknown' | 'pro' | 'dp20';

/**
 * What Undo and Redo would do (``history``): the label of the edit, such as "new key" or "rename profile".
 *
 * ``undo`` is None with nothing to undo, ``redo`` None with nothing to redo.
 */
export interface EditHistory {
  readonly undo: string | null;
  readonly redo: string | null;
}

/** A syntax check's result: ``text`` under the box, ``ok``, and ``line`` (from 1) to mark, None for none. */
export interface EditorCheck {
  readonly ok: boolean;
  readonly text: string;
  readonly line: number | null;
}

/**
 * ``refused``: another operation runs. ``no_hello``: no accepted ``Hello`` yet.
 * ``bad_message``: the line is not a valid message. ``invalid``: an edit that does not fit the
 * state (nothing editable, a profile or slot that does not exist); it changed nothing.
 * ``cancelled``: the user said No to going on (a close with unsaved changes), or no UI answered a
 * question the command could not go on without (``FlushRequest``); it changed nothing.
 * ``internal``: a bug in the core; the core keeps running.
 */
export type ErrorCode = 'refused' | 'cancelled' | 'invalid' | 'no_hello' | 'bad_message' | 'internal';

export interface ErrorInfo {
  readonly code: ErrorCode;
  readonly message: string;
}

/**
 * The firmware update label: "Firmware: Unknown" until Connect, then the firmware check's result (D8).
 *
 * It names the connected duckyPad's firmware; with no duckyPad connected (nothing loaded, a local
 * folder, a duckyPad the firmware gate refused) it is "Firmware: Unknown". ``update_available``
 * marks the label that offers the model's update page (``open_link`` ``firmware_update``).
 */
export interface FirmwareUpdate {
  readonly text: string;
  readonly update_available: boolean;
}

/**
 * The open folder's repository; ``repo`` False: it has none. ``error`` is why Git could not tell.
 *
 * ``remote_name`` is ``owner/repo`` on GitHub (``on_github``). A detached HEAD has no ``branch``.
 */
export interface GitView {
  readonly repo: boolean;
  readonly error: string | null;
  readonly branch: string | null;
  readonly upstream: string | null;
  readonly ahead: number;
  readonly behind: number;
  readonly changed: number;
  readonly conflicts: boolean;
  readonly last_commit: string | null;
  readonly remote_name: string | null;
  readonly on_github: boolean;
}

/**
 * The key ``copy_key`` put on the in-app clipboard, as ``paste_key`` would paste it (F22b).
 *
 * ``name`` and ``name_line2`` are its label lines; ``color`` its own colour (``#rrggbb``), None
 * for the profile's.
 */
export interface KeyClipView {
  readonly name: string | null;
  readonly name_line2: string | null;
  readonly color: string | null;
}

/**
 * The selected slot: the name box's text and the shown tab's script.
 *
 * ``exists`` is False for an empty slot (the UI then shows a hint instead of the scripts).
 * ``check`` is the last syntax check of the shown script: None before one and for an empty slot.
 */
export interface KeyEditor {
  readonly slot: number;
  readonly exists: boolean;
  readonly name_text: string;
  readonly script: string;
  readonly check: EditorCheck | null;
}

/** Which key-name hint to show: 5 letters on a Pro upright, 4 rotated, 7 and one line on a 2020 (KY-4). */
export type KeyNameLimitKind = 'portrait' | 'landscape' | 'dp20';

/**
 * A slot of the selected profile that holds a key, without its scripts.
 *
 * ``number`` is the key's file number on the target (``key<number>.txt``): the slot plus one
 * on a Pro, the 2020 number on a 2020 (Pro key 5 is 2020 key 4), None when the target has
 * no such key (KY-24). ``name`` and ``name_line2`` are the label lines as loaded (None when
 * the file has none); ``label``, ``background`` and ``foreground`` are what the grid shows
 * (``key_grid_flow.key_face``: cleaned text, the key's or the profile's colour, ``black`` or
 * ``white`` text). ``color`` is the key's own colour, None for the profile's background.
 * ``has_press_script`` and ``has_release_script`` mark a script that is not blank; ``problems``
 * counts the key's scripts Save would refuse to compile (``script_problems.key_problems``).
 */
export interface KeyView {
  readonly slot: number;
  readonly number: number | null;
  readonly name: string | null;
  readonly name_line2: string | null;
  readonly label: string;
  readonly background: string;
  readonly foreground: string;
  readonly color: string | null;
  readonly allow_abort: boolean;
  readonly dont_repeat: boolean;
  readonly has_press_script: boolean;
  readonly has_release_script: boolean;
  readonly problems: number;
}

/**
 * The names the pinned compiler knows (``compiler_names``), for the action builder (F19).
 *
 * ``modifiers``, ``keys``, ``media_keys`` and ``mouse_buttons`` are the key names a line of keys takes;
 * ``combo_chars`` the characters it takes after its first name (``CTRL c``). ``commands`` and ``functions``
 * are the other words that start a line (``NEXT_PROFILE``, ``OLED_PRINT``).
 */
export interface Keywords {
  readonly modifiers: readonly string[];
  readonly keys: readonly string[];
  readonly media_keys: readonly string[];
  readonly mouse_buttons: readonly string[];
  readonly combo_chars: readonly string[];
  readonly commands: readonly string[];
  readonly functions: readonly string[];
}

/**
 * One row of the pad list (F8 §6): a copy under ``<library>/pads/``. ``pad_name`` and ``model`` are null
 * when its ``pad.json`` is missing or unreadable; ``serial`` is null until a pad is linked, and
 * ``last_deploy`` (ISO 8601) until a Deploy finished.
 */
export interface LibraryCopyView {
  readonly folder: string;
  readonly pad_name: string | null;
  readonly model: 'pro' | '2020' | null;
  readonly serial: string | null;
  readonly last_deploy: string | null;
}

/**
 * The open pad copy: its ``folder`` name under ``pads/``, ``pad_name``, ``model``, the pad's ``serial``
 * (null until its first Connect links it) and when it was last deployed (ISO 8601, null for never).
 */
export interface PadCopyView {
  readonly folder: string;
  readonly pad_name: string;
  readonly model: 'pro' | '2020';
  readonly serial: string | null;
  readonly last_deploy: string | null;
}

/** One row of the profile list: ``changed`` since the copy was saved, and its changed key ``slots``. */
export interface ProfileMarksView {
  readonly changed: boolean;
  readonly slots: readonly number[];
}

/**
 * A row of the profile list beside its name: the background colour, the keys and their problems.
 *
 * ``keys`` counts the slots that hold a key; ``problems`` is the sum of their ``KeyView.problems``, or None
 * until the core has checked the profile's scripts between commands (B202; the shown profile is always counted).
 */
export interface ProfileSummary {
  readonly bg_color: string;
  readonly keys: number;
  readonly problems: number | null;
}

/**
 * The selected profile: its settings and every slot that holds a key.
 *
 * ``kd_color`` None means the custom key-down colour is off. An empty slot is drawn in
 * ``bg_color``, or in the UI's own dim colour when ``dim_unused`` (``key_grid_flow.redraw_keys``).
 */
export interface ProfileView {
  readonly name: string;
  readonly bg_color: string;
  readonly kd_color: string | null;
  readonly dim_unused: boolean;
  readonly landscape: boolean;
  readonly upper_halfstep: boolean;
  readonly lower_halfstep: boolean;
  readonly keys: readonly KeyView[];
}

/**
 * What a question's buttons say (F18 R7).
 *
 * ``yes`` is the button that answers ``true`` (OK; the one button of a message), ``no`` the one that
 * answers ``false`` (Cancel), null for a message. ``danger``: ``yes`` deletes or discards data.
 */
export interface QuestionButtons {
  readonly yes: string;
  readonly no: string | null;
  readonly danger: boolean;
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
 * ``save_preview``: a bool, True to Save what ``Question.preview`` lists (F21); no answer is False, so Save stops.
 * ``connect_diff``: the index of the chosen answer of ``choices`` (0 uses the duckyPad's profiles, 1 keeps the
 * copy), -1 for Cancel, also when no UI answers; ``Question.diff`` lists the profiles (F8).
 */
export type QuestionKind = 'askyesno' | 'askokcancel' | 'askyesno_warning' | 'showinfo' | 'showerror' | 'showwarning' | 'askdirectory' | 'askopenfilename' | 'pick_device' | 'save_preview' | 'connect_diff';

/**
 * What Save's sync will change on the target, shown before it writes (F21, ``QuestionKind.SAVE_PREVIEW``): the
 * profile names it adds, changes and removes, each sorted; ``other``: it also changes files outside the profile
 * folders (the profile list, the user header). ``pad_changed``: at Deploy (F8), the profiles changed on the
 * duckyPad since the last Deploy, which Deploy replaces (the device backup keeps them); empty for a Save.
 */
export interface SavePreview {
  readonly added: readonly string[];
  readonly changed: readonly string[];
  readonly removed: readonly string[];
  readonly other: boolean;
  readonly pad_changed: readonly string[];
}

/**
 * A step of Save the UI shows (F18 R9). ``backup`` writes the new backup and copies the target's files next to
 * it, ``write`` makes the target equal to the backup, ``eject`` and ``reboot`` follow on a duckyPad.
 */
export type SaveStepName = 'compile' | 'backup' | 'write' | 'eject' | 'reboot';

/** The script editor's tab: the On Press or the On Release script. */
export type ScriptTab = 'press' | 'release';

/**
 * A snippet as the library lists it: its ``id``, its ``name``, and its key's look.
 *
 * ``key_name`` and ``key_name_line2`` are the key's label lines; ``color`` its own colour
 * (``#rrggbb``), None for the colour of the profile it goes into.
 */
export interface SnippetView {
  readonly id: string;
  readonly name: string;
  readonly key_name: string | null;
  readonly key_name_line2: string | null;
  readonly color: string | null;
}

/**
 * The header editor's "Fetch Latest": ``running`` until it ends, then ``result`` (a ``stdlib_fetch_result`` name).
 *
 * The UI shows the result itself.
 */
export interface StdlibFetch {
  readonly running: boolean;
  readonly result: string | null;
}

/**
 * The unsaved marks (F8 §7): a row per ``State.profile_names`` row, the ``removed`` profiles, an edited
 * ``header``, and ``count`` ("N unsaved": marked rows, removed profiles and the header).
 */
export interface UnsavedMarksView {
  readonly profiles: readonly ProfileMarksView[];
  readonly removed: number;
  readonly header: boolean;
  readonly count: number;
}
