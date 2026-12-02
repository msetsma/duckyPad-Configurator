"""B69: Save asks before it leaves out keys a duckyPad 2020 has no slot for (``dropped_keys``, ``save_flow``).

``save_flow.save_click`` runs over the port fakes in ``save_fakes``; the
backup step only records, so nothing is written and nothing talks to a device.
"""

from dataclasses import dataclass, field
from pathlib import Path

import pytest
from app_state_support import make_app_state
from save_fakes import RecordingGui, make_save_run

import dropped_keys
import save_flow
from app_state import AppState
from device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD, DuckyPadDevice
from dropped_keys import DroppedKey
from duck_objs import dp_key, dp_profile
from save_flow import SaveSteps
from ui_ports import SavePorts


# Pro key numbers: 1 and 5 map to 2020 keys 1 and 4; 4 is column 4, 21 the first
# encoder turn, 30 a spare slot, 37 expansion module 1 channel 1, 68 the last slot.
KEPT = (1, 5)
DROPPED = (4, 21, 30, 37, 68)


def _key(number: int, name: str | None) -> dp_key:
    key = dp_key()
    key.index = number
    key.name = name
    return key


def _profile(name: str, numbers: tuple[int, ...]) -> dp_profile:
    profile = dp_profile()
    profile.name = name
    for number in numbers:
        profile.keylist[number - 1] = _key(number, f'k{number}')
    return profile


def _device(device_type: int, connection: str = 'usbmsc') -> DuckyPadDevice:
    device = DuckyPadDevice()
    device.device_type = device_type
    device.connection_type = getattr(device, connection)
    return device


# ---------------------------------------------------------------- dropped_keys


@pytest.mark.parametrize(
    ('number', 'label'),
    [
        (4, 'key 4 (column 4)'),
        (20, 'key 20 (column 4)'),
        (21, 'rotary encoder 1 turn right'),
        (22, 'rotary encoder 1 turn left'),
        (23, 'rotary encoder 1 push'),
        (24, 'rotary encoder 2 turn right'),
        (26, 'rotary encoder 2 push'),
        (27, 'spare slot 27'),
        (36, 'spare slot 36'),
        (37, 'expansion module 1 channel 1'),
        (44, 'expansion module 1 channel 8'),
        (45, 'expansion module 2 channel 1'),
        (68, 'expansion module 4 channel 8'),
    ],
)
def test_slot_label(number: int, label: str) -> None:
    assert dropped_keys.slot_label(number) == label


@pytest.mark.parametrize('device_type', [DP_MODEL_OG_DUCKYPAD, DuckyPadDevice().unknown])
def test_find_dropped_lists_the_slots_a_2020_save_leaves_out(device_type: int) -> None:
    profiles = [_profile('A', KEPT + DROPPED), _profile('B', KEPT)]
    profiles[0].keylist[3] = _key(4, None)
    found = dropped_keys.find_dropped(profiles, device_type)
    assert found == (
        DroppedKey('A', 4, ''),
        DroppedKey('A', 21, 'k21'),
        DroppedKey('A', 30, 'k30'),
        DroppedKey('A', 37, 'k37'),
        DroppedKey('A', 68, 'k68'),
    )


def test_find_dropped_is_empty_for_a_pro() -> None:
    assert dropped_keys.find_dropped([_profile('A', KEPT + DROPPED)], DP_MODEL_DUCKYPAD_PRO) == ()


def test_question_text_names_each_key_and_both_answers() -> None:
    text = dropped_keys.dropped_question_text([DroppedKey('A', 4, ''), DroppedKey('A', 21, 'Vol+')], 'folder')
    assert text == (
        'These keys are in slots a duckyPad 2020 does not have (the app hides them on a 2020), '
        'so Save leaves them out of the folder and out of the backup:\n'
        '- Profile A, key 4 (column 4)\n'
        '- Profile A, rotary encoder 1 turn right "Vol+"\n\n'
        'To keep them, export the profile first (Export keeps every slot), or save to a duckyPad Pro.\n\n'
        'Yes: save without them. They stay in the app until the next load.\n'
        'No: cancel Save. Nothing is written.'
    )


def test_question_text_folds_the_rest_into_a_count() -> None:
    dropped = [DroppedKey('A', 37 + n, '') for n in range(5)]
    lines = dropped_keys.dropped_question_text(dropped, limit=3).split('\n')
    assert lines[1:5] == [
        '- Profile A, expansion module 1 channel 1',
        '- Profile A, expansion module 1 channel 2',
        '- Profile A, expansion module 1 channel 3',
        '...and 2 more',
    ]


# ---------------------------------------------------------------- save_click


@dataclass(frozen=True)
class AskGui(RecordingGui):
    """Records the question; ``answer`` is the Yes/No reply."""

    answer: bool = False
    questions: list[tuple[str, str]] = field(default_factory=list)

    def askyesno_warning(self, title: str, message: str) -> bool:
        self.calls.append('ask')
        self.questions.append((title, message))
        return self.answer


def _save(tmp_path: Path, gui: AskGui, device: DuckyPadDevice, profiles: list[dp_profile]) -> None:
    def backup(state: AppState, ports: SavePorts, path: str, dp_obj: object) -> bool:
        del state, ports, path, dp_obj
        gui.calls.append('backup')
        return False  # stop right after the backup step: the rest of Save has its own tests

    state = make_app_state(device=device, profiles=profiles, root_path=str(tmp_path))
    steps = SaveSteps(save_everything=backup, backup_dir_name=lambda state, ports: 'b1')
    make_save_run(tmp_path, gui, state, steps=steps).save_click()


@pytest.mark.parametrize('connection', ['usbmsc', 'hidmsg', 'local_dir'])
def test_no_cancels_save_before_the_backup(tmp_path: Path, connection: str) -> None:
    gui = AskGui(answer=False)
    _save(tmp_path, gui, _device(DP_MODEL_OG_DUCKYPAD, connection), [_profile('A', (*KEPT, 4))])
    assert gui.calls == ['ask']
    title, text = gui.questions[0]
    target = 'folder' if connection == 'local_dir' else 'duckyPad'
    assert title == dropped_keys.DROPPED_TITLE
    assert text == dropped_keys.dropped_question_text([DroppedKey('A', 4, 'k4')], target)


def test_yes_goes_on_with_save(tmp_path: Path) -> None:
    gui = AskGui(answer=True)
    _save(tmp_path, gui, _device(DP_MODEL_OG_DUCKYPAD), [_profile('A', (*KEPT, 21))])
    assert gui.calls == ['ask', 'backup', 'error:Backup save failed']


@pytest.mark.parametrize(
    ('device_type', 'numbers'), [(DP_MODEL_DUCKYPAD_PRO, KEPT + DROPPED), (DP_MODEL_OG_DUCKYPAD, KEPT)]
)
def test_nothing_to_drop_asks_nothing(tmp_path: Path, device_type: int, numbers: tuple[int, ...]) -> None:
    gui = AskGui(answer=False)
    _save(tmp_path, gui, _device(device_type), [_profile('A', numbers)])
    assert gui.calls == ['backup', 'error:Backup save failed']


def test_save_flow_exports_the_check() -> None:
    assert 'confirm_dropped_keys' in save_flow.__all__
