"""The dialog bridge of the core process (F2 phase 3): a flow's dialog is a question to the UI, and the flow waits.

``Questions.ask`` runs on the flow thread. It sends a ``protocol.Question`` and
blocks until the main thread hands in the UI's ``Answer`` (``Questions.answer``).
No UI answers No (F2 rule 4): ``reset`` answers every
open question with ``protocol.NO_ANSWER`` and, while no UI is attached, every
later one at once. The core resets at end of file on stdin, at every ``hello``
(a new page detaches the old one), and at the first failed write to stdout.

``BridgeDialogs`` is the ``ui_ports`` dialog protocols (``Dialogs``,
``SaveDialogs``, ``OkCancelDialogs``) and Connect's device picker over
``Questions``.
A refusal (``askyesno_warning``, ``askokcancel``) without an answer is No. A
question whose No or OK goes on cannot take a missing answer for it (D17): a plain
``askyesno`` (No picks the duckyPad 2020) and the warnings in ``CHOICE_WARNINGS``
(Save's stale key file question, whose No keeps the old files and goes on writing,
and Save's skipped-items notice, whose OK goes on writing) raise
``ui_ports.ChoiceUnansweredError`` instead, so Connect or Open folder loads nothing
and Save cancels before any device write.
``ask_save_preview`` sends Save's preview (F21); no answer is False, so Save stops before it writes.
``CoreStatus`` is ``ui_ports.StatusLine`` over ``Status`` messages.

``Questions.flush`` asks for the UI's pending text edits the same way (a ``FlushRequest``
answered by ``Flushed``); with no answer it raises ``ChoiceUnansweredError``, so the
operation it opens is cancelled before it reads the model (D17).
"""

import itertools
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import cast

from dpconfig.adapters.console_log import console
from dpconfig.entrypoints.core_process.protocol import (
    NO_ANSWER,
    AnswerValue,
    ConnectDiff,
    DeviceChoice,
    FlushEdit,
    FlushRequest,
    Progress,
    Question,
    QuestionButtons,
    QuestionKind,
    SavePreview,
    SaveResult,
    SaveStep,
    Status,
)
from dpconfig.entrypoints.core_process.transport import LineWriter
from dpconfig.service_layer import load_notice, save_changes, stale_key_files
from dpconfig.service_layer.ui_ports import Buttons, ChoiceUnansweredError


__all__ = ['CHOICE_WARNINGS', 'BridgeDialogs', 'CoreStatus', 'Questions']

_BOOL = frozenset(
    {QuestionKind.ASKYESNO, QuestionKind.ASKOKCANCEL, QuestionKind.ASKYESNO_WARNING, QuestionKind.SAVE_PREVIEW}
)
_SHOW = frozenset({QuestionKind.SHOWINFO, QuestionKind.SHOWERROR, QuestionKind.SHOWWARNING})
_PATH = frozenset({QuestionKind.ASKDIRECTORY, QuestionKind.ASKOPENFILENAME})
# The warning titles (``askyesno_warning``, ``showwarning``) whose No or OK goes on writing: no answer must
# cancel, never answer for the user (D17).
CHOICE_WARNINGS = frozenset({stale_key_files.STALE_TITLE, load_notice.NOTICE_TITLE})


@dataclass  # gate: mutable: the main thread sets value, then the event
class _Open:
    kind: QuestionKind | None  # None: a flush request
    choices: int
    event: threading.Event = field(default_factory=threading.Event)
    value: object = None
    answered: bool = False


def _no_answer_value(question: _Open) -> object:
    return None if question.kind is None else NO_ANSWER[question.kind]


@dataclass(frozen=True)
class _Extras:
    """What one kind of question adds: the rows of ``pick_device`` as text (``Question.choices``) and as columns
    (``Question.devices``), and Save's changes for ``save_preview`` (``Question.preview``)."""

    choices: tuple[str, ...] = ()
    devices: tuple[DeviceChoice, ...] = ()
    preview: SavePreview | None = None
    diff: ConnectDiff | None = None


_NO_EXTRAS = _Extras()


