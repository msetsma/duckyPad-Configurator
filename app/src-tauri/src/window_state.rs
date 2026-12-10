//! Window size memory (feature A5, edge case WN-4): the main window comes back with the size,
//! position and maximised state it had when the app last exited.
//!
//! - Saved in logical px, relative to the monitor the window was on, in
//!   `<app config dir>/window-state.json`. A monitor at another scale (DPI) then shows the
//!   window at the same size.
//! - On start the saved rect goes back to the same monitor (same name; the same origin too
//!   when two share a name), clamped to its work area. When that monitor is gone, the window
//!   is centred on the primary monitor at the saved size, clamped to it. With no file, or an
//!   unreadable one, the window keeps the config's centred default.
//! - The window starts hidden (`tauri.conf.json`) and is shown after the restore, so it never
//!   jumps. Every move and resize of a normal window is tracked (`Tracker`); a maximised window
//!   keeps the last normal rect and a minimised one changes nothing. The file is written once,
//!   at exit.

use std::sync::Mutex;

use serde_json::{json, Value};
use tauri::{AppHandle, Manager, Monitor, Window};

const FILE_NAME: &str = "window-state.json";
const FORMAT: u64 = 1;

/// The window as it was saved: logical px from the top-left of its monitor.
#[derive(Debug, Clone, PartialEq)]
pub struct Saved {
    pub monitor: Option<String>,
    /// The monitor's top-left in physical px, which tells apart two monitors of one name.
    pub monitor_origin: (i32, i32),
    pub x: f64,
    pub y: f64,
    pub width: f64,
    pub height: f64,
    pub maximized: bool,
}

/// A rectangle in physical px.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Rect {
    pub x: i32,
    pub y: i32,
    pub width: u32,
    pub height: u32,
}

/// What the placement needs of a monitor.
#[derive(Debug, Clone, PartialEq)]
pub struct Screen {
    pub name: Option<String>,
    pub origin: (i32, i32),
    /// The monitor without the task bar or the dock.
    pub work: Rect,
    pub scale: f64,
}

impl From<&Monitor> for Screen {
    fn from(monitor: &Monitor) -> Self {
        let work = monitor.work_area();
        Self {
            name: monitor.name().cloned(),
            origin: (monitor.position().x, monitor.position().y),
            work: Rect {
                x: work.position.x,
                y: work.position.y,
                width: work.size.width,
                height: work.size.height,
            },
            scale: monitor.scale_factor(),
        }
    }
}

/// How the window is shown, as it reports it at a move or resize.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Shown {
    Normal,
    Maximized,
    Minimized,
}

/// The last normal rect of the window and whether it is maximised, from its moves and resizes.
///
/// On Windows the move that maximises or minimises the window comes before the window reports
/// it, so that move looks like a normal one. The resize after it reports the new state: a
/// normal rect at the window's present place is then that move, and the rect before it comes back.
#[derive(Debug, Clone, PartialEq)]
pub struct Tracker {
    normal: Option<Saved>,
    before_move: Option<Saved>,
    maximized: bool,
}

impl Tracker {
    pub const fn new() -> Self {
        Self {
            normal: None,
            before_move: None,
            maximized: false,
        }
    }

    /// The window was placed as `saved` at start.
    pub fn start(saved: Option<Saved>) -> Self {
        let maximized = saved.as_ref().is_some_and(|s| s.maximized);
        Self {
            normal: saved.map(|s| Saved {
                maximized: false,
                ..s
            }),
            before_move: None,
            maximized,
        }
    }

    /// The window moved; `now` is where it is.
    pub fn moved(&mut self, now: Saved, shown: Shown) {
        match shown {
            Shown::Normal => self.before_move = self.normal.replace(now),
            Shown::Maximized => self.maximized = true,
            Shown::Minimized => {}
        }
    }

