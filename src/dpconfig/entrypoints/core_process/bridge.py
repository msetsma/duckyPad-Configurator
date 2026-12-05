"""The dialog bridge of the core process (F2 phase 3): a flow's dialog is a question to the UI, and the flow waits.

``Questions.ask`` runs on the flow thread. It sends a ``protocol.Question`` and
blocks until the main thread hands in the UI's ``Answer`` (``Questions.answer``).
No UI answers No (rule 4 of docs/f2-new-ui/README.md): ``reset`` answers every
open question with ``protocol.NO_ANSWER`` and, while no UI is attached, every
later one at once. The core resets at end of file on stdin, at every ``hello``
(a new page detaches the old one), and at the first failed write to stdout.

``BridgeDialogs`` is the ``ui_ports`` dialog protocols (``Dialogs``,
``SaveDialogs``, ``OkCancelDialogs``) and Connect's device picker over
``Questions``, as ``tk_gui.TkDialogs`` is over ``messagebox`` and ``filedialog``.
A refusal (``askyesno_warning``, ``askokcancel``) without an answer is No. A
question whose No or OK goes on cannot take a missing answer for it (D17): a plain
``askyesno`` (No picks the duckyPad 2020) and the warnings in ``CHOICE_WARNINGS``
(Save's stale key file question, whose No keeps the old files and goes on writing,
and Save's skipped-items notice, whose OK goes on writing) raise
``ui_ports.ChoiceUnansweredError`` instead, so Connect or Open folder loads nothing
and Save cancels before any device write.
``CoreStatus`` is ``ui_ports.StatusLine`` over ``Status`` messages.
"""

import itertools
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import cast

from dpconfig.adapters.console_log import console
from dpconfig.entrypoints.core_process.protocol import NO_ANSWER, AnswerValue, Progress, Question, QuestionKind, Status
from dpconfig.entrypoints.core_process.transport import LineWriter
from dpconfig.service_layer import load_notice, stale_key_files
from dpconfig.service_layer.ui_ports import ChoiceUnansweredError


__all__ = ['CHOICE_WARNINGS', 'BridgeDialogs', 'CoreStatus', 'Questions']

_BOOL = frozenset({QuestionKind.ASKYESNO, QuestionKind.ASKOKCANCEL, QuestionKind.ASKYESNO_WARNING})
_SHOW = frozenset({QuestionKind.SHOWINFO, QuestionKind.SHOWERROR, QuestionKind.SHOWWARNING})
_PATH = frozenset({QuestionKind.ASKDIRECTORY, QuestionKind.ASKOPENFILENAME})
# The warning titles (``askyesno_warning``, ``showwarning``) whose No or OK goes on writing: no answer must
# cancel, never answer for the user (D17).
CHOICE_WARNINGS = frozenset({stale_key_files.STALE_TITLE, load_notice.NOTICE_TITLE})


@dataclass  # gate: mutable: the main thread sets value, then the event
class _Open:
    kind: QuestionKind
    choices: int
    event: threading.Event = field(default_factory=threading.Event)
    value: AnswerValue = None
    answered: bool = False


def _fits(question: _Open, value: object) -> bool:
    """Whether ``value`` answers ``question``: a bool, null, a path, or a row of its choices (-1 for Cancel)."""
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
            question.value = NO_ANSWER[question.kind]
            question.event.set()
        if open_now:
            console.info('%s: %d open question(s) answered No', reason, len(open_now))

    def ask(
        self,
        kind: QuestionKind,
        title: str | None = None,
        message: str | None = None,
        choices: Sequence[str] = (),
        *,
        unanswered: bool = False,
    ) -> AnswerValue:
        """Send the question and wait for its answer; ``NO_ANSWER[kind]`` when no UI answers it.

        ``unanswered``: no answer raises ``ChoiceUnansweredError`` instead, for a question whose No or OK
        goes on (D17).
        """
        with self._lock:
            if not (self._attached and self._writer.alive):
                console.info('question %s %r got no answer: no UI', kind, title)
                return self._no_answer(kind, unanswered=unanswered)
            qid = next(self._ids)
            question = _Open(kind, len(choices))
            self._open[qid] = question
            self._writer.send(Question(id=qid, kind=kind, title=title, message=message, choices=tuple(choices)))
        question.event.wait()  # a failed send has reset already, so this returns
        return question.value if question.answered else self._no_answer(kind, unanswered=unanswered)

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
            question.value = cast(AnswerValue, value)
            question.answered = True
        else:
            console.info('answer %r does not fit question %d (%s): counted as no answer', value, qid, question.kind)
            question.value = NO_ANSWER[question.kind]
        question.event.set()


