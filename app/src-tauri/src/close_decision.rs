//! The shell's pending-close state and its decisions.
//!
//! Closing the window (or Quit / an update install) starts a `close_request` with a negative id.
//! Only that close's `ok` reply, the core's exit while a close waits, or a Yes at the native
//! "close anyway?" dialog for that same close lets the app exit. Everything else keeps the
//! window, and any decision that arrives after the close it belonged to is ignored.

use std::time::Instant;

use serde_json::Value;

use crate::close_clock::CloseClock;

/// What the shell should do when the user or app asks to close.
#[must_use]
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum RequestDecision {
    /// The app is already closing: let the close or exit go ahead.
    Allow,
    /// Hold back the close and send `close_request` with this negative id.
    Send(i64),
    /// A close is already pending: keep holding back the close.
    Wait,
    /// The page has been silent for `FORCE_AFTER`: hold back and ask "close anyway?" for this id.
    AskForce(i64),
}

/// What the shell should do with a JSON message from the core.
#[must_use]
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ReplyDecision {
    Ignore,
    Exit,
    Refused,
}

/// Whether a core exit or force-close answer should exit the app now.
#[must_use]
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ExitDecision {
    Stay,
    Exit,
}

#[derive(Debug, PartialEq, Eq)]
enum Phase {
    Idle,
    Pending { id: i64, clock: CloseClock },
    Closing,
}

#[derive(Debug, PartialEq, Eq)]
pub struct CloseState {
    phase: Phase,
    next_id: i64,
    /// The pending close id the open "close anyway?" dialog asked about, if one is open.
    force_asking: Option<i64>,
}

impl CloseState {
    pub const fn new() -> Self {
        Self {
            phase: Phase::Idle,
            next_id: -1,
            force_asking: None,
        }
    }

    /// The window, menu Quit, ExitRequested or update install asked to close.
    pub fn request(&mut self, now: Instant) -> RequestDecision {
        match &self.phase {
            Phase::Closing => RequestDecision::Allow,
            Phase::Pending { id, clock } => {
                if clock.page_silent(now) && self.force_asking.is_none() {
                    let asked = *id;
                    self.force_asking = Some(asked);
                    RequestDecision::AskForce(asked)
                } else {
                    RequestDecision::Wait
                }
            }
            Phase::Idle => {
                let id = self.next_id;
                self.next_id -= 1;
                let mut clock = CloseClock::new();
                clock.start(now);
                self.phase = Phase::Pending { id, clock };
                RequestDecision::Send(id)
            }
        }
    }

    /// Sending `close_request` `id` failed (no core running or its pipe closed): drop that
    /// pending close unless another transition already resolved it.
    pub fn send_failed(&mut self, id: i64) {
        if matches!(self.phase, Phase::Pending { id: pending, .. } if pending == id) {
            self.phase = Phase::Idle;
        }
    }

    /// A parsed JSON message from the core's stdout.
    pub fn core_message(&mut self, msg: &Value) -> ReplyDecision {
        let Phase::Pending { id, clock } = &mut self.phase else {
            return ReplyDecision::Ignore;
        };
        clock.core_message(msg);
        if msg["type"] != "reply" || msg["id"].as_i64() != Some(*id) {
            return ReplyDecision::Ignore;
        }
        if msg["ok"] == true {
            self.phase = Phase::Closing;
            ReplyDecision::Exit
        } else {
            self.phase = Phase::Idle;
            ReplyDecision::Refused
        }
    }

    /// A message the page is sending to the core's stdin.
    pub fn page_message(&mut self, msg: &Value, now: Instant) {
        if let Phase::Pending { clock, .. } = &mut self.phase {
            clock.page_message(msg, now);
        }
    }

    /// The core process exited after its stdout finished draining.
    pub fn core_exit(&mut self) -> ExitDecision {
        if matches!(self.phase, Phase::Pending { .. }) {
            self.phase = Phase::Closing;
            ExitDecision::Exit
        } else {
            ExitDecision::Stay
        }
    }

    /// The user answered the native "close anyway?" dialog that opened for `asked`.
    pub fn force_answer(&mut self, asked: i64, yes: bool, now: Instant) -> ExitDecision {
        if self.force_asking != Some(asked) {
            return ExitDecision::Stay;
        }
        self.force_asking = None;
        let Phase::Pending { id, clock } = &mut self.phase else {
            return ExitDecision::Stay;
        };
        if *id != asked {
            return ExitDecision::Stay;
        }
        if yes {
            self.phase = Phase::Closing;
            ExitDecision::Exit
        } else {
            clock.resume(now);
            ExitDecision::Stay
        }
    }

    /// The shell is exiting directly (for example after `request` could not reach the core).
    pub fn mark_closing(&mut self) {
        self.phase = Phase::Closing;
    }
}

#[cfg(test)]
mod tests {
    use std::time::Duration;

    use serde_json::json;

    use super::*;
    use crate::close_clock::FORCE_AFTER;

    fn reply_ok(id: i64) -> Value {
        json!({"type": "reply", "id": id, "ok": true})
    }

