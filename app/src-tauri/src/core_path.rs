//! Where the frozen core of a release build is (B182).
//!
//! Tauri's resource lookup goes through `tauri_utils::platform::current_exe`, which on macOS
//! refuses an executable path with a symlink in any of its folders (a security rule of Tauri's,
//! meant for relaunching the app). A `.app` run in place from a `.dmg` mounted under `/var`
//! (a symlink to `/private/var`) has such a path, so the lookup fails with "unknown path".
//! Only then, and only on macOS, the shell finds the core itself: the canonical path of its own
//! executable (every symlink resolved, as Tauri does after its check), then `../Resources` of
//! the `.app`, the same folder Tauri would give. Windows and Linux always use Tauri's lookup.

use std::path::{Path, PathBuf};

/// The path of the bundled core `rel` (relative to the resource folder).
///
/// `tauri_lookup` is Tauri's resolve of `rel` in `BaseDirectory::Resource`. `canonical_exe` is
/// the canonical path of the shell's own executable, given only on macOS and only when
/// `tauri_lookup` failed; with it, the core is `<exe>/../../Resources/<rel>`
/// (`Contents/MacOS/<exe>` to `Contents/Resources`). Otherwise Tauri's result stands.
pub fn bundled_core(
    tauri_lookup: Result<PathBuf, String>,
    canonical_exe: Option<&Path>,
    rel: &str,
) -> Result<PathBuf, String> {
    tauri_lookup.or_else(|err| {
        canonical_exe
            .and_then(macos_resource_dir)
            .map(|dir| dir.join(rel))
            .ok_or(err)
    })
}

/// `Contents/Resources` of the `.app` whose executable is `exe` (`Contents/MacOS/<name>`).
fn macos_resource_dir(exe: &Path) -> Option<PathBuf> {
    Some(exe.parent()?.parent()?.join("Resources"))
}

#[cfg(test)]
mod tests {
    use super::*;

    const REL: &str = "core/duckypad_core";

    #[test]
    fn tauri_result_stands_when_it_resolves() {
        let tauri =
            PathBuf::from("/Applications/duckyPad.app/Contents/Resources/core/duckypad_core");
        let exe = Path::new("/elsewhere/x.app/Contents/MacOS/duckyPad");
        assert_eq!(bundled_core(Ok(tauri.clone()), Some(exe), REL), Ok(tauri));
    }

    #[test]
    fn symlinked_dmg_mount_falls_back_to_canonical_exe() {
        // Mounted at /var/folders/.../T/tmp.X (mktemp -d); /var -> /private/var, so Tauri refuses
        // and the canonical exe path is under /private/var.
        let exe = Path::new(
            "/private/var/folders/ab/xyz/T/tmp.Q1w2/duckyPad Configurator.app/Contents/MacOS/duckypad-configurator",
        );
        let got = bundled_core(Err("unknown path".into()), Some(exe), REL);
        assert_eq!(
            got,
            Ok(PathBuf::from(
                "/private/var/folders/ab/xyz/T/tmp.Q1w2/duckyPad Configurator.app/Contents/Resources/core/duckypad_core"
            ))
        );
    }

    #[test]
    fn no_fallback_keeps_tauri_error() {
        // Windows and Linux pass no canonical exe: Tauri's error is the result.
        assert_eq!(
            bundled_core(Err("unknown path".into()), None, REL),
            Err("unknown path".to_owned())
        );
    }

    #[test]
    fn exe_too_shallow_keeps_tauri_error() {
        assert_eq!(
            bundled_core(
                Err("unknown path".into()),
                Some(Path::new("/duckyPad")),
                REL
            ),
            Err("unknown path".to_owned())
        );
    }
}