class BridgeDialogs:
    """``ui_ports.SaveDialogs`` and ``OkCancelDialogs`` over ``Questions``, plus Connect's device picker."""

    def __init__(self, questions: Questions) -> None:
        self._questions = questions

    def _ask_bool(self, kind: QuestionKind, title: str | None, message: str | None) -> bool:
        return self._questions.ask(kind, title, message) is True

    def askyesno(self, title: str | None = None, message: str | None = None) -> bool:
        """A choice where No is an answer too (the 2020 model): no answer raises ``ChoiceUnansweredError``."""
        return self._questions.ask(QuestionKind.ASKYESNO, title, message, unanswered=True) is True

    def askokcancel(self, title: str | None = None, message: str | None = None) -> bool:
        return self._ask_bool(QuestionKind.ASKOKCANCEL, title, message)

    def askyesno_warning(self, title: str, message: str) -> bool:
        """No answer is No, except for ``CHOICE_WARNINGS``, where it raises ``ChoiceUnansweredError`` (D17)."""
        unanswered = title in CHOICE_WARNINGS
        return self._questions.ask(QuestionKind.ASKYESNO_WARNING, title, message, unanswered=unanswered) is True

    def showinfo(self, title: str | None = None, message: str | None = None) -> None:
        self._questions.ask(QuestionKind.SHOWINFO, title, message)

    def showerror(self, title: str | None = None, message: str | None = None) -> None:
        self._questions.ask(QuestionKind.SHOWERROR, title, message)

    def showwarning(self, title: str | None = None, message: str | None = None) -> None:
        """For ``CHOICE_WARNINGS`` (the skipped-items notice) no answer raises ``ChoiceUnansweredError`` (D17)."""
        self._questions.ask(QuestionKind.SHOWWARNING, title, message, unanswered=title in CHOICE_WARNINGS)

    def askdirectory(self) -> str:
        path = self._questions.ask(QuestionKind.ASKDIRECTORY)
        return path if isinstance(path, str) else ''

    def askopenfilename(self, title: str) -> str:
        path = self._questions.ask(QuestionKind.ASKOPENFILENAME, title)
        return path if isinstance(path, str) else ''

    def pick_device(self, rows: Sequence[str]) -> int:
        """Connect's ``pick``: the chosen row, -1 for Cancel (Tk: ``ui_dialogs.pick_duckypad``)."""
        picked = self._questions.ask(QuestionKind.PICK_DEVICE, 'Select a duckyPad', None, rows)
        return picked if isinstance(picked, int) and not isinstance(picked, bool) else -1


class CoreStatus:
    """``ui_ports.StatusLine`` as ``Status`` messages; keeps the text for ``get``. ``progress`` sends ``Progress``."""

    def __init__(self, writer: LineWriter) -> None:
        self._writer = writer
        self._text = ''

    def set(self, text: str, /) -> None:
        self._text = text
        self._writer.send(Status(text=text))

    def get(self) -> str:
        return self._text

    def update(self) -> None:
        """Nothing: the core has no window to repaint."""

    def progress(self, text: str) -> None:
        """A ``ProgressCallback`` (the SD dump, the sync, the drive wait)."""
        self._writer.send(Progress(text=text))
