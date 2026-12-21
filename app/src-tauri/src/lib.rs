//! The shell of the new UI (F2): opens the window, starts the Python core and passes its
//! messages. The rules are in docs/f2-new-ui/core-protocol.md.
//!
//! - The core runs in its own process group, so a Ctrl+C in the terminal of `tauri dev`
//!   (or a signal to the shell's group) never reaches it in the middle of a Save.
//! - The shell never kills the core. When the shell exits or dies, the core's stdin ends;
//!   the core finishes what it runs and exits by itself (README rule 4).
//! - stdout of the core: one JSON message per line, emitted to the page as event `core`.
//!   A line that is not JSON goes out as `core-garbage`.
//! - stderr of the core: appended to `<app log dir>/core.log`, moved to `core.log.1` at start
//!   when it is over 1 MB (`core_log`). A dev build also echoes it and
//!   every protocol line (`[core <]` to the core, `[core >]` from it) to the terminal.
//! - The end of the core process goes out as `core-exit` with its exit code. `core_status`
//!   tells a page that loads later what happened before it listened.
//! - Closing the window (and the menu's Quit on macOS) is held back and sent to the core as
//!   a `close_request` command with a negative id (the page's ids are positive). The app
//!   exits only when its reply is `ok`. `refused` (an operation runs) and `cancelled` (the
//!   user kept the unsaved changes) keep the window; the page shows the refusal. A second
//!   close while one is pending is ignored, unless the page has owed an answer for
//!   `FORCE_AFTER` and sent none (`close_clock`; never while a question waits for the user):
//!   then the shell asks with a native Yes/No dialog (tauri-plugin-dialog, from Rust only;
//!   the page has no dialog permission). Yes exits, and the core's end of input cancels the
//!   close (unsaved edits are lost; no write runs, since a close is refused during one); No
//!   keeps the window and starts the wait again. The app never exits without that Yes.
//!   With no core running, the window closes at once. macOS: the app menu's Quit (Cmd+Q) is
//!   our own item, since the stock one terminates without asking; Quit from the Dock still does.
//! - The core gets `--app-version <version of this app>` for its app update check.
//! - The shell keeps its own log, `<app data>/logs/shell.log` (`shell_log`), next to the
//!   core's: its start, the core's start error and exit, the forced close; and the errors and
//!   warnings the page sends with `page_log`.
//! - The main window comes back with its last size, position and maximised state
//!   (`window_state`); it starts hidden and is shown once placed.
//! - `install_app_update` downloads the release the core's update check found (`app_update`)
//!   and then asks the core to close, like the close button: a running Save refuses it and
//!   unsaved edits get their question. A close the core allows hides the window, ends the
//!   core's input, waits for the core to exit (so no installer replaces a running core),
//!   installs and restarts. A refused close drops the download.

use std::io::{BufRead, BufReader, Read, Write};
use std::path::PathBuf;
use std::process::{ChildStdin, Command, Stdio};
use std::sync::Mutex;
use std::thread;
use std::time::{Duration, Instant};

use serde_json::{json, Value};
#[cfg(target_os = "macos")]
use tauri::{
    menu::{Menu, MenuItem, PredefinedMenuItem, Submenu},
    Wry,
};
use tauri::{AppHandle, Emitter, Manager, RunEvent, WindowEvent};

use tauri_plugin_dialog::{DialogExt, MessageDialogButtons, MessageDialogKind};

mod app_update;
mod close_clock;
mod close_decision;
mod core_log;
mod core_path;
mod shell_log;
mod window_state;
use close_decision::{CloseState, ExitDecision, ReplyDecision, RequestDecision};
use shell_log::Level;

const QUIT_ID: &str = "quit";
/// How long an update install waits for the core to exit after its input ends.
const CORE_EXIT_WAIT: Duration = Duration::from_secs(30);

static CLOSE: Mutex<CloseState> = Mutex::new(CloseState::new());

fn with_close<T>(lock: &Mutex<CloseState>, f: impl FnOnce(&mut CloseState) -> T) -> T {
    let mut state = lock.lock().unwrap_or_else(|e| e.into_inner());
    f(&mut state)
}

