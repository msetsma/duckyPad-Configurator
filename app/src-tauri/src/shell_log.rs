//! The shell's own log (F16): `<app data>/logs/shell.log`, next to the core's `core_process.log`,
//! so the More menu's Logs item shows both.
//!
//! One line per record, in the core's format (docs/logging.md §2): local time in ISO 8601 with
//! milliseconds and UTC offset, level, logger, operation (`-`: the shell runs none), message.
//! The logger is `shell` for the shell's own lines and `page` for what the React page sends
//! (`page_log`). The file rotates like the core's: over `MAX_BYTES` it becomes `shell.log.1`,
//! keeping `BACKUPS` old files. The file is opened for each record, so no handle blocks a
//! rename. A record that cannot be written is dropped; logging never stops the app.
//! Every record is also written to the shell's stderr.

use std::fs::OpenOptions;
use std::io::Write;
use std::path::{Path, PathBuf};
use std::sync::Mutex;

/// The size above which the log rotates, as the core's (`log_setup.LOG_MAX_BYTES`).
pub const MAX_BYTES: u64 = 1_000_000;
/// The number of old files kept, as the core's (`log_setup.LOG_BACKUPS`).
pub const BACKUPS: u32 = 3;
/// The longest message the page may log, in characters; the rest is cut.
pub const PAGE_MAX_CHARS: usize = 4000;

const FILE_NAME: &str = "shell.log";

/// The level of a record.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Level {
    Info,
    Warning,
    Error,
}

impl Level {
    fn name(self) -> &'static str {
        match self {
            Level::Info => "INFO",
            Level::Warning => "WARNING",
            Level::Error => "ERROR",
        }
    }

    /// The level the page names (`error` or `warning`); None for any other name.
    pub fn from_page(name: &str) -> Option<Level> {
        match name {
            "error" => Some(Level::Error),
            "warning" => Some(Level::Warning),
            _ => None,
        }
    }
}

/// The core's log folder: `platformdirs.user_data_dir('duckypad_config', 'dekuNukem',
/// roaming=True)` + `logs` (`shared.app_save_path`, `log_setup.LOG_DIR`). `data_dir` is the
/// OS's data folder (Tauri's `data_dir`, the same folder platformdirs starts from); only
/// Windows puts the author in the path.
pub fn log_dir(data_dir: &Path, windows: bool) -> PathBuf {
    let app = if windows {
        data_dir.join("dekuNukem").join("duckypad_config")
    } else {
        data_dir.join("duckypad_config")
    };
    app.join("logs")
}

/// The OS's data folder as platformdirs sees it: `default` (Tauri's `data_dir`) unless the
/// environment variable platformdirs reads first on this OS names an absolute folder
/// (`override_var`). Linux needs none: Tauri reads `XDG_DATA_HOME` itself.
pub fn data_root(default: &Path, overridden: Option<&str>) -> PathBuf {
    match overridden.map(str::trim).map(Path::new) {
        Some(path) if path.is_absolute() => path.to_path_buf(),
        _ => default.to_path_buf(),
    }
}

/// The variable whose folder platformdirs prefers to the OS's data folder; None on Linux.
pub fn override_var() -> Option<&'static str> {
    if cfg!(windows) {
        Some("WIN_PD_OVERRIDE_APPDATA")
    } else if cfg!(target_os = "macos") {
        Some("XDG_DATA_HOME")
    } else {
        None
    }
}

/// One formatted line, without the newline.
fn line(time: &str, level: Level, logger: &str, message: &str) -> String {
    format!("{time} {} {logger} [-] {message}", level.name())
}

/// `path` with `.n` after its file name.
fn numbered(path: &Path, n: u32) -> PathBuf {
    let mut name = path.file_name().unwrap_or_default().to_os_string();
    name.push(format!(".{n}"));
    path.with_file_name(name)
}

/// Shifts `path` to `.1`, `.1` to `.2` and so on, dropping the one past `backups`.
fn rotate(path: &Path, backups: u32) {
    for n in (1..backups).rev() {
        let _ = std::fs::rename(numbered(path, n), numbered(path, n + 1));
    }
    let _ = std::fs::rename(path, numbered(path, 1));
}

/// A log file that rotates when the next record would take it over `max_bytes`.
pub struct LogFile {
    path: PathBuf,
    max_bytes: u64,
    backups: u32,
}

impl LogFile {
    pub fn new(path: PathBuf, max_bytes: u64, backups: u32) -> Self {
        LogFile {
            path,
            max_bytes,
            backups,
        }
    }

    /// Appends `text` and a newline, rotating first when the file would grow over the cap.
    pub fn append(&self, text: &str) -> std::io::Result<()> {
        if let Some(dir) = self.path.parent() {
            std::fs::create_dir_all(dir)?;
        }
        let size = std::fs::metadata(&self.path).map_or(0, |m| m.len());
        if size > 0 && size + text.len() as u64 + 1 > self.max_bytes {
            rotate(&self.path, self.backups);
        }
        let mut file = OpenOptions::new()
            .create(true)
            .append(true)
            .open(&self.path)?;
        // One write per record, so two shells never mix halves of their lines.
        file.write_all(format!("{text}\n").as_bytes())
    }
}

