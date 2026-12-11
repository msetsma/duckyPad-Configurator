"""F2 phase 3: the dialog bridge (``core_process.bridge``) and the messages it uses, driven by a fake peer."""

import enum
import io
import json
import threading
import time
import typing
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from pydantic import BaseModel

from core_process.core_support import TIMEOUT_S, Peer
from dpconfig.entrypoints.core_process import protocol
from dpconfig.entrypoints.core_process.bridge import BridgeDialogs, Questions
from dpconfig.entrypoints.core_process.core import Core, new_app_state
from dpconfig.entrypoints.core_process.protocol import NO_ANSWER, OpenFolder, QuestionKind
from dpconfig.entrypoints.core_process.transport import LineWriter
from dpconfig.service_layer import load_notice, stale_key_files
from dpconfig.service_layer.ui_ports import Buttons, ChoiceUnansweredError


@pytest.fixture
def make_peer() -> Iterator[Callable[..., Peer]]:
    peers: list[Peer] = []

    def make(**kwargs: Any) -> Peer:
        peers.append(Peer(**kwargs))
        return peers[-1]

    yield make
    for peer in peers:
        peer.release.set()
        peer.close()


class _Asker:
    """Runs one bridge call on its own thread, as the flow thread would, and keeps what it returned or raised."""

    def __init__(self, call: Callable[[], object]) -> None:
        self.result: list[object] = []

        def run() -> None:
            try:
                self.result.append(call())
            except ChoiceUnansweredError as e:
                self.result.append(e)

        self._thread = threading.Thread(target=run, daemon=True)
        self._thread.start()

    def get(self) -> object:
        self._thread.join(TIMEOUT_S)
        assert not self._thread.is_alive(), 'the question was never answered'
        return self.result[0]


def _attached(peer: Peer) -> BridgeDialogs:
    peer.hello()
    return BridgeDialogs(peer.core.questions)


def _question(peer: Peer) -> dict[str, Any]:
    message = peer.recv()
    assert message['type'] == 'question', message
    return message


ASKS: list[tuple[str, Callable[[BridgeDialogs], object], QuestionKind, object]] = [
    ('askyesno', lambda d: d.askyesno('T', 'M'), QuestionKind.ASKYESNO, True),
    ('askokcancel', lambda d: d.askokcancel('T', 'M'), QuestionKind.ASKOKCANCEL, True),
    ('askyesno_warning', lambda d: d.askyesno_warning('T', 'M'), QuestionKind.ASKYESNO_WARNING, True),
    ('showinfo', lambda d: d.showinfo('T', 'M'), QuestionKind.SHOWINFO, None),
    ('showerror', lambda d: d.showerror('T', 'M'), QuestionKind.SHOWERROR, None),
    ('showwarning', lambda d: d.showwarning('T', 'M'), QuestionKind.SHOWWARNING, None),
    ('askdirectory', lambda d: d.askdirectory(), QuestionKind.ASKDIRECTORY, '/some/dir'),
    ('askopenfilename', lambda d: d.askopenfilename('T'), QuestionKind.ASKOPENFILENAME, '/a.zip'),
    ('pick_device', lambda d: d.pick_device(['a', 'b']), QuestionKind.PICK_DEVICE, 1),
]


@pytest.mark.parametrize(('ask', 'kind', 'value'), [a[1:] for a in ASKS], ids=[a[0] for a in ASKS])
def test_each_dialog_is_a_question_and_returns_its_answer(
    make_peer: Callable[..., Peer], ask: Callable[[BridgeDialogs], object], kind: QuestionKind, value: object
) -> None:
    peer = make_peer()
    dialogs = _attached(peer)
    asker = _Asker(lambda: ask(dialogs))
    question = _question(peer)
    assert question['kind'] == kind
    peer.answer(question['id'], value)
    assert asker.get() == value


def test_a_question_carries_the_labels_of_its_buttons(make_peer: Callable[..., Peer]) -> None:
    """F18 R7: the flow's button labels go to the page; a question without them sends null."""
    peer = make_peer()
    dialogs = _attached(peer)
    labelled = _Asker(
        lambda: dialogs.askyesno_warning('T', 'M', buttons=Buttons('Delete 2 profiles', 'Cancel save', danger=True))
    )
    question = _question(peer)
    assert question['buttons'] == {'yes': 'Delete 2 profiles', 'no': 'Cancel save', 'danger': True}
    peer.answer(question['id'], True)
    assert labelled.get() is True
    plain = _Asker(lambda: dialogs.showinfo('T', 'M'))
    question = _question(peer)
    assert question['buttons'] is None
    peer.answer(question['id'], None)
    assert plain.get() is None