fn dispatch_request(
    lock: &Mutex<CloseState>,
    now: Instant,
    on_ask_force: impl FnOnce(i64),
    on_send: impl FnOnce(i64) -> bool,
) -> bool {
    let decision = with_close(lock, |state| state.request(now));
    match decision {
        RequestDecision::Allow => false,
        RequestDecision::Wait => true,
        RequestDecision::AskForce(asked) => {
            on_ask_force(asked);
            true
        }
        RequestDecision::Send(id) => {
            if on_send(id) {
                return true;
            }
            with_close(lock, |state| state.send_failed(id));
            false
        }
    }
}

fn dispatch_reply(
    lock: &Mutex<CloseState>,
    msg: &Value,
    on_exit: impl FnOnce(),
    on_refused: impl FnOnce(),
) {
    let decision = with_close(lock, |state| state.core_message(msg));
    match decision {
        ReplyDecision::Ignore => {}
        ReplyDecision::Exit => on_exit(),
        ReplyDecision::Refused => on_refused(),
    }
}

fn dispatch_core_exit(lock: &Mutex<CloseState>, on_exit: impl FnOnce()) {
    let decision = with_close(lock, CloseState::core_exit);
    if decision == ExitDecision::Exit {
        on_exit();
    }
}

fn dispatch_force_answer(
    lock: &Mutex<CloseState>,
    asked: i64,
    yes: bool,
    now: Instant,
    on_exit: impl FnOnce(),
) {
    let decision = with_close(lock, |state| state.force_answer(asked, yes, now));
    if decision == ExitDecision::Exit {
        on_exit();
    }
}

#[derive(Default)]
struct CoreState {
    stdin: Option<ChildStdin>,
    start_error: Option<String>,
    exited: bool,
    exit_code: Option<i32>,
    log_path: Option<PathBuf>,
}

static CORE: Mutex<CoreState> = Mutex::new(CoreState {
    stdin: None,
    start_error: None,
    exited: false,
    exit_code: None,
    log_path: None,
});

fn core() -> std::sync::MutexGuard<'static, CoreState> {
    CORE.lock().unwrap_or_else(|e| e.into_inner())
}

/// The command that runs the core: from source with uv in a dev build, else the frozen
/// core bundled as a resource (`core_path::bundled_core`).
fn core_command(app: &AppHandle) -> Result<Command, String> {
    if cfg!(debug_assertions) {
        let src = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../src");
        let mut cmd = Command::new("uv");
        cmd.current_dir(&src)
            .args(["run", "python", "duckypad_core.py"])
            .args(["--app-version", &app.package_info().version.to_string()]);
        return Ok(cmd);
    }
    let exe = if cfg!(windows) {
        "core/duckypad_core.exe"
    } else {
        "core/duckypad_core"
    };
    let lookup = app
        .path()
        .resolve(exe, tauri::path::BaseDirectory::Resource)
        .map_err(|e| e.to_string());
    // B182: Tauri refuses a macOS exe path with a symlink in it; see `core_path`.
    let canonical_exe = if cfg!(target_os = "macos") && lookup.is_err() {
        std::env::current_exe().and_then(|p| p.canonicalize()).ok()
    } else {
        None
    };
    let path = core_path::bundled_core(lookup, canonical_exe.as_deref(), exe)?;
    if !path.exists() {
        return Err(format!(
            "the core is not bundled in this build ({} is missing)",
            path.display()
        ));
    }
    let mut cmd = Command::new(&path);
    cmd.args(["--app-version", &app.package_info().version.to_string()]);
    if let Some(dir) = path.parent() {
        cmd.current_dir(dir);
    }
    Ok(cmd)
}

/// Calls `f` with each line of `pipe` until end of file. A line that is not UTF-8 (the core's
/// stderr in the Windows ANSI code page, B178) is decoded lossily, so the pipe keeps draining.
fn for_each_line(pipe: impl Read, mut f: impl FnMut(String)) {
    let mut reader = BufReader::new(pipe);
    let mut buf = Vec::new();
    loop {
        buf.clear();
        match reader.read_until(b'\n', &mut buf) {
            Ok(0) | Err(_) => break,
            Ok(_) => {
                let line = String::from_utf8_lossy(&buf);
                f(line.trim_end_matches(['\n', '\r']).to_owned());
            }
        }
    }
}