    /// The window was resized; `now` is its rect.
    pub fn resized(&mut self, now: Saved, shown: Shown) {
        if shown == Shown::Normal {
            self.normal = Some(now);
            self.maximized = false;
            return;
        }
        if self.normal.as_ref().is_some_and(|n| same_place(n, &now)) {
            self.normal = self.before_move.take();
        }
        if shown == Shown::Maximized {
            self.maximized = true;
        }
    }

    /// What to write to the file.
    pub fn saved(&self) -> Option<Saved> {
        self.normal.clone().map(|s| Saved {
            maximized: self.maximized,
            ..s
        })
    }
}

fn same_place(a: &Saved, b: &Saved) -> bool {
    (&a.monitor, a.monitor_origin, a.x, a.y) == (&b.monitor, b.monitor_origin, b.x, b.y)
}

static TRACKER: Mutex<Tracker> = Mutex::new(Tracker::new());

fn tracker() -> std::sync::MutexGuard<'static, Tracker> {
    TRACKER.lock().unwrap_or_else(|e| e.into_inner())
}

/// The monitor the window was saved on, if it is still there.
fn saved_screen<'a>(saved: &Saved, screens: &'a [Screen]) -> Option<&'a Screen> {
    let named = |screen: &&Screen| saved.monitor.is_some() && screen.name == saved.monitor;
    screens
        .iter()
        .filter(named)
        .find(|screen| screen.origin == saved.monitor_origin)
        .or_else(|| screens.iter().find(named))
}

/// `start` moved as little as possible so that `length` fits in `from..from + room`.
fn clamp_axis(start: i64, length: u32, from: i32, room: u32) -> i32 {
    let last = i64::from(from) + i64::from(room) - i64::from(length);
    start.clamp(i64::from(from), last.max(i64::from(from))) as i32
}

/// Logical px of `screen` in physical px, at least 1 and at most `room`.
fn physical(logical: f64, scale: f64, room: u32) -> u32 {
    ((logical * scale).round() as u32).clamp(1, room.max(1))
}

/// Where the saved window goes: on its monitor, clamped to the work area; else centred on the
/// primary monitor (the first one when none is primary). None when there is no monitor.
/// `frame` is what the border and title bar add to the inner size (physical px): the whole
/// window, frame included, stays on the work area.
pub fn place(
    saved: &Saved,
    screens: &[Screen],
    primary: Option<&Screen>,
    frame: (u32, u32),
) -> Option<Rect> {
    let fit = |screen: &Screen| {
        let work = screen.work;
        let width = physical(
            saved.width,
            screen.scale,
            work.width.saturating_sub(frame.0),
        );
        let height = physical(
            saved.height,
            screen.scale,
            work.height.saturating_sub(frame.1),
        );
        (work, width, height)
    };
    if let Some(screen) = saved_screen(saved, screens) {
        let (work, width, height) = fit(screen);
        let x = i64::from(screen.origin.0) + (saved.x * screen.scale).round() as i64;
        let y = i64::from(screen.origin.1) + (saved.y * screen.scale).round() as i64;
        return Some(Rect {
            x: clamp_axis(x, width + frame.0, work.x, work.width),
            y: clamp_axis(y, height + frame.1, work.y, work.height),
            width,
            height,
        });
    }
    let screen = primary.or(screens.first())?;
    let (work, width, height) = fit(screen);
    Some(Rect {
        x: work.x + (work.width.saturating_sub(width + frame.0) / 2) as i32,
        y: work.y + (work.height.saturating_sub(height + frame.1) / 2) as i32,
        width,
        height,
    })
}

/// The scale of the monitor whose work area holds the top-left of `rect`, a rect `place` returned;
/// None when no monitor holds it.
pub fn scale_at(rect: Rect, screens: &[Screen]) -> Option<f64> {
    screens
        .iter()
        .find(|s| {
            let w = s.work;
            let (x, y) = (i64::from(rect.x), i64::from(rect.y));
            (i64::from(w.x)..i64::from(w.x) + i64::from(w.width)).contains(&x)
                && (i64::from(w.y)..i64::from(w.y) + i64::from(w.height)).contains(&y)
        })
        .map(|s| s.scale)
}

