"""F17: ``flash.flash`` with a ``FlashUi``, as the new app's core runs it: questions asked, steps shown, a last confirm.

The CLI runs ``flash`` without one (its questions are answered from ``--yes``; ``test_flash.py``).
"""

from dataclasses import dataclass, field
from pathlib import Path

import pytest

from cli.firmware_files import pro_image, pro_name
from cli.flash_fakes import FakeFlashPad, official
from cli.push_fakes import pad_info
from dpconfig.domain.device_model import DP_MODEL_OG_DUCKYPAD
from dpconfig.service_layer.flash import CONFIRM_TITLE, FlashError, FlashRequest, FlashUi, HeldByCaller, flash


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

    def ui(self, *, confirm: bool = True) -> FlashUi:
        return FlashUi(ask=self.ask, progress=self.shown.append, confirm_write=confirm, refused_hint='', pick_hint='!')


def test_the_app_confirms_last_then_writes_and_shows_every_step(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path)
    asker = Asker()

    outcome = flash(FlashRequest(latest=True), pad.adapters(), asker.ui())

    assert outcome.ok, outcome
    assert asker.asked == [CONFIRM_TITLE]
    assert asker.shown == list(outcome.steps)
    assert any('Firmware Found' in step for step in asker.shown)
    assert pad.writes()[0] == 'open_card:AB12'


def test_no_to_the_confirm_writes_nothing(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path)
    asker = Asker({CONFIRM_TITLE: False})

    outcome = flash(FlashRequest(latest=True), pad.adapters(), asker.ui())

    assert not outcome.ok
    assert outcome.refused == (CONFIRM_TITLE,)
    assert outcome.status == f'refused: {CONFIRM_TITLE}'
    assert pad.writes() == []
    assert pad.calls[-1] == 'unlock'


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


def test_the_pick_hint_ends_a_refusal_that_names_no_pad(tmp_path: Path) -> None:
    pad = FakeFlashPad(tmp_path, scan_result=[pad_info(serial='AB12'), pad_info(serial='CD34')])
    with pytest.raises(FlashError, match=r'AB12 .*, CD34 .*!$'):
        flash(FlashRequest(latest=True), pad.adapters(), Asker().ui())
    with pytest.raises(FlashError, match=r'^no duckyPad found!$'):
        flash(FlashRequest(latest=True, serial='EF56'), pad.adapters(), Asker().ui())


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