def _question_buttons(buttons: Buttons | None) -> QuestionButtons | None:
    if buttons is None:
        return None
    return QuestionButtons(yes=buttons.yes, no=buttons.no, danger=buttons.danger)


def _fits(question: _Open, value: object) -> bool:
    """Whether ``value`` answers ``question``: a bool, null, a path, or a row of its choices (-1 for Cancel)."""
    if question.kind is None:  # a flush request takes only ``Flushed``
        return False
    if question.kind in _BOOL:  # value: object, as a malformed answer arrives as one that fits nothing
        return isinstance(value, bool)
    if question.kind in _SHOW:
        return value is None
    if question.kind in _PATH:
        return isinstance(value, str)
    return isinstance(value, int) and not isinstance(value, bool) and -1 <= value < question.choices


class Questions:
    """The open questions of the flow thread, and whether a UI is there to answer them."""

    def __init__(self, writer: LineWriter) -> None:
        self._writer = writer
        # Held while a question is registered and written, and while a hello resets and replies, so a new page
        # never gets a question that was answered No already, nor one before its HelloReply. Reentrant: a failed
        # write in ``ask`` calls ``reset`` through the writer's ``when_gone`` hook on the same thread.
        self._lock = threading.RLock()
        self._open: dict[int, _Open] = {}
        self._ids = itertools.count(1)
        self._attached = False
        writer.when_gone(lambda: self.reset(attached=False, reason='send failed'))

    @property
    def attached(self) -> bool:
        """A UI is there to answer: an accepted ``hello`` and no failed write since."""
        return self._attached and self._writer.alive

    def reset(self, *, attached: bool, reason: str, then: Callable[[], object] | None = None) -> None:
        """Answer every open question No; from now on questions go to a UI only when ``attached``.

        ``then`` runs before any new question can be written (a hello sends its replies there).
        """
        with self._lock:
            self._attached = attached
            open_now, self._open = self._open, {}
            if then is not None:
                then()
        for question in open_now.values():
            question.value = _no_answer_value(question)
            question.event.set()
        if open_now:
            console.info('%s: %d open question(s) answered No', reason, len(open_now))

    def ask(
        self,
        kind: QuestionKind,
        title: str | None = None,
        message: str | None = None,
        *,
        unanswered: bool = False,
        extras: _Extras = _NO_EXTRAS,
        buttons: Buttons | None = None,
    ) -> AnswerValue:
        """Send the question and wait for its answer; ``NO_ANSWER[kind]`` when no UI answers it.

        ``unanswered``: no answer raises ``ChoiceUnansweredError`` instead, for a question whose No or OK
        goes on (D17). ``extras``: the picker's rows or Save's changes. ``buttons``: what the buttons say
        (``Question.buttons``).
        """
        with self._lock:
            if not (self._attached and self._writer.alive):
                console.info('question %s %r got no answer: no UI', kind, title)
                return self._no_answer(kind, unanswered=unanswered)
            qid = next(self._ids)
            question = _Open(kind, len(extras.choices))
            self._open[qid] = question
            question_line = Question(
                id=qid,
                kind=kind,
                title=title,
                message=message,
                choices=extras.choices,
                devices=extras.devices,
                buttons=_question_buttons(buttons),
                preview=extras.preview,
                diff=extras.diff,
            )
            self._writer.send(question_line)
        question.event.wait()  # a failed send has reset already, so this returns
        return cast(AnswerValue, question.value) if question.answered else self._no_answer(kind, unanswered=unanswered)

    def flush(self) -> tuple[FlushEdit, ...]:
        """Ask the UI for its pending text edits and wait; ``ChoiceUnansweredError`` when no UI answers."""
        with self._lock:
            if not (self._attached and self._writer.alive):
                console.info('flush request got no answer: no UI')
                raise ChoiceUnansweredError
            qid = next(self._ids)
            request = _Open(None, 0)
            self._open[qid] = request
            self._writer.send(FlushRequest(id=qid))
        request.event.wait()
        if not request.answered:
            raise ChoiceUnansweredError
        return cast(tuple[FlushEdit, ...], request.value)

    def flushed(self, qid: int, edits: Sequence[FlushEdit]) -> None:
        """The UI's ``Flushed`` for request ``qid``; for anything but an open flush request it counts as no answer."""
        with self._lock:
            request = self._open.pop(qid, None)
        if request is None:
            console.info('flushed %d ignored: no such request is open', qid)
            return
        if request.kind is None:
            request.value = tuple(edits)
            request.answered = True
        else:
            console.info('flushed %d answers question %s: counted as no answer', qid, request.kind)
            request.value = _no_answer_value(request)
        request.event.set()

    @staticmethod
    def _no_answer(kind: QuestionKind, *, unanswered: bool) -> AnswerValue:
        if unanswered:
            raise ChoiceUnansweredError
        return NO_ANSWER[kind]

    def answer(self, qid: int, value: object) -> None:
        """The UI's answer to question ``qid``; one that is not open is ignored, a value of the wrong type is No."""
        with self._lock:
            question = self._open.pop(qid, None)
        if question is None:
            console.info('answer to question %d ignored: it is not open', qid)
            return
        if _fits(question, value):
            question.value = value
            question.answered = True
        else:
            console.info('answer %r does not fit question %d (%s): counted as no answer', value, qid, question.kind)
            question.value = _no_answer_value(question)
        question.event.set()