WRONG = {
    QuestionKind.ASKYESNO: 1,
    QuestionKind.ASKOKCANCEL: 'yes',
    QuestionKind.ASKYESNO_WARNING: None,
    QuestionKind.SHOWINFO: True,
    QuestionKind.SHOWERROR: '',
    QuestionKind.SHOWWARNING: 0,
    QuestionKind.ASKDIRECTORY: True,
    QuestionKind.ASKOPENFILENAME: None,
    QuestionKind.PICK_DEVICE: 2,  # past the last of two rows
}


@pytest.mark.parametrize(('ask', 'kind'), [a[1:3] for a in ASKS], ids=[a[0] for a in ASKS])
def test_an_answer_of_the_wrong_type_counts_as_no(
    make_peer: Callable[..., Peer], ask: Callable[[BridgeDialogs], object], kind: QuestionKind
) -> None:
    peer = make_peer()
    dialogs = _attached(peer)
    asker = _Asker(lambda: ask(dialogs))
    peer.answer(_question(peer)['id'], WRONG[kind])
    if kind is QuestionKind.ASKYESNO:  # a choice: no fitting answer cancels
        assert isinstance(asker.get(), ChoiceUnansweredError)
    else:
        assert asker.get() == NO_ANSWER[kind]


# D17: the warnings whose No or OK goes on writing: (the call, an answer that fits, one that does not).
CHOICE_ASKS: dict[str, tuple[Callable[[BridgeDialogs], object], object, object]] = {
    'stale_key_files': (lambda d: d.askyesno_warning(stale_key_files.STALE_TITLE, 'M'), False, None),
    'skipped_notice': (lambda d: d.showwarning(load_notice.NOTICE_TITLE, 'M'), None, 0),
}


@pytest.mark.parametrize('name', CHOICE_ASKS)
def test_a_choice_warning_goes_on_with_its_answer_and_cancels_with_a_wrong_one(
    make_peer: Callable[..., Peer], name: str
) -> None:
    ask, fits, wrong = CHOICE_ASKS[name]
    peer = make_peer()
    dialogs = _attached(peer)
    asker = _Asker(lambda: ask(dialogs))
    peer.answer(_question(peer)['id'], fits)
    assert asker.get() is fits
    asker = _Asker(lambda: ask(dialogs))
    peer.answer(_question(peer)['id'], wrong)
    assert isinstance(asker.get(), ChoiceUnansweredError)


def test_pick_device_sends_its_rows_and_cancel_is_minus_one(make_peer: Callable[..., Peer]) -> None:
    peer = make_peer()
    dialogs = _attached(peer)
    asker = _Asker(lambda: dialogs.pick_device(['row 0', 'row 1']))
    question = _question(peer)
    assert (question['title'], question['message'], question['choices']) == (
        'Select a duckyPad',
        None,
        ['row 0', 'row 1'],
    )
    peer.answer(question['id'], -1)
    assert asker.get() == -1


def test_an_answer_to_a_question_that_is_not_open_is_ignored(make_peer: Callable[..., Peer]) -> None:
    peer = make_peer()
    dialogs = _attached(peer)
    asker = _Asker(lambda: dialogs.askyesno('T', 'M'))
    question = _question(peer)
    peer.answer(question['id'] + 1, True)
    peer.answer(question['id'], False)
    peer.answer(question['id'], True)  # answered already
    assert asker.get() is False


def test_without_a_hello_every_question_is_no_at_once(make_peer: Callable[..., Peer]) -> None:
    peer = make_peer()
    dialogs = BridgeDialogs(peer.core.questions)
    assert (dialogs.askokcancel('T', 'M'), dialogs.askdirectory(), dialogs.pick_device(['a'])) == (False, '', -1)
    with pytest.raises(ChoiceUnansweredError):
        dialogs.askyesno('T', 'M')
    assert peer.drain() == []