/// Move and size the window to `rect` (physical px at the scale of the monitor it lands on).
///
/// macOS converts a physical position and size with the window's current scale, not the scale
/// of the monitor it goes to, so a hidden window on a 2x display sent to a 1x one would land at
/// half the place and half the size. There the rect goes in points (logical px) of its own
/// monitor. Elsewhere it goes in physical px, which the system takes as is.
fn put(window: &Window, rect: Rect, screens: &[Screen]) {
    if cfg!(target_os = "macos") {
        use tauri::{LogicalPosition, LogicalSize};
        let scale = scale_at(rect, screens).unwrap_or_else(|| window.scale_factor().unwrap_or(1.0));
        let _ = window.set_position(LogicalPosition::new(
            f64::from(rect.x) / scale,
            f64::from(rect.y) / scale,
        ));
        let _ = window.set_size(LogicalSize::new(
            f64::from(rect.width) / scale,
            f64::from(rect.height) / scale,
        ));
    } else {
        use tauri::{PhysicalPosition, PhysicalSize};
        // Position first: a move to a monitor of another scale resizes the window.
        let _ = window.set_position(PhysicalPosition::new(rect.x, rect.y));
        let _ = window.set_size(PhysicalSize::new(rect.width, rect.height));
    }
}

/// Write `text` to `path` through a sibling temporary file, so a failed or cut write never
/// leaves a broken file where the last good one was.
pub fn write_replacing(path: &std::path::Path, text: &str) -> std::io::Result<()> {
    let mut temporary = path.as_os_str().to_owned();
    temporary.push(".tmp");
    let temporary = std::path::PathBuf::from(temporary);
    std::fs::write(&temporary, text)?;
    std::fs::rename(&temporary, path).inspect_err(|_| {
        let _ = std::fs::remove_file(&temporary);
    })
}

/// The window at `rect` (physical px) on `screen`, in the saved form.
pub fn saved_from(rect: Rect, screen: &Screen, maximized: bool) -> Saved {
    Saved {
        monitor: screen.name.clone(),
        monitor_origin: screen.origin,
        x: f64::from(rect.x - screen.origin.0) / screen.scale,
        y: f64::from(rect.y - screen.origin.1) / screen.scale,
        width: f64::from(rect.width) / screen.scale,
        height: f64::from(rect.height) / screen.scale,
        maximized,
    }
}

pub fn to_json(saved: &Saved) -> Value {
    json!({
        "format": FORMAT,
        "monitor": saved.monitor,
        "monitorX": saved.monitor_origin.0,
        "monitorY": saved.monitor_origin.1,
        "x": saved.x,
        "y": saved.y,
        "width": saved.width,
        "height": saved.height,
        "maximized": saved.maximized,
    })
}

/// The saved window from the file's JSON; None for another format or a value out of range.
pub fn from_json(value: &Value) -> Option<Saved> {
    if value["format"].as_u64() != Some(FORMAT) {
        return None;
    }
    let number = |key: &str| value[key].as_f64().filter(|n| n.is_finite());
    let origin = |key: &str| i32::try_from(value[key].as_i64()?).ok();
    let size = |key: &str| number(key).filter(|n| *n >= 1.0 && *n <= 100_000.0);
    let offset = |key: &str| number(key).filter(|n| n.abs() <= 100_000.0);
    let monitor = match &value["monitor"] {
        Value::Null => None,
        Value::String(name) => Some(name.clone()),
        _ => return None,
    };
    Some(Saved {
        monitor,
        monitor_origin: (origin("monitorX")?, origin("monitorY")?),
        x: offset("x")?,
        y: offset("y")?,
        width: size("width")?,
        height: size("height")?,
        maximized: value["maximized"].as_bool()?,
    })
}

fn file(app: &AppHandle) -> Option<std::path::PathBuf> {
    app.path()
        .app_config_dir()
        .ok()
        .map(|dir| dir.join(FILE_NAME))
}

