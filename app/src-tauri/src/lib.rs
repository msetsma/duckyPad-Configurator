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

use std::fs::OpenOptions;
use std::io::{BufRead, BufReader, Read, Write};
use std::path::PathBuf;
use std::process::{ChildStdin, Command, Stdio};
use std::sync::Mutex;
use std::thread;

use serde_json::{json, Value};
use tauri::{AppHandle, Emitter, Manager, RunEvent};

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
            .args(["run", "python", "duckypad_core.py"]);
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
                Ok(msg) => drop(out_app.emit("core", msg)),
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
    });
    Ok(())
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
    tauri::Builder::default()
        .setup(|app| {
            core().log_path = app.path().app_log_dir().ok().map(|d| d.join("core.log"));
            if let Err(e) = start_core(app.handle()) {
                eprintln!("{e}");
                core().start_error = Some(e);
            }
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![core_send, core_status])
        .build(tauri::generate_context!())
        .expect("error while building the app")
        .run(|_app, event| {
            if let RunEvent::Exit = event {
                // End of file on the core's stdin: it finishes its commands and exits (never killed).
                core().stdin = None;
            }
        });
}