class BridgeDialogs:
    """``ui_ports.SaveDialogs`` and ``OkCancelDialogs`` over ``Questions``, plus Connect's device picker."""

    def __init__(self, questions: Questions) -> None:
        self._questions = questions

    def _ask_bool(self, kind: QuestionKind, title: str | None, message: str | None, buttons: Buttons | None) -> bool:
        return self._questions.ask(kind, title, message, buttons=buttons) is True

    def askyesno(self, title: str | None = None, message: str | None = None, *, buttons: Buttons | None = None) -> bool:
        """A choice where No is an answer too (the 2020 model): no answer raises ``ChoiceUnansweredError``."""
        return self._questions.ask(QuestionKind.ASKYESNO, title, message, unanswered=True, buttons=buttons) is True

    def askokcancel(
        self, title: str | None = None, message: str | None = None, *, buttons: Buttons | None = None
    ) -> bool:
        return self._ask_bool(QuestionKind.ASKOKCANCEL, title, message, buttons)

    def askyesno_or_no(self, title: str, message: str) -> bool:
        """An ``askyesno`` whose missing answer is No: Export's last question, with nothing left to cancel."""
        return self._ask_bool(QuestionKind.ASKYESNO, title, message, None)

    def askyesno_warning(self, title: str, message: str, *, buttons: Buttons | None = None) -> bool:
        """No answer is No, except for ``CHOICE_WARNINGS``, where it raises ``ChoiceUnansweredError`` (D17)."""
        unanswered = title in CHOICE_WARNINGS
        answer = self._questions.ask(
            QuestionKind.ASKYESNO_WARNING, title, message, unanswered=unanswered, buttons=buttons
        )
        return answer is True

    def showinfo(self, title: str | None = None, message: str | None = None) -> None:
        self._questions.ask(QuestionKind.SHOWINFO, title, message)

    def showerror(self, title: str | None = None, message: str | None = None) -> None:
        self._questions.ask(QuestionKind.SHOWERROR, title, message)

    def showwarning(
        self, title: str | None = None, message: str | None = None, *, buttons: Buttons | None = None
    ) -> None:
        """For ``CHOICE_WARNINGS`` (the skipped-items notice) no answer raises ``ChoiceUnansweredError`` (D17)."""
        unanswered = title in CHOICE_WARNINGS
        self._questions.ask(QuestionKind.SHOWWARNING, title, message, unanswered=unanswered, buttons=buttons)

    def ask_save_preview(
        self, changes: save_changes.SaveChanges, target: str, pad_changed: Sequence[str] | None = None
    ) -> bool:
        """Save's preview of what it changes on ``target`` ('duckyPad' or 'folder'); True writes (F21).

        ``pad_changed``: at Deploy (F8), the profiles changed on the duckyPad since the last Deploy; the
        preview then says Deploy (``save_changes.DEPLOY_PREVIEW_TITLE``). None for a Save.
        """
        verb = 'Save' if pad_changed is None else 'Deploy'
        preview = SavePreview(
            added=changes.added,
            changed=changes.changed,
            removed=changes.removed,
            other=changes.other,
            pad_changed=tuple(pad_changed or ()),
        )
        answer = self._questions.ask(
            QuestionKind.SAVE_PREVIEW,
            save_changes.PREVIEW_TITLE if pad_changed is None else save_changes.DEPLOY_PREVIEW_TITLE,
            save_changes.preview_text(target, verb),
            extras=_Extras(preview=preview),
            buttons=save_changes.preview_buttons(changes, verb),
        )
        return answer is True

    def askdirectory(self, title: str | None = None) -> str:
        path = self._questions.ask(QuestionKind.ASKDIRECTORY, title)
        return path if isinstance(path, str) else ''

    def askopenfilename(self, title: str) -> str:
        path = self._questions.ask(QuestionKind.ASKOPENFILENAME, title)
        return path if isinstance(path, str) else ''

    def flush(self) -> tuple[FlushEdit, ...]:
        """The UI's pending text edits (``Questions.flush``); ``ChoiceUnansweredError`` when no UI answers."""
        return self._questions.flush()

    @property
    def attached(self) -> bool:
        return self._questions.attached

    def pick_device(self, rows: Sequence[str], devices: Sequence[DeviceChoice] = ()) -> int:
        """Connect's ``pick``: the chosen row, -1 for Cancel.

        ``devices`` are the same rows as columns, for a picker that shows Model, Serial and Firmware.
        """
        picker = _Extras(tuple(rows), tuple(devices))
        picked = self._questions.ask(QuestionKind.PICK_DEVICE, 'Select a duckyPad', extras=picker)
        return picked if isinstance(picked, int) and not isinstance(picked, bool) else -1

    def ask_connect_diff(self, title: str, message: str, answers: Sequence[str], diff: ConnectDiff) -> int:
        """Connect's case D question (F8): the index of the chosen answer, -1 for Cancel or no answer."""
        extras = _Extras(choices=tuple(answers), diff=diff)
        picked = self._questions.ask(QuestionKind.CONNECT_DIFF, title, message, extras=extras)
        return picked if isinstance(picked, int) and not isinstance(picked, bool) else -1

    def askchoice(self, title: str, message: str, choices: Sequence[str]) -> int:
        """A choice with Cancel first (-1): no choice is the default, and no answer is -1."""
        picked = self._questions.ask(QuestionKind.ASKCHOICE, title, message, extras=_Extras(choices=tuple(choices)))
        return picked if isinstance(picked, int) and not isinstance(picked, bool) else -1

    def pick_row(self, title: str, rows: Sequence[str]) -> int:
        """A picker of text rows (``pick_device`` with no columns): the chosen row, -1 for Cancel."""
        picked = self._questions.ask(QuestionKind.PICK_DEVICE, title, extras=_Extras(tuple(rows)))
        return picked if isinstance(picked, int) and not isinstance(picked, bool) else -1


class CoreStatus:
    """``ui_ports.StatusLine`` as ``Status`` messages; keeps the text for ``get``. ``progress`` sends ``Progress``,
    ``save_feedback`` Save's ``SaveStep`` and ``SaveResult`` (F18 R9)."""

    def __init__(self, writer: LineWriter) -> None:
        self._writer = writer
        self._text = ''

    def set(self, text: str, /) -> None:
        self._text = text
        self._writer.send(Status(text=text))

    def get(self) -> str:
        return self._text

    def progress(self, text: str) -> None:
        """A ``ProgressCallback`` (the SD dump, the sync, the drive wait)."""
        self._writer.send(Progress(text=text))

    def save_feedback(self, message: SaveStep | SaveResult) -> None:
        self._writer.send(message)