    fn reply_refused(id: i64) -> Value {
        json!({"type": "reply", "id": id, "ok": false, "code": "refused"})
    }

    #[test]
    fn first_request_sends_negative_id_and_ok_reply_exits() {
        let t0 = Instant::now();
        let mut state = CloseState::new();

        assert_eq!(state.request(t0), RequestDecision::Send(-1));
        assert_eq!(state.request(t0), RequestDecision::Wait);
        assert_eq!(state.core_message(&reply_ok(-1)), ReplyDecision::Exit);
        assert_eq!(state.request(t0), RequestDecision::Allow);
        assert_eq!(state.core_exit(), ExitDecision::Stay);
    }

    #[test]
    fn refused_reply_clears_pending_and_next_close_gets_a_new_id() {
        let t0 = Instant::now();
        let mut state = CloseState::new();

        assert_eq!(state.request(t0), RequestDecision::Send(-1));
        assert_eq!(
            state.core_message(&reply_refused(-1)),
            ReplyDecision::Refused
        );
        assert_eq!(state.core_exit(), ExitDecision::Stay);
        assert_eq!(state.request(t0), RequestDecision::Send(-2));
    }

    #[test]
    fn unrelated_core_messages_and_wrong_reply_ids_are_ignored() {
        let t0 = Instant::now();
        let mut state = CloseState::new();

        assert_eq!(state.core_message(&reply_ok(-1)), ReplyDecision::Ignore);
        assert_eq!(state.request(t0), RequestDecision::Send(-1));
        assert_eq!(state.core_message(&reply_ok(1)), ReplyDecision::Ignore);
        assert_eq!(state.core_message(&reply_ok(-2)), ReplyDecision::Ignore);
        assert_eq!(
            state.core_message(&json!({"type": "state", "version": 4})),
            ReplyDecision::Ignore
        );
        assert_eq!(state.request(t0), RequestDecision::Wait);
    }

    #[test]
    fn failed_send_clears_pending_and_does_not_clobber_closing() {
        let t0 = Instant::now();
        let mut state = CloseState::new();

        assert_eq!(state.request(t0), RequestDecision::Send(-1));
        state.send_failed(-1);
        assert_eq!(state.core_exit(), ExitDecision::Stay);
        assert_eq!(state.request(t0), RequestDecision::Send(-2));

        assert_eq!(state.core_exit(), ExitDecision::Exit);
        state.send_failed(-2);
        assert_eq!(state.request(t0), RequestDecision::Allow);
    }

    #[test]
    fn mark_closing_allows_subsequent_close_requests() {
        let t0 = Instant::now();
        let mut state = CloseState::new();

        state.mark_closing();
        assert_eq!(state.request(t0), RequestDecision::Allow);
        assert_eq!(state.core_exit(), ExitDecision::Stay);
    }

    #[test]
    fn core_exit_exits_only_when_a_close_is_pending() {
        let t0 = Instant::now();
        let mut state = CloseState::new();

        assert_eq!(state.core_exit(), ExitDecision::Stay);
        assert_eq!(state.request(t0), RequestDecision::Send(-1));
        assert_eq!(state.core_exit(), ExitDecision::Exit);
        assert_eq!(state.core_exit(), ExitDecision::Stay);
        assert_eq!(state.request(t0), RequestDecision::Allow);
    }

    #[test]
    fn silent_page_asks_once_and_yes_exits() {
        let t0 = Instant::now();
        let mut state = CloseState::new();

        assert_eq!(state.request(t0), RequestDecision::Send(-1));
        assert_eq!(
            state.request(t0 + FORCE_AFTER - Duration::from_millis(1)),
            RequestDecision::Wait
        );
        let t1 = t0 + FORCE_AFTER;
        assert_eq!(state.request(t1), RequestDecision::AskForce(-1));
        assert_eq!(state.request(t1), RequestDecision::Wait);

        assert_eq!(state.force_answer(-1, true, t1), ExitDecision::Exit);
        assert_eq!(state.request(t1), RequestDecision::Allow);
        assert_eq!(state.core_exit(), ExitDecision::Stay);
    }

    #[test]
    fn force_no_keeps_window_and_restarts_the_wait() {
        let t0 = Instant::now();
        let mut state = CloseState::new();

        assert_eq!(state.request(t0), RequestDecision::Send(-1));
        let t1 = t0 + FORCE_AFTER;
        assert_eq!(state.request(t1), RequestDecision::AskForce(-1));

        let t2 = t1 + Duration::from_secs(2);
        assert_eq!(state.force_answer(-1, false, t2), ExitDecision::Stay);
        assert_eq!(
            state.request(t2 + FORCE_AFTER - Duration::from_millis(1)),
            RequestDecision::Wait
        );
        assert_eq!(
            state.request(t2 + FORCE_AFTER),
            RequestDecision::AskForce(-1)
        );
    }