@pytest.mark.parametrize('how', ['end_of_input', 'failed_write', 'new_hello', 'refused_hello'])
def test_a_ui_that_is_gone_answers_the_open_question_no(make_peer: Callable[..., Peer], how: str) -> None:
    peer = make_peer()
    dialogs = _attached(peer)
    asker = _Asker(lambda: dialogs.askyesno_warning('Delete?', 'M'))
    _question(peer)
    match how:
        case 'end_of_input':
            peer.close()
        case 'failed_write':
            peer.break_stdout()
            assert _Asker(lambda: peer.core.questions.ask(QuestionKind.SHOWINFO, 'fails')).get() is None
        case 'new_hello':
            peer.send({'type': 'hello', 'protocol': protocol.PROTOCOL})
        case 'refused_hello':
            peer.send({'type': 'hello', 'protocol': protocol.PROTOCOL + 1})
    assert asker.get() is False


def test_after_a_failed_write_every_question_is_no_at_once(make_peer: Callable[..., Peer]) -> None:
    peer = make_peer()
    dialogs = _attached(peer)
    peer.break_stdout()
    assert _Asker(lambda: dialogs.askyesno_warning('T', 'M')).get() is False
    assert isinstance(_Asker(lambda: dialogs.askyesno('T', 'M')).get(), ChoiceUnansweredError)
    stale = _Asker(lambda: dialogs.askyesno_warning(stale_key_files.STALE_TITLE, 'M')).get()
    assert isinstance(stale, ChoiceUnansweredError)  # D17: its No goes on writing
    notice = _Asker(lambda: dialogs.showwarning(load_notice.NOTICE_TITLE, 'M')).get()
    assert isinstance(notice, ChoiceUnansweredError)  # D17: its OK goes on writing
    peer.send({'type': 'hello', 'protocol': protocol.PROTOCOL})  # a hello cannot revive a dead stdout
    assert _Asker(lambda: dialogs.askokcancel('T', 'M')).get() is False


def test_a_new_page_gets_the_next_question(make_peer: Callable[..., Peer]) -> None:
    """A reload answers the old page's question No; the question after it goes to the new page."""
    peer = make_peer()
    dialogs = _attached(peer)

    def two() -> tuple[bool, bool]:
        return dialogs.askyesno_warning('first', 'M'), dialogs.askyesno_warning('second', 'M')

    asker = _Asker(two)
    _question(peer)
    peer.send({'type': 'hello', 'protocol': protocol.PROTOCOL})
    second = peer.recv_until_type('question')
    assert second['title'] == 'second'
    peer.answer(second['id'], True)
    assert asker.get() == (False, True)


def test_a_reset_answers_each_kind_with_its_no() -> None:
    """``Questions`` alone: a reset that detaches answers every open question with its kind's ``NO_ANSWER``."""
    sent = io.BytesIO()
    questions = Questions(LineWriter(sent))
    questions.reset(attached=True, reason='test')
    askers = [_Asker(lambda kind=kind: questions.ask(kind)) for kind in QuestionKind]
    deadline = time.monotonic() + TIMEOUT_S
    while sent.getvalue().count(b'\n') < len(QuestionKind) and time.monotonic() < deadline:
        time.sleep(0.01)
    questions.reset(attached=False, reason='test')
    assert [asker.get() for asker in askers] == [NO_ANSWER[kind] for kind in QuestionKind]


# --- the protocol's parsing of incoming lines -----------------------------------------------------


def test_a_path_with_lone_surrogates_reaches_the_command_unchanged(make_peer: Callable[..., Peer]) -> None:
    r"""A non-UTF-8 Linux file name goes out as ``\udcxx`` (``LineWriter``) and must come back as the same str."""
    seen: list[str | None] = []
    peer = make_peer(handlers={OpenFolder: lambda command: seen.append(command.path)})
    peer.hello()
    path = '/media/\udcff\udcfeprofiles/é'
    line = json.dumps({'type': 'cmd', 'id': 1, 'command': {'name': 'open_folder', 'path': path}}, ensure_ascii=True)
    assert '\\udcff' in line
    peer.send_line(line.encode('ascii'))
    assert peer.recv_until_reply(1)[-1]['ok'] is True
    assert seen == [path]