fn start_core(app: &AppHandle) -> Result<(), String> {
    let mut cmd = core_command(app)?;
    cmd.stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped());
    #[cfg(unix)]
    {
        use std::os::unix::process::CommandExt;
        cmd.process_group(0);
    }
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NEW_PROCESS_GROUP: u32 = 0x0000_0200;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        cmd.creation_flags(CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW);
    }
    let mut child = cmd
        .spawn()
        .map_err(|e| format!("cannot start the core: {e}"))?;
    let stdout = child.stdout.take().ok_or("no core stdout")?;
    let stderr = child.stderr.take().ok_or("no core stderr")?;
    core().stdin = child.stdin.take();

    let out_app = app.clone();
    // `writeln!` with the result dropped, not `eprintln!`: a closed shell stderr must not panic a thread that drains a core pipe.
    let reader = thread::spawn(move || {
        for_each_line(stdout, |line| {
            if cfg!(debug_assertions) {
                let _ = writeln!(std::io::stderr(), "[core >] {line}");
            }
            match serde_json::from_str::<Value>(&line) {
                Ok(msg) => {
                    close_reply(&out_app, &msg);
                    drop(out_app.emit("core", msg));
                }
                Err(_) => drop(out_app.emit("core-garbage", line)),
            }
        });
    });

    let log_path = core().log_path.clone();
    thread::spawn(move || {
        let mut file = log_path.and_then(|p| core_log::open(&p));
        for_each_line(stderr, |line| {
            if let Some(f) = file.as_mut() {
                let _ = writeln!(f, "{line}");
            }
            if cfg!(debug_assertions) {
                let _ = writeln!(std::io::stderr(), "[core] {line}");
            }
        });
    });

    let exit_app = app.clone();
    thread::spawn(move || {
        let code = child.wait().ok().and_then(|s| s.code());
        let level = if code == Some(0) {
            Level::Info
        } else {
            Level::Error
        };
        let shown = code.map_or("none".to_owned(), |c| c.to_string());
        shell_log::write(level, "shell", &format!("core exited, code {shown}"));
        // Every stdout line goes out before `core-exit`, so a page never sees a reply after the exit.
        let _ = reader.join();
        {
            let mut state = core();
            state.exited = true;
            state.exit_code = code;
            state.stdin = None;
        }
        let _ = exit_app.emit("core-exit", code);
        // A close that waited for the core's answer gets none now: close.
        dispatch_core_exit(&CLOSE, || exit_now(&exit_app));
    });
    Ok(())
}

fn exit_now(app: &AppHandle) {
    with_close(&CLOSE, CloseState::mark_closing);
    if let Some(update) = app_update::take() {
        let app = app.clone();
        // Off the main thread: the macOS install may run a script on it and wait.
        thread::spawn(move || install_update(&app, &update));
        return;
    }
    app.exit(0);
}

/// Install a downloaded update once the core has exited, then restart the app.
fn install_update(app: &AppHandle, update: &app_update::Downloaded) {
    if let Some(window) = app.get_webview_window("main") {
        let _ = window.hide();
    }
    core().stdin = None;
    if !core_gone_within(CORE_EXIT_WAIT) {
        shell_log::write(
            Level::Error,
            "updater",
            "the core did not exit, so the update is not installed",
        );
        app.exit(0);
        return;
    }
    // A Windows install exits this process without the `RunEvent::Exit` that saves the window.
    window_state::save(app);
    let version = update.version();
    match update.install() {
        Ok(()) => shell_log::write(Level::Info, "updater", &format!("installed {version}")),
        Err(e) => shell_log::write(
            Level::Error,
            "updater",
            &format!("cannot install {version}: {e}"),
        ),
    }
    app.request_restart();
}

