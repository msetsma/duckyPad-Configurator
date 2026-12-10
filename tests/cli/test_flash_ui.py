"""F17: ``flash.flash`` with a ``FlashUi``, as the new app's core runs it: questions asked, steps shown, a last confirm.

The CLI runs ``flash`` without one (its questions are answered from ``--yes``; ``test_flash.py``); its console
lines are pinned here too.
"""

import logging
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from cli.firmware_files import pro_image, pro_name
from cli.flash_fakes import FakeFlashPad, official
from cli.push_fakes import pad_info
from dpconfig.domain.device_model import DP_MODEL_OG_DUCKYPAD
from dpconfig.service_layer.flash import CONFIRM_TITLE, FlashError, FlashRequest, FlashUi, HeldByCaller, flash
from dpconfig.service_layer.ui_ports import DeviceInfo


@dataclass(frozen=True)
class Asker:
    """Answers each question from ``answers`` by title (Yes when not listed) and records the titles and steps."""

    answers: dict[str, bool] = field(default_factory=dict)
    asked: list[str] = field(default_factory=list)
    shown: list[str] = field(default_factory=list)

    def ask(self, title: str, message: str) -> bool:
        del message
        self.asked.append(title)
        return self.answers.get(title, True)

    def ui(self, *, confirm: bool = True, question: tuple[str, str] | None = None) -> FlashUi:
        def write_question(info: DeviceInfo) -> tuple[str, str] | None:
            self.shown.append(f'write_question:{info["serial"]}')
            return question

        return FlashUi(
            ask=self.ask,
            progress=self.shown.append,
            write_question=write_question,
            confirm_write=confirm,
            refused_hint='',
            not_found='none here',
            many_hint='!',
        )


def _steps(asker: Asker) -> list[str]:
    return [line for line in asker.shown if not line.startswith('write_question:')]


def test_the_app_confirms_last_then_writes_and_shows_every_step(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path)
    asker = Asker()

    outcome = flash(FlashRequest(latest=True), pad.adapters(), asker.ui())

    assert outcome.ok, outcome
    assert asker.asked == [CONFIRM_TITLE]
    assert _steps(asker) == list(outcome.steps)
    assert outcome.pad_changed
    assert any('Firmware Found' in step for step in asker.shown)
    assert pad.writes()[0] == 'open_card:AB12'


def test_no_to_the_confirm_writes_nothing(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path)
    asker = Asker({CONFIRM_TITLE: False})

    outcome = flash(FlashRequest(latest=True), pad.adapters(), asker.ui())

    assert not outcome.ok
    assert outcome.refused == (CONFIRM_TITLE,)
    assert outcome.status == f'refused: {CONFIRM_TITLE}'
    assert not outcome.pad_changed
    assert pad.writes() == []
    assert pad.calls[-1] == 'unlock'


def test_the_write_question_comes_before_the_confirm_and_no_writes_nothing(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path)
    asker = Asker({'Unsaved changes': False})

    outcome = flash(FlashRequest(latest=True), pad.adapters(), asker.ui(question=('Unsaved changes', 'Go on?')))

    assert asker.asked == ['Unsaved changes']
    assert 'write_question:AB12' in asker.shown
    assert outcome.status == 'refused: Unsaved changes'
    assert not outcome.pad_changed
    assert pad.writes() == []


def test_a_write_question_answered_yes_goes_on_to_the_confirm(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path)
    asker = Asker()
    assert flash(FlashRequest(latest=True), pad.adapters(), asker.ui(question=('Unsaved changes', 'Go on?'))).ok
    assert asker.asked == ['Unsaved changes', CONFIRM_TITLE]


def test_a_failure_before_the_copy_leaves_the_pad_unchanged(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path)
    (pad.card / 'DPP_FW_3.3.0_deadbeef.bin').write_bytes(b'old')  # the card check stops it after open_card

    outcome = flash(FlashRequest(latest=True), pad.adapters(), Asker().ui())

    assert not outcome.ok
    assert 'open_card:AB12' in pad.writes()
    assert not [call for call in pad.writes() if call.startswith('copy')]
    assert not outcome.pad_changed


@pytest.mark.parametrize('pad_args', [{'copy_error': OSError(28, 'full')}, {'comes_back': False}])
def test_a_failure_after_the_copy_started_has_changed_the_pad(tmp_path: Path, pad_args: dict[str, Any]) -> None:
    outcome = flash(FlashRequest(latest=True), FakeFlashPad(tmp_path, **pad_args).adapters(), Asker().ui())
    assert not outcome.ok
    assert outcome.pad_changed


def test_a_card_in_a_reader_or_a_dry_run_changes_no_pad(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path)
    assert not flash(FlashRequest(latest=True, to_card=str(pad.card)), pad.adapters(), Asker().ui()).pad_changed
    assert not flash(FlashRequest(latest=True, dry_run=True), pad.adapters(), Asker().ui()).pad_changed


