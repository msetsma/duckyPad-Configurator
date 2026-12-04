//! F2 phase 1 spike shell (throwaway). Starts the Python core, pipes JSON lines both ways,
//! guards the window close, and tells the core when the page goes away.
//!
//! - stdout of the core: one JSON message per line, emitted to the page as event `core`.
//!   A line that is not JSON is counted (`garbage`) and emitted as `core-garbage` (check S10).
//! - stderr of the core: appended to `<app log dir>/core.log` and emitted as `core-log`.
//! - Page load start (first load, reload): sends `{"type":"ui_gone"}`, so the core answers
//!   any pending question No / cancel (rule 4, check S8).
//! - Close button / Alt+F4: prevented, the core is asked (`close_request`). Its `close_reply`
//!   `ok` exits here; `refused` and `ask` go to the page (check S6).
//! - The core is never killed. When the shell dies its stdin closes, and the core finishes
//!   the running command and exits by itself (rule 4).

use std::fs::OpenOptions;
use std::io::{BufRead, BufReader, Write};
use std::path::PathBuf;
use std::process::{ChildStdin, Command, Stdio};
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::{Mutex, OnceLock};
use std::thread;
use std::time::Instant;

use serde_json::{json, Value};
use tauri::path::BaseDirectory;
use tauri::webview::PageLoadEvent;
use tauri::{AppHandle, Emitter, Manager, WindowEvent};

static STARTED: OnceLock<Instant> = OnceLock::new();
static CORE_IN: Mutex<Option<ChildStdin>> = Mutex::new(None);
static CORE_ALIVE: AtomicBool = AtomicBool::new(false);
static CLOSING: AtomicBool = AtomicBool::new(false);
static GARBAGE: AtomicU64 = AtomicU64::new(0);
static CORE_LINES: AtomicU64 = AtomicU64::new(0);
static CORE_ERROR: Mutex<Option<String>> = Mutex::new(None);

fn send_line(msg: &Value) -> Result<(), String> {
    let mut guard = CORE_IN.lock().map_err(|e| e.to_string())?;
    let stdin = guard.as_mut().ok_or("core not running")?;
    let mut line = msg.to_string();
    line.push('\n');
    stdin.write_all(line.as_bytes()).map_err(|e| e.to_string())?;
    stdin.flush().map_err(|e| e.to_string())
}

fn core_command(app: &AppHandle) -> Result<Command, String> {
    if cfg!(debug_assertions) {
        // Dev run: the core from source, with the repo's uv environment.
        let repo = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../..");
        let mut cmd = Command::new("uv");
        cmd.current_dir(&repo)
            .args(["run", "python", "spike/core/spike_core.py"])
            .env("PYTHONPATH", repo.join("src"));
        return Ok(cmd);
    }
    let exe = if cfg!(windows) { "core/spike_core.exe" } else { "core/spike_core" };
    let path = app.path().resolve(exe, BaseDirectory::Resource).map_err(|e| e.to_string())?;
    let mut cmd = Command::new(&path);
    if let Some(dir) = path.parent() {
        cmd.current_dir(dir);
    }
    Ok(cmd)
}

fn start_core(app: &AppHandle) -> Result<(), String> {
    let mut cmd = core_command(app)?;
    cmd.stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::piped());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        cmd.creation_flags(CREATE_NO_WINDOW);
    }
    let mut child = cmd.spawn().map_err(|e| format!("cannot start the core: {e}"))?;
    let stdout = child.stdout.take().ok_or("no core stdout")?;
    let stderr = child.stderr.take().ok_or("no core stderr")?;
    *CORE_IN.lock().map_err(|e| e.to_string())? = child.stdin.take();
    CORE_ALIVE.store(true, Ordering::SeqCst);

    let out_app = app.clone();
    thread::spawn(move || {
        for line in BufReader::new(stdout).lines() {
            let Ok(line) = line else { break };
            CORE_LINES.fetch_add(1, Ordering::Relaxed);
            match serde_json::from_str::<Value>(&line) {
                Ok(msg) => {
                    if msg["type"] == "close_reply" && msg["verdict"] == "ok" {
                        close_now(&out_app);
                    }
                    let _ = out_app.emit("core", msg);
                }
                Err(_) => {
                    GARBAGE.fetch_add(1, Ordering::Relaxed);
                    let _ = out_app.emit("core-garbage", line);
                }
            }
        }
    });

    let log_app = app.clone();
    let log_path = app.path().app_log_dir().map(|d| d.join("core.log")).ok();
    thread::spawn(move || {
        let mut file = log_path.and_then(|p| {
            let _ = std::fs::create_dir_all(p.parent()?);
            OpenOptions::new().create(true).append(true).open(p).ok()
        });
        for line in BufReader::new(stderr).lines() {
            let Ok(line) = line else { break };
            if let Some(f) = file.as_mut() {
                let _ = writeln!(f, "{line}");
            }
            let _ = log_app.emit("core-log", line);
        }
    });

    let exit_app = app.clone();
    thread::spawn(move || {
        let code = child.wait().ok().and_then(|s| s.code());
        CORE_ALIVE.store(false, Ordering::SeqCst);
        let _ = exit_app.emit("core-exit", code);
    });
    Ok(())
}

fn close_now(app: &AppHandle) {
    CLOSING.store(true, Ordering::SeqCst);
    app.exit(0);
}

#[tauri::command]
fn core_send(msg: Value) -> Result<(), String> {
    send_line(&msg)
}

#[tauri::command]
fn force_close(app: AppHandle) {
    close_now(&app);
}

/// Check S8: end the shell at once, like a crash (no close request, no exit handlers).
#[tauri::command]
fn crash_shell() {
    std::process::exit(3);
}

#[tauri::command]
fn shell_info(app: AppHandle) -> Value {
    json!({
        "since_start_ms": STARTED.get().map(|t| t.elapsed().as_millis() as u64),
        "core_alive": CORE_ALIVE.load(Ordering::SeqCst),
        "core_error": CORE_ERROR.lock().ok().and_then(|e| e.clone()),
        "garbage_lines": GARBAGE.load(Ordering::Relaxed),
        "core_lines": CORE_LINES.load(Ordering::Relaxed),
        "log": app.path().app_log_dir().ok().map(|d| d.join("core.log")),
        "debug": cfg!(debug_assertions),
    })
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    STARTED.get_or_init(Instant::now);
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .setup(|app| {
            if let Err(e) = start_core(app.handle()) {
                eprintln!("{e}");
                *CORE_ERROR.lock().unwrap() = Some(e);
            }
            Ok(())
        })
        .on_page_load(|_webview, payload| {
            if payload.event() == PageLoadEvent::Started {
                let _ = send_line(&json!({"type": "ui_gone"}));
            }
        })
        .on_window_event(|_window, event| {
            if let WindowEvent::CloseRequested { api, .. } = event {
                let ask_core = !CLOSING.load(Ordering::SeqCst) && CORE_ALIVE.load(Ordering::SeqCst);
                if ask_core && send_line(&json!({"type": "close_request"})).is_ok() {
                    api.prevent_close();
                }
            }
        })
        .invoke_handler(tauri::generate_handler![core_send, force_close, crash_shell, shell_info])
        .run(tauri::generate_context!())
        .expect("error while running the spike");
}
