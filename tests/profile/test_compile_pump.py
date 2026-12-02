"""Step 8.2: the compile calls back between keys, and Save and the export's temp save pump Tk there (B11)."""

from functools import partial
from pathlib import Path

import pytest
from app_state_support import make_session
from profile_support import add_blank_key, key_at, make_setting
from save_fakes import GuiStub, make_save_run

from dpconfig.domain import duck_objs
from dpconfig.domain.device_model import DuckyPadDevice
from dpconfig.domain.domain_errors import CompileError, ScriptTooLargeError
from dpconfig.service_layer import compile_service, save_flow, syntax_check


SCRIPTS = {0: 'USE_STDLIB\nMEMSET(0, 0, 4)\n', 3: 'STRING b\n', 5: 'USE_UH\ng = g + 1\n'}
HEADER = ['VAR g = 1']


class PumpError(RuntimeError):
    """What a failing pump raises."""


def _profile(name: str = 'P') -> duck_objs.dp_profile:
    profile = duck_objs.dp_profile()
    profile.name = name
    for slot, script in SCRIPTS.items():
        add_blank_key(profile, slot)
        key_at(profile, slot).name = f'K{slot}'
        key_at(profile, slot).script = script
    return profile


def _compiled(profile: duck_objs.dp_profile) -> list[bool]:
    return [key_at(profile, slot).binary_array is not None for slot in SCRIPTS]


def test_after_key_runs_once_behind_every_compiled_key() -> None:
    first, second = _profile('A'), _profile('B')
    seen: list[list[bool]] = []
    compile_service.compile_all_scripts(
        [first, second], make_setting(HEADER), lambda: seen.append(_compiled(first) + _compiled(second))
    )
    assert seen == [[True] * done + [False] * (6 - done) for done in range(1, 7)]


def test_after_key_is_not_called_for_the_key_that_fails() -> None:
    profile = _profile()
    key_at(profile, 3).script = 'nope = 1\n'
    calls: list[int] = []
    with pytest.raises(CompileError, match=r'Key \[K3\]'):
        compile_service.compile_all_scripts([profile], make_setting(HEADER), lambda: calls.append(1))
    assert calls == [1]


def test_after_key_is_not_called_for_a_key_that_is_too_large(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(compile_service, 'MAX_BIN_SIZE', 1)
    calls: list[int] = []
    with pytest.raises(ScriptTooLargeError):
        compile_service.compile_all_scripts([_profile()], make_setting(HEADER), lambda: calls.append(1))
    assert calls == []


def test_an_error_in_after_key_is_not_a_compile_error() -> None:
    def broken() -> None:
        raise PumpError

    with pytest.raises(PumpError):
        compile_service.compile_all_scripts([_profile()], make_setting(HEADER), broken)


def test_a_live_syntax_check_between_keys_does_not_change_the_bytecode() -> None:
    """The 500 ms timer runs in such a pump and compiles the shown script."""
    setting = make_setting(HEADER)
    plain, pumped = _profile(), _profile()
    results: list[bool] = []

    def live_check() -> None:
        for script in (*SCRIPTS.values(), 'nope = 1\n'):
            imports = compile_service.build_import_dict(setting)
            results.append(syntax_check.check_listing(script.split('\n'), imports).is_success)

    compile_service.compile_all_scripts([plain], setting)
    compile_service.compile_all_scripts([pumped], setting, live_check)
    assert results == [True, True, True, False] * 3
    assert [key_at(pumped, slot).binary_array for slot in SCRIPTS] == [
        key_at(plain, slot).binary_array for slot in SCRIPTS
    ]


def test_save_shows_compiling_and_pumps_between_keys_before_it_shows_saving(tmp_path: Path) -> None:
    gui = GuiStub()
    state = make_session(profiles=[_profile()], settings=make_setting(HEADER))
    run = make_save_run(tmp_path, gui, state, pump=partial(gui.events.append, '<pump>'))
    assert save_flow.save_everything(state, run.ports, str(tmp_path / 'out'), DuckyPadDevice()) is True
    assert gui.events[:7] == ['Compiling...', '<update>', '<pump>', '<pump>', '<pump>', 'Saving...', '<update>']
    assert '<pump>' not in gui.events[7:]


def test_a_failed_compile_does_not_leave_compiling_in_the_status(tmp_path: Path) -> None:
    profile = _profile()
    key_at(profile, 0).script = 'nope = 1\n'
    gui = GuiStub()
    state = make_session(profiles=[profile], settings=make_setting(HEADER))
    run = make_save_run(tmp_path, gui, state)
    assert save_flow.save_everything(state, run.ports, str(tmp_path / 'out'), DuckyPadDevice()) is False
    assert (len(gui.errors), gui.events) == (1, ['Compiling...', '<update>', 'Save FAILED!'])
    assert not (tmp_path / 'out').exists()
