//! The shell of the new UI (F2): opens the window, starts the Python core and passes its
//! messages. The rules are in docs/f2-new-ui/core-protocol.md.
//!
//! - The core runs in its own process group, so a Ctrl+C in the terminal of `tauri dev`
//!   (or a signal to the shell's group) never reaches it in the middle of a Save.
//! - The shell never kills the core. When the shell exits or dies, the core's stdin ends;
//!   the core finishes what it runs and exits by itself (README rule 4).
//! - stdout of the core: one JSON message per line, emitted to the page as event `core`.
//!   A line that is not JSON goes out as `core-garbage`.
//! - stderr of the core: appended to `<app log dir>/core.log`. A dev build also echoes it and
//!   every protocol line (`[core <]` to the core, `[core >]` from it) to the terminal.
//! - The end of the core process goes out as `core-exit` with its exit code. `core_status`
//!   tells a page that loads later what happened before it listened.
//! - Closing the window (and the menu's Quit on macOS) is held back and sent to the core as
//!   a `close_request` command with a negative id (the page's ids are positive). The app
//!   exits only when its reply is `ok`. `refused` (an operation runs) and `cancelled` (the
//!   user kept the unsaved changes) keep the window; the page shows the refusal. A second
//!   close while one is pending is ignored, unless it has waited `FORCE_AFTER` for a page
//!   that does not answer: then the app exits, and the core's end of input cancels the close
//!   question (unsaved edits are lost; no write runs, since a close is refused during one).
//!   With no core running, the window closes at once. macOS: the app menu's Quit (Cmd+Q) is
//!   our own item, since the stock one terminates without asking; Quit from the Dock still does.
//! - The core gets `--app-version <version of this app>` for its app update check.

use std::fs::OpenOptions;
use std::io::{BufRead, BufReader, Read, Write};
use std::path::PathBuf;
use std::process::{ChildStdin, Command, Stdio};
use std::sync::atomic::{AtomicBool, AtomicI64, Ordering};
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

const QUIT_ID: &str = "quit";

/// Set once the app may exit: the core allowed the close, or it is gone.
static CLOSING: AtomicBool = AtomicBool::new(false);
/// The id of the `close_request` waiting for its reply, 0 when none.
static CLOSE_PENDING: AtomicI64 = AtomicI64::new(0);
static NEXT_CLOSE_ID: AtomicI64 = AtomicI64::new(-1);
/// When the pending close was sent.
static CLOSE_SENT: Mutex<Option<Instant>> = Mutex::new(None);
/// How long a close waits for the page before a second close forces the exit.
const FORCE_AFTER: Duration = Duration::from_secs(10);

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
/// core bundled as a resource.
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
    let path = app
        .path()
        .resolve(exe, tauri::path::BaseDirectory::Resource)
        .map_err(|e| e.to_string())?;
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
        let mut file = log_path.and_then(|p| {
            std::fs::create_dir_all(p.parent()?).ok()?;
            OpenOptions::new().create(true).append(true).open(p).ok()
        });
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
        if CLOSE_PENDING.swap(0, Ordering::SeqCst) != 0 {
            exit_now(&exit_app);
        }
    });
    Ok(())
}

fn exit_now(app: &AppHandle) {
    CLOSING.store(true, Ordering::SeqCst);
    app.exit(0);
}

/// Ask the core whether the app may close. True when the close is held back (asked now or
/// already pending); false when it may go ahead (no core, the core cannot be asked, or a
/// close has waited `FORCE_AFTER` for a page that does not answer).
fn request_close() -> bool {
    if CLOSING.load(Ordering::SeqCst) {
        return false;
    }
    if CLOSE_PENDING.load(Ordering::SeqCst) != 0 {
        let sent = *CLOSE_SENT.lock().unwrap_or_else(|e| e.into_inner());
        if sent.is_some_and(|t| t.elapsed() >= FORCE_AFTER) {
            let _ = writeln!(
                std::io::stderr(),
                "close: no answer from the page, closing anyway"
            );
            CLOSING.store(true, Ordering::SeqCst);
            return false;
        }
        return true;
    }
    let id = NEXT_CLOSE_ID.fetch_sub(1, Ordering::SeqCst);
    CLOSE_PENDING.store(id, Ordering::SeqCst);
    *CLOSE_SENT.lock().unwrap_or_else(|e| e.into_inner()) = Some(Instant::now());
    let msg = json!({"type": "cmd", "id": id, "command": {"name": "close_request"}});
    if core_send(msg).is_ok() {
        return true;
    }
    CLOSE_PENDING.store(0, Ordering::SeqCst);
    false
}

/// The core's reply to the pending `close_request`: exit on `ok`, else keep the window.
fn close_reply(app: &AppHandle, msg: &Value) {
    let pending = CLOSE_PENDING.load(Ordering::SeqCst);
    if pending == 0 || msg["type"] != "reply" || msg["id"].as_i64() != Some(pending) {
        return;
    }
    CLOSE_PENDING.store(0, Ordering::SeqCst);
    if msg["ok"] == true {
        exit_now(app);
    }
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

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let builder = tauri::Builder::default();
    #[cfg(target_os = "macos")]
    let builder = builder.menu(app_menu);
    builder
        .on_menu_event(|app, event| {
            if event.id() == QUIT_ID && !request_close() {
                exit_now(app);
            }
        })
        .setup(|app| {
            core().log_path = app.path().app_log_dir().ok().map(|d| d.join("core.log"));
            if let Err(e) = start_core(app.handle()) {
                eprintln!("{e}");
                core().start_error = Some(e);
            }
            Ok(())
        })
        .on_window_event(|_window, event| {
            if let WindowEvent::CloseRequested { api, .. } = event {
                if request_close() {
                    api.prevent_close();
                }
            }
        })
        .invoke_handler(tauri::generate_handler![core_send, core_status])
        .build(tauri::generate_context!())
        .expect("error while building the app")
        .run(|_app, event| match event {
            // The end of the last window, or an exit from elsewhere: the same question as the close button.
            RunEvent::ExitRequested { api, .. } => {
                if request_close() {
                    api.prevent_exit();
                }
            }
            RunEvent::Exit => {
                // End of file on the core's stdin: it finishes its commands and exits (never killed).
                core().stdin = None;
            }
            _ => {}
        });
}
