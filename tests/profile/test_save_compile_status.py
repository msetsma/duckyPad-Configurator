"""Save's status line around the compile: "Compiling..." before it, "Saving..." after it, "Save FAILED!" on an error."""

from pathlib import Path

from app_state_support import make_session
from profile_support import add_blank_key, key_at, make_setting
from save_fakes import GuiStub, make_save_run

from dpconfig.domain import duck_objs
from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.service_layer import save_flow


SCRIPTS = {0: 'USE_STDLIB\nMEMSET(0, 0, 4)\n', 3: 'STRING b\n', 5: 'USE_UH\ng = g + 1\n'}
HEADER = ['VAR g = 1']


def _profile(name: str = 'P') -> duck_objs.dp_profile:
    profile = duck_objs.dp_profile()
    profile.name = name
    for slot, script in SCRIPTS.items():
        add_blank_key(profile, slot)
        key_at(profile, slot).name = f'K{slot}'
        key_at(profile, slot).script = script
    return profile


def test_save_shows_compiling_then_saving(tmp_path: Path) -> None:
    gui = GuiStub()
    state = make_session(profiles=[_profile()], settings=make_setting(HEADER))
    run = make_save_run(tmp_path, gui, state)
    assert save_flow.save_everything(state, run.ports, str(tmp_path / 'out'), DuckyPadDevice()) is True
    assert gui.events[:2] == ['Compiling...', 'Saving...']


def test_a_failed_compile_does_not_leave_compiling_in_the_status(tmp_path: Path) -> None:
    profile = _profile()
    key_at(profile, 0).script = 'nope = 1\n'
    gui = GuiStub()
    state = make_session(profiles=[profile], settings=make_setting(HEADER))
    run = make_save_run(tmp_path, gui, state)
    assert save_flow.save_everything(state, run.ports, str(tmp_path / 'out'), DuckyPadDevice()) is False
    assert (len(gui.errors), gui.events) == (1, ['Compiling...', 'Save FAILED!'])
    assert not (tmp_path / 'out').exists()