fn load(app: &AppHandle) -> Option<Saved> {
    let text = std::fs::read_to_string(file(app)?).ok()?;
    from_json(&serde_json::from_str(&text).ok()?)
}

/// Put the window where it was saved, then show it. It is shown even when nothing is restored.
pub fn restore(window: &Window) {
    let mut start = load(window.app_handle());
    if let Some(saved) = start.clone() {
        let screens: Vec<Screen> = window
            .available_monitors()
            .unwrap_or_default()
            .iter()
            .map(Screen::from)
            .collect();
        let primary = window
            .primary_monitor()
            .ok()
            .flatten()
            .map(|m| Screen::from(&m));
        let frame = match (window.outer_size(), window.inner_size()) {
            (Ok(outer), Ok(inner)) => (
                outer.width.saturating_sub(inner.width),
                outer.height.saturating_sub(inner.height),
            ),
            _ => (0, 0),
        };
        if let Some(rect) = place(&saved, &screens, primary.as_ref(), frame) {
            put(window, rect, &screens);
            // The tracker starts from where the window is now, clamped, not from the file.
            if let Some((placed, _)) = snapshot(window) {
                start = Some(Saved {
                    maximized: saved.maximized,
                    ..placed
                });
            }
        }
    }
    let maximized = start.as_ref().is_some_and(|s| s.maximized);
    *tracker() = Tracker::start(start);
    if maximized {
        let _ = window.maximize();
    }
    let _ = window.show();
}

/// The window's rect and how it is shown; None when it cannot tell.
fn snapshot(window: &Window) -> Option<(Saved, Shown)> {
    let shown = if window.is_minimized().ok()? {
        Shown::Minimized
    } else if window.is_maximized().ok()? {
        Shown::Maximized
    } else {
        Shown::Normal
    };
    let position = window.outer_position().ok()?;
    let size = window.inner_size().ok()?;
    let monitor = window.current_monitor().ok()??;
    let rect = Rect {
        x: position.x,
        y: position.y,
        width: size.width,
        height: size.height,
    };
    Some((saved_from(rect, &Screen::from(&monitor), false), shown))
}

/// The main window moved.
pub fn moved(window: &Window) {
    if let Some((now, shown)) = snapshot(window) {
        tracker().moved(now, shown);
    }
}

/// The main window was resized.
pub fn resized(window: &Window) {
    if let Some((now, shown)) = snapshot(window) {
        tracker().resized(now, shown);
    }
}