def test_an_answer_with_lone_surrogates_is_a_path() -> None:
    message = protocol.parse_client_message(b'{"type":"answer","id":3,"value":"/x/\\udcff"}')
    assert message == protocol.Answer(id=3, value='/x/\udcff')


@pytest.mark.parametrize(
    'line',
    [
        b'{"type":"cmd","id":true,"command":{"name":"get_state"}}',
        b'{"type":"cmd","id":"1","command":{"name":"get_state"}}',
        b'{"type":"cmd","id":1,"command":{"name":"open_folder","path":1}}',
        b'{"type":"cmd","id":1,"command":{"name":"save","extra":1}}',
        b'{"type":"answer","id":1}',
        b'{"type":"answer","id":1.0,"value":true}',
        b'{"type":"hello","protocol":"1"}',
        b'\xff\xfe',
        b'\xef\xbb\xbf{"type":"hello","protocol":1}',
        '{"type":"hello","protocol":1}'.encode('utf-16'),
        b'not json',
    ],
)
def test_strict_parsing_still_rejects_coerced_and_unknown_values(line: bytes) -> None:
    with pytest.raises(ValueError, match=r'\w'):  # pydantic, JSON and UTF-8 errors are all ValueError
        protocol.parse_client_message(line)


def _union_members(union: object) -> Iterator[type[BaseModel]]:
    """The record classes of a (nested, annotated) union."""
    for arg in typing.get_args(union):
        if isinstance(arg, type) and issubclass(arg, BaseModel):
            yield arg
        else:
            yield from _union_members(arg)


def _client_records() -> list[type[BaseModel]]:
    return [*_union_members(protocol.ClientMessage), *_union_members(protocol.Command)]


def _leaf_types(annotation: object) -> Iterator[object]:
    yield annotation
    for arg in typing.get_args(annotation):
        yield from _leaf_types(arg)


def test_records_the_ui_sends_have_no_enum_and_no_tuple_fields() -> None:
    """Strict Python mode (the parse after ``json.loads``) takes neither from JSON: use ``Literal`` and ``list``."""
    records = _client_records()
    assert {r.__name__ for r in records} >= {'Hello', 'CommandMessage', 'Answer', 'GetState', 'OpenFolder', 'Save'}
    for record in records:
        if record is protocol.CommandMessage:
            continue  # its ``command`` is the union checked here member by member
        for name, info in record.model_fields.items():
            for leaf in _leaf_types(info.annotation):
                origin = typing.get_origin(leaf) or leaf
                assert origin is not tuple, f'{record.__name__}.{name}'
                assert not (isinstance(leaf, type) and issubclass(leaf, enum.Enum)), f'{record.__name__}.{name}'


class _PausedWriter(LineWriter):
    """Holds the flow thread inside the write of each ``Question`` until the test lets it go."""

    def __init__(self, stream: io.BytesIO) -> None:
        super().__init__(stream)
        self.writing = threading.Event()
        self.go = threading.Event()

    def send(self, message: protocol.Record) -> None:
        if isinstance(message, protocol.Question):
            self.writing.set()
            assert self.go.wait(TIMEOUT_S)
        super().send(message)


def test_a_hello_during_the_write_of_a_question_comes_after_it() -> None:
    """The reviewer's race: a reload must never get a question already answered No, nor one before its HelloReply."""
    sent = io.BytesIO()
    writer = _PausedWriter(sent)
    core = Core(writer, new_app_state(), handlers={})
    core.handle_line(b'{"type":"hello","protocol":%d}' % protocol.PROTOCOL)
    asker = _Asker(lambda: core.questions.ask(QuestionKind.ASKYESNO_WARNING, 'old page'))
    assert writer.writing.wait(TIMEOUT_S)
    hello = threading.Thread(target=core.handle_line, args=(b'{"type":"hello","protocol":%d}' % protocol.PROTOCOL,))
    hello.start()
    hello.join(0.2)
    assert hello.is_alive(), 'the hello did not wait for the question being written'
    writer.go.set()
    hello.join(TIMEOUT_S)
    assert asker.get() is False
    types = [json.loads(line)['type'] for line in sent.getvalue().splitlines()]
    assert types == ['hello', 'state', 'question', 'hello', 'state']
