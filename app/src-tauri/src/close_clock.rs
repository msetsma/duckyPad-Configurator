//! When a pending close may ask "close anyway?": only for a page that has gone silent.
//!
//! The clock starts when the shell sends `close_request`. A `question` from the core stops it:
//! the user is reading "Close without saving?", and a second close then must not throw the
//! unsaved edits away, however long the user takes. The page's `answer` or `flushed` starts it
//! again from that moment, and so does a No to the shell's native "close anyway?" dialog. So a
//! second close asks only after `FORCE_AFTER` in which the page owed an answer and sent none.

use std::time::{Duration, Instant};

use serde_json::Value;

/// How long the page may stay silent before a second close asks whether to close anyway.
pub const FORCE_AFTER: Duration = Duration::from_secs(10);

#[derive(Debug, PartialEq, Eq)]
pub struct CloseClock {
    /// Since when the page owes an answer; None while a question waits for the user.
    since: Option<Instant>,
}

impl CloseClock {
    pub const fn new() -> Self {
        Self { since: None }
    }

    /// The shell sent `close_request`.
    pub fn start(&mut self, now: Instant) {
        self.since = Some(now);
    }

    /// The user kept the window at "close anyway?": wait again, unless a question came
    /// meanwhile (then the clock stays stopped until the page answers).
    pub fn resume(&mut self, now: Instant) {
        if self.since.is_some() {
            self.since = Some(now);
        }
    }

    /// A message from the core while the close is pending.
    pub fn core_message(&mut self, msg: &Value) {
        if msg["type"] == "question" {
            self.since = None;
        }
    }

    /// A message from the page while the close is pending.
    pub fn page_message(&mut self, msg: &Value, now: Instant) {
        if msg["type"] == "answer" || msg["type"] == "flushed" {
            self.since = Some(now);
        }
    }

    /// Whether the page has owed an answer for `FORCE_AFTER`: a second close then asks the user.
    pub fn page_silent(&self, now: Instant) -> bool {
        self.since
            .is_some_and(|t| now.saturating_duration_since(t) >= FORCE_AFTER)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    fn clock_at(t0: Instant) -> CloseClock {
        let mut clock = CloseClock::new();
        clock.start(t0);
        clock
    }

    #[test]
    fn a_page_is_silent_after_the_wait() {
        let t0 = Instant::now();
        let clock = clock_at(t0);
        assert!(!clock.page_silent(t0 + FORCE_AFTER - Duration::from_millis(1)));
        assert!(clock.page_silent(t0 + FORCE_AFTER));
    }

    #[test]
    fn a_question_the_user_reads_never_counts_as_silence() {
        let t0 = Instant::now();
        let mut clock = clock_at(t0);
        clock.core_message(&json!({"type": "question", "id": 3, "kind": "askyesno_warning"}));
        assert!(!clock.page_silent(t0 + FORCE_AFTER * 60));
    }

    #[test]
    fn an_answer_starts_the_wait_again() {
        let t0 = Instant::now();
        let mut clock = clock_at(t0);
        clock.core_message(&json!({"type": "question", "id": 3}));
        let t1 = t0 + FORCE_AFTER * 3;
        clock.page_message(&json!({"type": "answer", "id": 3, "value": false}), t1);
        assert!(!clock.page_silent(t1 + FORCE_AFTER - Duration::from_millis(1)));
        assert!(clock.page_silent(t1 + FORCE_AFTER));
    }

    #[test]
    fn keeping_the_window_starts_the_wait_again() {
        let t0 = Instant::now();
        let mut clock = clock_at(t0);
        let t1 = t0 + FORCE_AFTER;
        assert!(clock.page_silent(t1));
        clock.resume(t1); // No at "close anyway?"
        assert!(!clock.page_silent(t1 + FORCE_AFTER - Duration::from_millis(1)));
        assert!(clock.page_silent(t1 + FORCE_AFTER));
    }

    #[test]
    fn keeping_the_window_after_a_question_came_keeps_the_clock_stopped() {
        let t0 = Instant::now();
        let mut clock = clock_at(t0);
        clock.core_message(&json!({"type": "question", "id": 3}));
        clock.resume(t0 + FORCE_AFTER); // a No that comes after the page woke up
        assert!(!clock.page_silent(t0 + FORCE_AFTER * 60));
    }

    #[test]
    fn flushed_starts_the_wait_again_and_other_messages_change_nothing() {
        let t0 = Instant::now();
        let mut clock = clock_at(t0);
        let t1 = t0 + Duration::from_secs(8);
        clock.page_message(&json!({"type": "flushed", "id": 1, "edits": []}), t1);
        clock.page_message(
            &json!({"type": "cmd", "id": 4, "command": {"name": "get_state"}}),
            t1 + FORCE_AFTER,
        );
        clock.core_message(&json!({"type": "state", "version": 9}));
        clock.core_message(&json!({"type": "flush", "id": 2}));
        assert!(!clock.page_silent(t0 + FORCE_AFTER));
        assert!(clock.page_silent(t1 + FORCE_AFTER));
    }
}