/// Write the tracked window to the file; called once, when the app exits.
pub fn save(app: &AppHandle) {
    let Some(saved) = tracker().saved() else {
        return;
    };
    let Some(path) = file(app) else {
        return;
    };
    let written = path
        .parent()
        .map_or(Ok(()), std::fs::create_dir_all)
        .and_then(|()| write_replacing(&path, &to_json(&saved).to_string()));
    if let Err(e) = written {
        crate::shell_log::write(
            crate::shell_log::Level::Warning,
            "shell",
            &format!("window state: cannot write {}: {e}", path.display()),
        );
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn screen(name: &str, origin: (i32, i32), size: (u32, u32), scale: f64) -> Screen {
        Screen {
            name: Some(name.to_owned()),
            origin,
            // A 40 px task bar at the bottom.
            work: Rect {
                x: origin.0,
                y: origin.1,
                width: size.0,
                height: size.1 - 40,
            },
            scale,
        }
    }

    fn saved(monitor: &str, origin: (i32, i32), rect: (f64, f64, f64, f64)) -> Saved {
        Saved {
            monitor: Some(monitor.to_owned()),
            monitor_origin: origin,
            x: rect.0,
            y: rect.1,
            width: rect.2,
            height: rect.3,
            maximized: false,
        }
    }

    const NO_FRAME: (u32, u32) = (0, 0);

    const fn rect(x: i32, y: i32, width: u32, height: u32) -> Rect {
        Rect {
            x,
            y,
            width,
            height,
        }
    }

    #[test]
    fn a_window_inside_its_monitor_comes_back_where_it_was() {
        let screens = [
            screen("A", (0, 0), (1920, 1080), 1.0),
            screen("B", (1920, 0), (2560, 1440), 1.0),
        ];
        let at = rect(2000, 100, 1280, 860);
        let kept = saved_from(at, &screens[1], false);
        assert_eq!(kept.x, 80.0);
        assert_eq!(
            place(&kept, &screens, Some(&screens[0]), NO_FRAME),
            Some(at)
        );
    }

    #[test]
    fn sizes_are_logical_so_another_scale_keeps_the_size_on_screen() {
        let before = screen("A", (0, 0), (1920, 1080), 1.0);
        let kept = saved_from(rect(100, 50, 1280, 860), &before, false);
        let now = [screen("A", (0, 0), (3840, 2160), 2.0)];
        assert_eq!(
            place(&kept, &now, None, NO_FRAME),
            Some(rect(200, 100, 2560, 1720))
        );
    }

    #[test]
    fn a_window_partly_off_its_monitor_is_moved_onto_it() {
        let screens = [screen("A", (0, 0), (1920, 1080), 1.0)];
        let off = saved("A", (0, 0), (1500.0, -30.0, 1280.0, 860.0));
        assert_eq!(
            place(&off, &screens, None, NO_FRAME),
            Some(rect(640, 0, 1280, 860))
        );
    }

    #[test]
    fn the_frame_stays_on_the_work_area_too() {
        let screens = [screen("A", (0, 0), (1920, 1080), 1.0)];
        let low = saved("A", (0, 0), (1000.0, 500.0, 1280.0, 860.0));
        assert_eq!(
            place(&low, &screens, None, (16, 39)),
            Some(rect(624, 141, 1280, 860))
        );
        let big = saved("A", (0, 0), (0.0, 0.0, 1920.0, 1080.0));
        assert_eq!(
            place(&big, &screens, None, (16, 39)),
            Some(rect(0, 0, 1904, 1001))
        );
    }

    #[test]
    fn a_window_larger_than_the_work_area_is_cut_to_it() {
        let screens = [screen("A", (0, 0), (1366, 768), 1.0)];
        let big = saved("A", (0, 0), (10.0, 10.0, 1920.0, 1080.0));
        assert_eq!(
            place(&big, &screens, None, NO_FRAME),
            Some(rect(0, 0, 1366, 728))
        );
    }

    #[test]
    fn a_window_on_a_monitor_that_is_gone_is_centred_on_the_primary_one() {
        let primary = screen("A", (0, 0), (1920, 1080), 1.0);
        let screens = [screen("C", (-1280, 0), (1280, 1024), 1.0), primary.clone()];
        let lost = saved("B", (1920, 0), (300.0, 200.0, 1280.0, 860.0));
        assert_eq!(
            place(&lost, &screens, Some(&primary), NO_FRAME),
            Some(rect(320, 90, 1280, 860))
        );
        // No primary monitor reported: the first one.
        assert_eq!(
            place(&lost, &screens, None, NO_FRAME),
            Some(rect(-1280, 62, 1280, 860))
        );
    }

    #[test]
    fn two_monitors_of_one_name_are_told_apart_by_their_origin() {
        let screens = [
            screen("DELL", (0, 0), (1920, 1080), 1.0),
            screen("DELL", (1920, 0), (1920, 1080), 1.0),
        ];
        let right = saved("DELL", (1920, 0), (100.0, 100.0, 800.0, 600.0));
        assert_eq!(
            place(&right, &screens, None, NO_FRAME),
            Some(rect(2020, 100, 800, 600))
        );
        // Rearranged: the name alone still finds a monitor.
        let moved = saved("DELL", (5000, 0), (100.0, 100.0, 800.0, 600.0));
        assert_eq!(
            place(&moved, &screens, None, NO_FRAME),
            Some(rect(100, 100, 800, 600))
        );
    }

    #[test]
    fn no_monitor_places_nothing() {
        let kept = saved("A", (0, 0), (0.0, 0.0, 800.0, 600.0));
        assert_eq!(place(&kept, &[], None, NO_FRAME), None);
    }

    #[test]
    fn a_maximised_window_keeps_its_normal_rect() {
        let a = |x: f64| saved("A", (0, 0), (x, 100.0, 1280.0, 860.0));
        let maxed = saved("A", (0, 0), (-7.0, 0.0, 1920.0, 1040.0));
        let mut tracker = Tracker::start(Some(a(10.0)));
        tracker.moved(a(150.0), Shown::Normal);
        // Windows: the move that maximises comes first and still reports a normal window.
        tracker.moved(maxed.clone(), Shown::Normal);
        tracker.resized(maxed.clone(), Shown::Maximized);
        tracker.moved(maxed.clone(), Shown::Maximized);
        let mut kept = a(150.0);
        kept.maximized = true;
        assert_eq!(tracker.saved(), Some(kept));
        // Back to normal: the move still reports maximised, the resize the normal rect.
        tracker.moved(a(150.0), Shown::Maximized);
        tracker.resized(a(150.0), Shown::Normal);
        assert_eq!(tracker.saved(), Some(a(150.0)));
    }

    #[test]
    fn a_minimised_window_keeps_its_normal_rect_and_state() {
        let a = saved("A", (0, 0), (150.0, 100.0, 1280.0, 860.0));
        let parked = saved("A", (0, 0), (-32000.0, -32000.0, 160.0, 28.0));
        let mut tracker = Tracker::start(Some(Saved {
            maximized: true,
            ..a.clone()
        }));
        tracker.moved(parked.clone(), Shown::Normal);
        tracker.resized(parked, Shown::Minimized);
        assert_eq!(
            tracker.saved(),
            Some(Saved {
                maximized: true,
                ..a
            })
        );
    }

    #[test]
    fn nothing_tracked_writes_nothing() {
        assert_eq!(Tracker::new().saved(), None);
        assert_eq!(Tracker::start(None).saved(), None);
    }

    #[test]
    fn the_file_round_trips_and_a_bad_one_is_ignored() {
        let mut kept = saved("\\\\.\\DISPLAY1", (0, 0), (12.5, 40.0, 1280.0, 860.0));
        kept.maximized = true;
        assert_eq!(from_json(&to_json(&kept)), Some(kept.clone()));
        kept.monitor = None;
        assert_eq!(from_json(&to_json(&kept)), Some(kept.clone()));

        let mut bad = to_json(&kept);
        bad["width"] = json!(0);
        assert_eq!(from_json(&bad), None);
        let mut other = to_json(&kept);
        other["format"] = json!(2);
        assert_eq!(from_json(&other), None);
        assert_eq!(from_json(&json!({"x": 1})), None);
    }

    #[test]
    fn the_scale_is_the_one_of_the_monitor_the_rect_lands_on() {
        let screens = [
            screen("Retina", (0, 0), (2880, 1800), 2.0),
            screen("External", (2880, 0), (1920, 1080), 1.0),
        ];
        assert_eq!(scale_at(rect(3000, 100, 800, 600), &screens), Some(1.0));
        assert_eq!(scale_at(rect(100, 100, 800, 600), &screens), Some(2.0));
        assert_eq!(scale_at(rect(-500, 100, 800, 600), &screens), None);
    }

    #[test]
    fn a_write_replaces_the_file_whole_and_leaves_no_temporary_file() {
        let dir = std::env::temp_dir().join(format!("dp-window-state-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let path = dir.join(FILE_NAME);
        std::fs::write(&path, "old").unwrap();
        write_replacing(&path, "{\"new\": true}").unwrap();
        assert_eq!(std::fs::read_to_string(&path).unwrap(), "{\"new\": true}");
        assert_eq!(std::fs::read_dir(&dir).unwrap().count(), 1);
        std::fs::remove_dir_all(&dir).unwrap();
    }
}
