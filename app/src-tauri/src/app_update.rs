//! The app updater (F2 6.1): installs the release that the core's update check found.
//!
//! - The core names the newest release's tag in `State.app_update.tag`, pre-releases
//!   included (B176), which GitHub's `releases/latest` never names. The page asks the user,
//!   then calls `install_app_update` with that tag. The manifest is the release's own
//!   `latest.json` asset, which release.yml makes from the signed packages.
//! - The updater plugin downloads the package and checks its signature against the public
//!   key in tauri.conf.json (`requireSignedVersion`: the signature must name the version the
//!   manifest announces). The shell holds the package here and closes the app like the
//!   close button (lib.rs): only a close that the core allows installs it.

use std::sync::Mutex;
use std::time::Duration;

use tauri::{AppHandle, Url};
use tauri_plugin_updater::{Update, UpdaterExt};

/// Where each release's files are; `<tag>/latest.json` is its updater manifest.
const RELEASE_DOWNLOADS: &str =
    "https://github.com/msetsma/duckyPad-Configurator/releases/download";
/// The most the manifest or the package download may take: the page waits for it with no way to
/// cancel, so a stalled connection must end in an error.
const DOWNLOAD_LIMIT: Duration = Duration::from_secs(15 * 60);

/// A package that is downloaded and verified, and waits for the app to close.
pub struct Downloaded {
    update: Update,
    bytes: Vec<u8>,
}

impl Downloaded {
    pub fn version(&self) -> &str {
        &self.update.version
    }

    /// Install the package. Windows: the plugin starts the installer, which restarts the app,
    /// and exits this process.
    pub fn install(&self) -> Result<(), String> {
        self.update.install(&self.bytes).map_err(|e| e.to_string())
    }
}

static PENDING: Mutex<Option<Downloaded>> = Mutex::new(None);

fn pending() -> std::sync::MutexGuard<'static, Option<Downloaded>> {
    PENDING.lock().unwrap_or_else(|e| e.into_inner())
}

/// Keep `downloaded` for the next close the core allows.
pub fn hold(downloaded: Downloaded) {
    *pending() = Some(downloaded);
}

/// The package to install now, if one waits.
pub fn take() -> Option<Downloaded> {
    pending().take()
}

/// The manifest of release `tag`. Refuses a tag that is not a plain release name, so the page
/// cannot point the updater anywhere else.
pub fn manifest_url(tag: &str) -> Result<Url, String> {
    let plain = !tag.is_empty()
        && !tag.starts_with('.')
        && tag
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || matches!(c, '.' | '-' | '+' | '_'));
    if !plain {
        return Err(format!("{tag:?} is not a release tag"));
    }
    Url::parse(&format!("{RELEASE_DOWNLOADS}/{tag}/latest.json")).map_err(|e| e.to_string())
}

/// Fetch the manifest of release `tag`, then download and verify this platform's package.
pub async fn download(app: &AppHandle, tag: &str) -> Result<Downloaded, String> {
    let update = app
        .updater_builder()
        .timeout(DOWNLOAD_LIMIT)
        .endpoints(vec![manifest_url(tag)?])
        .and_then(|builder| builder.build())
        .map_err(|e| e.to_string())?
        .check()
        .await
        .map_err(|e| e.to_string())?
        .ok_or_else(|| format!("release {tag} is not newer than this app"))?;
    let bytes = update
        .download(|_, _| {}, || {})
        .await
        .map_err(|e| e.to_string())?;
    Ok(Downloaded { update, bytes })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_release_tag_names_its_manifest() {
        assert_eq!(
            manifest_url("v5.0.0-alpha.1").unwrap().as_str(),
            "https://github.com/msetsma/duckyPad-Configurator/releases/download/v5.0.0-alpha.1/latest.json"
        );
    }

    #[test]
    fn anything_but_a_plain_tag_is_refused() {
        for tag in [
            "",
            "..",
            "../../evil",
            "v5/../x",
            "v5.0.0?x=1",
            "v5#x",
            "v5 0",
            "https://evil",
        ] {
            assert!(manifest_url(tag).is_err(), "{tag:?}");
        }
    }
}