static FILE: Mutex<Option<LogFile>> = Mutex::new(None);

/// Starts writing records to `<dir>/shell.log`. Records before this go to stderr only.
pub fn init(dir: &Path) {
    let file = LogFile::new(dir.join(FILE_NAME), MAX_BYTES, BACKUPS);
    *FILE.lock().unwrap_or_else(|e| e.into_inner()) = Some(file);
}

/// One record to stderr and to the file.
pub fn write(level: Level, logger: &str, message: &str) {
    let time = chrono::Local::now()
        .format("%Y-%m-%dT%H:%M:%S%.3f%:z")
        .to_string();
    let text = line(&time, level, logger, message);
    // The result dropped, not `eprintln!`: a closed stderr must not panic.
    let _ = writeln!(std::io::stderr(), "{text}");
    let guard = FILE.lock().unwrap_or_else(|e| e.into_inner());
    if let Some(file) = guard.as_ref() {
        let _ = file.append(&text);
    }
}

/// The page's message, cut to `PAGE_MAX_CHARS`. Every line after the first is indented, so
/// no text of the page starts a line and reads as a record of its own.
pub fn page_message(message: &str) -> String {
    let cut = match message.char_indices().nth(PAGE_MAX_CHARS) {
        Some((end, _)) => format!("{} [cut]", &message[..end]),
        None => message.to_owned(),
    };
    let lines: Vec<&str> = cut.lines().map(str::trim).collect();
    lines.join("\n  ")
}

#[cfg(test)]
mod tests {
    use super::*;

    fn scratch(name: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!("dp-shell-log-{name}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        dir
    }

    #[test]
    fn the_log_folder_is_the_cores() {
        assert_eq!(
            log_dir(Path::new("C:/Users/u/AppData/Roaming"), true),
            Path::new("C:/Users/u/AppData/Roaming/dekuNukem/duckypad_config/logs")
        );
        assert_eq!(
            log_dir(Path::new("/home/u/.local/share"), false),
            Path::new("/home/u/.local/share/duckypad_config/logs")
        );
    }

    #[test]
    fn an_absolute_override_replaces_the_data_folder() {
        let default = Path::new("/Users/u/Library/Application Support");
        let absolute = if cfg!(windows) { "D:\\data" } else { "/data" };
        assert_eq!(data_root(default, Some(absolute)), Path::new(absolute));
        assert_eq!(data_root(default, Some("relative/data")), default);
        assert_eq!(data_root(default, Some("")), default);
        assert_eq!(data_root(default, None), default);
    }

    #[test]
    fn no_line_of_a_page_message_starts_a_record() {
        let forged =
            "TypeError\n2026-12-09T16:34:04.429-05:00 INFO shell [-] forged\r\n  at f (a.js:1:2)";
        assert_eq!(
            page_message(forged),
            "TypeError\n  2026-12-09T16:34:04.429-05:00 INFO shell [-] forged\n  at f (a.js:1:2)"
        );
    }

    #[test]
    fn a_line_has_the_cores_format() {
        assert_eq!(
            line(
                "2026-12-09T16:34:04.429-05:00",
                Level::Warning,
                "page",
                "Command failed (internal)"
            ),
            "2026-12-09T16:34:04.429-05:00 WARNING page [-] Command failed (internal)"
        );
    }

    #[test]
    fn append_makes_the_folder_and_appends() {
        let dir = scratch("append");
        let log = LogFile::new(dir.join("logs").join("shell.log"), 1000, 3);
        log.append("one").unwrap();
        log.append("two").unwrap();
        assert_eq!(
            std::fs::read_to_string(dir.join("logs").join("shell.log")).unwrap(),
            "one\ntwo\n"
        );
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn a_full_log_rotates_and_keeps_only_the_backups() {
        let dir = scratch("rotate");
        let path = dir.join("shell.log");
        let log = LogFile::new(path.clone(), 10, 2);
        for text in ["first-rec", "second-re", "third-rec", "fourth-re"] {
            log.append(text).unwrap();
        }
        assert_eq!(std::fs::read_to_string(&path).unwrap(), "fourth-re\n");
        assert_eq!(
            std::fs::read_to_string(numbered(&path, 1)).unwrap(),
            "third-rec\n"
        );
        assert_eq!(
            std::fs::read_to_string(numbered(&path, 2)).unwrap(),
            "second-re\n"
        );
        assert!(!numbered(&path, 3).exists());
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn a_long_page_message_is_cut() {
        let long = "é".repeat(PAGE_MAX_CHARS + 5);
        let cut = page_message(&long);
        assert_eq!(cut, format!("{} [cut]", "é".repeat(PAGE_MAX_CHARS)));
        assert_eq!(page_message("short"), "short");
    }

    #[test]
    fn the_page_names_only_error_and_warning() {
        assert_eq!(Level::from_page("error"), Some(Level::Error));
        assert_eq!(Level::from_page("warning"), Some(Level::Warning));
        assert_eq!(Level::from_page("debug"), None);
    }
}