def test_a_guarding_question_comes_before_the_confirm_and_no_stops_there(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path, release=official(version='3.3.5'))  # the pad runs 3.3.5
    asker = Asker({'Same firmware': False})

    outcome = flash(FlashRequest(latest=True), pad.adapters(), asker.ui())

    assert asker.asked == ['Same firmware']
    assert outcome.refused == ('Same firmware',)
    assert outcome.status == 'refused: Same firmware'  # the app's hint is empty: no --yes
    assert pad.writes() == []


def test_a_local_file_asks_its_question_then_the_confirm(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path)
    data = pro_image(8192)
    path = pad.local_file(pro_name('3.3.6', data), data)
    asker = Asker()

    assert flash(FlashRequest(file=path), pad.adapters(), asker.ui()).ok
    assert asker.asked == ['Local firmware file', CONFIRM_TITLE]


def test_the_ui_answers_override_yes(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path)
    asker = Asker({CONFIRM_TITLE: False})
    assert not flash(FlashRequest(latest=True, yes=True), pad.adapters(), asker.ui()).ok
    assert pad.writes() == []


def test_without_confirm_write_no_last_question(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path)
    asker = Asker()
    assert flash(FlashRequest(latest=True), pad.adapters(), asker.ui(confirm=False)).ok
    assert asker.asked == []


def test_a_dry_run_never_confirms(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path)
    asker = Asker()
    assert flash(FlashRequest(latest=True, dry_run=True), pad.adapters(), asker.ui()).ok
    assert asker.asked == []


def test_the_ui_words_the_refusals_that_name_no_pad_or_more_than_one(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path, scan_result=[pad_info(serial='AB12'), pad_info(serial='CD34')])
    with pytest.raises(FlashError, match=r'AB12 .*, CD34 .*!$'):
        flash(FlashRequest(latest=True), pad.adapters(), Asker().ui())
    with pytest.raises(FlashError, match=r'^none here$'):
        flash(FlashRequest(latest=True, serial='EF56'), pad.adapters(), Asker().ui())


def test_the_cli_refusals_that_name_no_pad_or_more_than_one_keep_their_text(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path, scan_result=[pad_info(serial='AB12'), pad_info(serial='CD34')])
    with pytest.raises(
        FlashError, match=r'^more than one duckyPad matches: AB12 .*, CD34 .*\. Pick one with --serial$'
    ):
        flash(FlashRequest(latest=True), pad.adapters())
    with pytest.raises(FlashError, match=r'^no duckyPad found \(check --model and --serial\)$'):
        flash(FlashRequest(latest=True, serial='EF56'), pad.adapters())


class _Lines(logging.Handler):
    """The console logger's messages, in order."""

    def __init__(self) -> None:
        super().__init__()
        self.lines: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.lines.append(record.getMessage())


@pytest.fixture
def console_lines() -> Iterator[list[str]]:
    handler = _Lines()
    logger = logging.getLogger('duckypad.console')
    logger.addHandler(handler)
    try:
        yield handler.lines
    finally:
        logger.removeHandler(handler)


@pytest.mark.parametrize(
    ('yes', 'answer'), [(True, '  --yes: answered Yes'), (False, '  refused: run again with --yes to accept')]
)
def test_the_cli_logs_each_question_as_push_does(
    tmp_path: Path, console_lines: list[str], yes: bool, answer: str
) -> None:
    pad = FakeFlashPad(tmp_path, release=official(version='3.3.4'))  # the pad runs 3.3.5

    flash(FlashRequest(latest=True, yes=yes), pad.adapters())

    at = console_lines.index('Older firmware: The duckyPad runs 3.3.5; the file is 3.3.4. Flash it anyway?')
    assert console_lines[at + 1] == answer


def test_a_2020_gets_its_manual_steps_and_no_confirm(tmp_path: Path) -> None:
    pad = FakeFlashPad(
        tmp_path,
        scan_result=[pad_info(DP_MODEL_OG_DUCKYPAD, fw='3.0.0')],
        release=official(DP_MODEL_OG_DUCKYPAD, '3.0.4'),
    )
    asker = Asker()

    outcome = flash(FlashRequest(latest=True), pad.adapters(), asker.ui())

    assert not outcome.ok
    assert asker.asked == []
    assert len(outcome.manual) == 4
    assert 'DFU button' in outcome.manual[0]
    assert 'duckypad_v3.0.4.dfu' in outcome.manual[1]
    assert pad.writes() == []


def test_a_pro_outcome_has_no_manual_steps(tmp_path: Path) -> None:
    assert flash(FlashRequest(latest=True), FakeFlashPad(tmp_path).adapters(), Asker().ui()).manual == ()


def test_held_by_caller_is_always_held_and_never_released() -> None:
    lock = HeldByCaller()
    assert lock.try_acquire()
    lock.release()
    assert lock.try_acquire()