/// Wait until the core process has ended (or never started), at most `limit`.
fn core_gone_within(limit: Duration) -> bool {
    let deadline = Instant::now() + limit;
    loop {
        {
            let state = core();
            if state.exited || state.start_error.is_some() {
                return true;
            }
        }
        if Instant::now() >= deadline {
            return false;
        }
        thread::sleep(Duration::from_millis(100));
    }
}

/// Ask the core whether the app may close. True when the close is held back (asked now or
/// already pending); false when it may go ahead (no core, or the core cannot be asked).
/// A close that has waited `close_clock::FORCE_AFTER` for a silent page asks the user.
fn request_close(app: &AppHandle) -> bool {
    dispatch_request(
        &CLOSE,
        Instant::now(),
        |asked| ask_force_close(app, asked),
        |id| {
            let msg = json!({"type": "cmd", "id": id, "command": {"name": "close_request"}});
            core_send(msg).is_ok()
        },
    )
}

/// The native "close anyway?" dialog for a page that does not answer the pending close.
/// It counts only for the close it asked about (`asked`).
fn ask_force_close(app: &AppHandle, asked: i64) {
    shell_log::write(
        Level::Warning,
        "shell",
        "close: no answer from the page, asking the user",
    );
    let name = app.package_info().name.clone();
    let exit_app = app.clone();
    let mut dialog = app.dialog().message(format!(
            "The window has not answered the close for {} seconds.\n\nClose anyway? Changes that are not saved will be lost.",
            close_clock::FORCE_AFTER.as_secs()
        ));
    // Modal to the window, so no new close can start under the dialog.
    if let Some(window) = app.get_webview_window("main") {
        dialog = dialog.parent(&window);
    }
    dialog
        .title(format!("Close {name}?"))
        .kind(MessageDialogKind::Warning)
        .buttons(MessageDialogButtons::YesNo)
        .show(move |yes| {
            dispatch_force_answer(&CLOSE, asked, yes, Instant::now(), || exit_now(&exit_app));
        });
}

/// Apply a message from the core to the pending close: exit on `ok`, drop any pending update on
/// refusal, and stop the wait clock on a question.
fn close_reply(app: &AppHandle, msg: &Value) {
    dispatch_reply(
        &CLOSE,
        msg,
        || exit_now(app),
        || {
            if let Some(update) = app_update::take() {
                shell_log::write(
                    Level::Info,
                    "updater",
                    &format!(
                        "the close was refused, {} is not installed",
                        update.version()
                    ),
                );
            }
        },
    );
}

/// macOS: the stock menu with our own Quit, which asks the core like the close button.
#[cfg(target_os = "macos")]
fn app_menu(app: &AppHandle) -> tauri::Result<Menu<Wry>> {
    let name = app.package_info().name.clone();
    let quit = MenuItem::with_id(
        app,
        QUIT_ID,
        format!("Quit {name}"),
        true,
        Some("CmdOrCtrl+Q"),
    )?;
    let app_menu = Submenu::with_items(
        app,
        &name,
        true,
        &[
            &PredefinedMenuItem::about(app, None, None)?,
            &PredefinedMenuItem::separator(app)?,
            &PredefinedMenuItem::hide(app, None)?,
            &PredefinedMenuItem::hide_others(app, None)?,
            &PredefinedMenuItem::show_all(app, None)?,
            &PredefinedMenuItem::separator(app)?,
            &quit,
        ],
    )?;
    let edit = Submenu::with_items(
        app,
        "Edit",
        true,
        &[
            &PredefinedMenuItem::undo(app, None)?,
            &PredefinedMenuItem::redo(app, None)?,
            &PredefinedMenuItem::separator(app)?,
            &PredefinedMenuItem::cut(app, None)?,
            &PredefinedMenuItem::copy(app, None)?,
            &PredefinedMenuItem::paste(app, None)?,
            &PredefinedMenuItem::select_all(app, None)?,
        ],
    )?;
    let window = Submenu::with_items(
        app,
        "Window",
        true,
        &[
            &PredefinedMenuItem::minimize(app, None)?,
            &PredefinedMenuItem::fullscreen(app, None)?,
            &PredefinedMenuItem::separator(app)?,
            &PredefinedMenuItem::close_window(app, None)?,
        ],
    )?;
    Menu::with_items(app, &[&app_menu, &edit, &window])
}