    #[test]
    fn question_stops_the_wait_until_page_answers() {
        let t0 = Instant::now();
        let mut state = CloseState::new();

        assert_eq!(state.request(t0), RequestDecision::Send(-1));
        assert_eq!(
            state.core_message(&json!({"type": "question", "id": 3})),
            ReplyDecision::Ignore
        );
        assert_eq!(state.request(t0 + FORCE_AFTER * 60), RequestDecision::Wait);

        let t1 = t0 + FORCE_AFTER * 60;
        state.page_message(&json!({"type": "answer", "id": 3, "value": false}), t1);
        assert_eq!(
            state.request(t1 + FORCE_AFTER - Duration::from_millis(1)),
            RequestDecision::Wait
        );
        assert_eq!(
            state.request(t1 + FORCE_AFTER),
            RequestDecision::AskForce(-1)
        );
    }

    #[test]
    fn flushed_from_page_restarts_the_wait() {
        let t0 = Instant::now();
        let mut state = CloseState::new();

        assert_eq!(state.request(t0), RequestDecision::Send(-1));
        let t1 = t0 + Duration::from_secs(8);
        state.page_message(&json!({"type": "flushed", "id": 1, "edits": []}), t1);
        assert_eq!(state.request(t0 + FORCE_AFTER), RequestDecision::Wait);
        assert_eq!(
            state.request(t1 + FORCE_AFTER),
            RequestDecision::AskForce(-1)
        );
    }

    #[test]
    fn question_during_force_dialog_keeps_clock_stopped_after_no() {
        let t0 = Instant::now();
        let mut state = CloseState::new();

        assert_eq!(state.request(t0), RequestDecision::Send(-1));
        let t1 = t0 + FORCE_AFTER;
        assert_eq!(state.request(t1), RequestDecision::AskForce(-1));

        assert_eq!(
            state.core_message(&json!({"type": "question", "id": 3})),
            ReplyDecision::Ignore
        );
        assert_eq!(state.force_answer(-1, false, t1), ExitDecision::Stay);
        assert_eq!(state.request(t1 + FORCE_AFTER * 60), RequestDecision::Wait);
    }

    #[test]
    fn ok_reply_while_force_dialog_is_open_exits_and_late_force_answer_is_ignored() {
        let t0 = Instant::now();
        let mut state = CloseState::new();

        assert_eq!(state.request(t0), RequestDecision::Send(-1));
        let t1 = t0 + FORCE_AFTER;
        assert_eq!(state.request(t1), RequestDecision::AskForce(-1));

        assert_eq!(state.core_message(&reply_ok(-1)), ReplyDecision::Exit);
        assert_eq!(state.force_answer(-1, true, t1), ExitDecision::Stay);
        assert_eq!(state.request(t1), RequestDecision::Allow);
    }

    #[test]
    fn refused_reply_while_force_dialog_is_open_makes_yes_a_noop() {
        let t0 = Instant::now();
        let mut state = CloseState::new();

        assert_eq!(state.request(t0), RequestDecision::Send(-1));
        let t1 = t0 + FORCE_AFTER;
        assert_eq!(state.request(t1), RequestDecision::AskForce(-1));

        assert_eq!(
            state.core_message(&reply_refused(-1)),
            ReplyDecision::Refused
        );
        assert_eq!(state.force_answer(-1, true, t1), ExitDecision::Stay);
        assert_eq!(state.request(t1), RequestDecision::Send(-2));
    }

    #[test]
    fn stale_force_dialog_does_not_affect_a_later_pending_close() {
        let t0 = Instant::now();
        let mut state = CloseState::new();

        assert_eq!(state.request(t0), RequestDecision::Send(-1));
        let t1 = t0 + FORCE_AFTER;
        assert_eq!(state.request(t1), RequestDecision::AskForce(-1));

        assert_eq!(
            state.core_message(&reply_refused(-1)),
            ReplyDecision::Refused
        );
        let t2 = t1 + Duration::from_secs(1);
        assert_eq!(state.request(t2), RequestDecision::Send(-2));
        let t3 = t2 + FORCE_AFTER;
        assert_eq!(state.request(t3), RequestDecision::Wait);

        assert_eq!(state.force_answer(-1, true, t3), ExitDecision::Stay);
        assert_eq!(state.request(t3), RequestDecision::AskForce(-2));
        assert_eq!(state.force_answer(-2, true, t3), ExitDecision::Exit);
    }

    #[test]
    fn core_exit_while_force_dialog_is_open_exits_and_late_force_answer_is_ignored() {
        let t0 = Instant::now();
        let mut state = CloseState::new();

        assert_eq!(state.request(t0), RequestDecision::Send(-1));
        let t1 = t0 + FORCE_AFTER;
        assert_eq!(state.request(t1), RequestDecision::AskForce(-1));

        assert_eq!(state.core_exit(), ExitDecision::Exit);
        assert_eq!(state.force_answer(-1, true, t1), ExitDecision::Stay);
        assert_eq!(state.force_answer(-1, false, t1), ExitDecision::Stay);
        assert_eq!(state.request(t1), RequestDecision::Allow);
    }
}
