//! The size cap of `core.log`, the file the shell appends the core's stderr to (F16).
//!
//! At each start of the core, a `core.log` larger than `CAP_BYTES` becomes `core.log.1`
//! (replacing the one before), and the core's lines go to a new `core.log`. The cap is
//! checked only at that start: one long run of the core grows `core.log` without limit,
//! and `core.log.1` keeps the size `core.log` had when it was moved. The core also keeps
//! its own rotated log (`<app data>/logs/core_process.log`, `log_setup` in the Python core).

use std::fs::{File, OpenOptions};
use std::path::{Path, PathBuf};

/// The size above which `core.log` is moved aside when the core starts.
pub const CAP_BYTES: u64 = 1_000_000;

/// `path` with `.1` after its file name.
fn previous(path: &Path) -> PathBuf {
    let mut name = path.file_name().unwrap_or_default().to_os_string();
    name.push(".1");
    path.with_file_name(name)
}

/// Moves `path` to `<path>.1` when it is larger than `cap`. A failure leaves it where it is.
pub fn rotate_if_full(path: &Path, cap: u64) {
    let full = std::fs::metadata(path)
        .map(|m| m.len() > cap)
        .unwrap_or(false);
    if full {
        let _ = std::fs::rename(path, previous(path));
    }
}

/// Makes the log's folder, rotates the log when it is full, and opens it to append; None when that fails.
pub fn open(path: &Path) -> Option<File> {
    std::fs::create_dir_all(path.parent()?).ok()?;
    rotate_if_full(path, CAP_BYTES);
    OpenOptions::new().create(true).append(true).open(path).ok()
}

#[cfg(test)]
mod tests {
    use super::*;

    fn scratch(name: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!("dp-core-log-{name}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        dir
    }

    #[test]
    fn a_full_log_moves_aside_and_replaces_the_previous_one() {
        let dir = scratch("full");
        let log = dir.join("core.log");
        std::fs::write(&log, "new run\n".repeat(10)).unwrap();
        std::fs::write(dir.join("core.log.1"), "older").unwrap();
        rotate_if_full(&log, 20);
        assert!(!log.exists());
        assert_eq!(
            std::fs::read_to_string(dir.join("core.log.1")).unwrap(),
            "new run\n".repeat(10)
        );
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn a_log_under_the_cap_stays() {
        let dir = scratch("small");
        let log = dir.join("core.log");
        std::fs::write(&log, "short").unwrap();
        rotate_if_full(&log, 20);
        assert_eq!(std::fs::read_to_string(&log).unwrap(), "short");
        assert!(!dir.join("core.log.1").exists());
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn open_makes_the_folder_and_appends() {
        let dir = scratch("open");
        let log = dir.join("logs").join("core.log");
        drop(open(&log).unwrap());
        std::fs::write(&log, "one\n").unwrap();
        use std::io::Write;
        writeln!(open(&log).unwrap(), "two").unwrap();
        assert_eq!(std::fs::read_to_string(&log).unwrap(), "one\ntwo\n");
        let _ = std::fs::remove_dir_all(&dir);
    }
}