/// One message to the core's stdin, as one JSON line.
#[tauri::command]
fn core_send(msg: Value) -> Result<(), String> {
    with_close(&CLOSE, |state| state.page_message(&msg, Instant::now()));
    let mut state = core();
    let stdin = state.stdin.as_mut().ok_or("the core is not running")?;
    let mut line = msg.to_string();
    if cfg!(debug_assertions) {
        let _ = writeln!(std::io::stderr(), "[core <] {line}");
    }
    line.push('\n');
    stdin
        .write_all(line.as_bytes())
        .map_err(|e| e.to_string())?;
    stdin.flush().map_err(|e| e.to_string())
}

/// One error or warning of the page into the shell's log; another level is refused.
/// Runs off the main thread (`async`): a page that logs in a loop must not stall the window.
#[tauri::command(async)]
fn page_log(level: String, message: String) -> Result<(), String> {
    let level = Level::from_page(&level).ok_or("level must be error or warning")?;
    shell_log::write(level, "page", &shell_log::page_message(&message));
    Ok(())
}

/// Download release `tag` (the core's `app_update.tag`), then close the app to install it.
#[tauri::command]
async fn install_app_update(app: AppHandle, tag: String) -> Result<(), String> {
    let downloaded = app_update::download(&app, &tag).await.inspect_err(|e| {
        shell_log::write(Level::Warning, "updater", &format!("{tag}: {e}"));
    })?;
    shell_log::write(
        Level::Info,
        "updater",
        &format!("downloaded {}, closing to install it", downloaded.version()),
    );
    app_update::hold(downloaded);
    if !request_close(&app) {
        exit_now(&app);
    }
    Ok(())
}

#[tauri::command]
fn core_status() -> Value {
    let state = core();
    json!({
        "startError": state.start_error,
        "exited": state.exited,
        "exitCode": state.exit_code,
        "logPath": state.log_path,
    })
}

#[tauri::command]
async fn pick_path(
    window: tauri::WebviewWindow,
    folder: bool,
    title: Option<String>,
    directory: Option<String>,
) -> Result<Option<String>, String> {
    let mut dialog = window.dialog().file().set_parent(&window);
    if let Some(title) = title {
        dialog = dialog.set_title(title);
    }
    if let Some(directory) = directory {
        dialog = dialog.set_directory(directory);
    }
    let selection = if folder {
        dialog.blocking_pick_folder()
    } else {
        dialog.blocking_pick_file()
    };
    selection
        .map(|file| {
            file.into_path()
                .map_err(|error| error.to_string())?
                .into_os_string()
                .into_string()
                .map_err(|_| "The selected path cannot be represented as Unicode.".to_owned())
        })
        .transpose()
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let builder = tauri::Builder::default();
    #[cfg(target_os = "macos")]
    let builder = builder.menu(app_menu);
    builder
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_updater::Builder::new().build())
        .on_menu_event(|app, event| {
            if event.id() == QUIT_ID && !request_close(app) {
                exit_now(app);
            }
        })
        .setup(|app| {
            if let Some(window) = app.get_webview_window("main") {
                window_state::restore(&window.as_ref().window());
            }
            if let Ok(data) = app.path().data_dir() {
                let overridden =
                    shell_log::override_var().and_then(|name| std::env::var(name).ok());
                let root = shell_log::data_root(&data, overridden.as_deref());
                shell_log::init(&shell_log::log_dir(&root, cfg!(windows)));
            }
            let version = app.package_info().version.to_string();
            shell_log::write(Level::Info, "shell", &format!("started, version {version}"));
            core().log_path = app.path().app_log_dir().ok().map(|d| d.join("core.log"));
            if let Err(e) = start_core(app.handle()) {
                shell_log::write(Level::Error, "shell", &e);
                core().start_error = Some(e);
            }
            Ok(())
        })
        .on_window_event(|window, event| match event {
            WindowEvent::CloseRequested { api, .. } => {
                if request_close(window.app_handle()) {
                    api.prevent_close();
                }
            }
            WindowEvent::Moved(_) if window.label() == "main" => window_state::moved(window),
            WindowEvent::Resized(_) if window.label() == "main" => window_state::resized(window),
            _ => {}
        })
        .invoke_handler(tauri::generate_handler![
            core_send,
            core_status,
            install_app_update,
            page_log,
            pick_path
        ])
        .build(tauri::generate_context!())
        .expect("error while building the app")
        .run(|app, event| match event {
            // The end of the last window, or an exit from elsewhere: the same question as the close button.
            RunEvent::ExitRequested { api, .. } => {
                if request_close(app) {
                    api.prevent_exit();
                }
            }
            RunEvent::Exit => {
                // End of file on the core's stdin: it finishes its commands and exits (never killed).
                core().stdin = None;
                window_state::save(app);
            }
            _ => {}
        });
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::close_clock::FORCE_AFTER;

    #[test]
    fn dispatch_reply_drops_close_lock_before_side_effects() {
        let lock = Mutex::new(CloseState::new());
        let t0 = Instant::now();
        assert!(dispatch_request(
            &lock,
            t0,
            |_| panic!("unexpected ask_force"),
            |_| true,
        ));

        let mut refused = false;
        dispatch_reply(
            &lock,
            &json!({"type": "reply", "id": -1, "ok": false, "code": "refused"}),
            || panic!("unexpected exit"),
            || {
                assert!(lock.try_lock().is_ok());
                refused = true;
            },
        );
        assert!(refused);

        assert!(dispatch_request(
            &lock,
            t0,
            |_| panic!("unexpected ask_force"),
            |_| true,
        ));
        let mut exited = false;
        dispatch_reply(
            &lock,
            &json!({"type": "reply", "id": -2, "ok": true}),
            || {
                assert!(lock.try_lock().is_ok());
                with_close(&lock, CloseState::mark_closing);
                exited = true;
            },
            || panic!("unexpected refused"),
        );
        assert!(exited);
    }

    #[test]
    fn dispatch_request_drops_close_lock_before_send_and_ask_force() {
        let lock = Mutex::new(CloseState::new());
        let t0 = Instant::now();

        let mut sent_id = None;
        assert!(dispatch_request(
            &lock,
            t0,
            |_| panic!("unexpected ask_force"),
            |id| {
                assert!(lock.try_lock().is_ok());
                with_close(&lock, |state| {
                    state.page_message(
                        &json!({"type": "cmd", "id": id, "command": {"name": "close_request"}}),
                        t0,
                    );
                });
                sent_id = Some(id);
                true
            },
        ));
        assert_eq!(sent_id, Some(-1));

        let mut asked_id = None;
        assert!(dispatch_request(
            &lock,
            t0 + FORCE_AFTER,
            |asked| {
                assert!(lock.try_lock().is_ok());
                asked_id = Some(asked);
            },
            |_| panic!("unexpected send"),
        ));
        assert_eq!(asked_id, Some(-1));
    }

    #[test]
    fn dispatch_core_exit_and_force_answer_drop_close_lock_before_exiting() {
        let t0 = Instant::now();

        let exit_lock = Mutex::new(CloseState::new());
        assert!(dispatch_request(
            &exit_lock,
            t0,
            |_| panic!("unexpected ask_force"),
            |_| true,
        ));
        let mut core_exited = false;
        dispatch_core_exit(&exit_lock, || {
            assert!(exit_lock.try_lock().is_ok());
            with_close(&exit_lock, CloseState::mark_closing);
            core_exited = true;
        });
        assert!(core_exited);

        let force_lock = Mutex::new(CloseState::new());
        assert!(dispatch_request(
            &force_lock,
            t0,
            |_| panic!("unexpected ask_force"),
            |_| true,
        ));
        assert!(dispatch_request(
            &force_lock,
            t0 + FORCE_AFTER,
            |_| {},
            |_| panic!("unexpected send"),
        ));
        let mut force_exited = false;
        dispatch_force_answer(&force_lock, -1, true, t0 + FORCE_AFTER, || {
            assert!(force_lock.try_lock().is_ok());
            with_close(&force_lock, CloseState::mark_closing);
            force_exited = true;
        });
        assert!(force_exited);
    }
}
