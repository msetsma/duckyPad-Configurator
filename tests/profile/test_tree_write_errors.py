"""Which errors of the tree write end in the "Save Failed" dialog (B77, B78, fixed).

``write_profile_tree`` used to wrap every ``Exception`` in ``SaveError``. Now it
wraps the errors real input can cause, and a programming error propagates.
Either way Save stops before the sync.
"""

from collections.abc import Callable
from pathlib import Path

import pytest
from app_state_support import make_session
from profile_support import add_blank_key, key_at, make_setting
from save_fakes import RecordingGui, make_save_run

from dpconfig.adapters import profile_store
from dpconfig.adapters.profile_store import SaveHooks, SaveTarget
from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD
from dpconfig.domain.domain_errors import SaveError
from dpconfig.domain.duck_objs import dp_profile
from dpconfig.service_layer.compile_service import compile_all_scripts


LONE_SURROGATE = '\udce9'
PRO_ONLY_SLOT = 3


def _profile(name: str = 'P', slot: int = 0) -> dp_profile:
    profile = dp_profile()
    profile.name = name
    add_blank_key(profile, slot)
    key_at(profile, slot).name = 'K'
    return profile


def _compiled(profile: dp_profile) -> dp_profile:
    compile_all_scripts([profile], make_setting())
    return profile


def _write(
    profile: dp_profile, out: Path, hooks: SaveHooks | None = None, device_type: int = DP_MODEL_DUCKYPAD_PRO
) -> None:
    target = SaveTarget(save_path=str(out), device_type=device_type)
    profile_store.write_profile_tree([profile], make_setting(), target, hooks or SaveHooks())


def test_b77_an_uncompiled_key_fails_before_any_write(tmp_path: Path) -> None:
    profile = _profile()
    with pytest.raises(SaveError) as caught:
        _write(profile, tmp_path / 'out')
    assert str(caught.value) == 'Save Failed:\n\nProfile [P] Key [K] is not compiled.'
    assert not (tmp_path / 'out').exists()
    assert profile.path is None


def test_b77_an_uncompiled_key_the_target_has_no_slot_for_does_not_matter(tmp_path: Path) -> None:
    _write(_profile(slot=PRO_ONLY_SLOT), tmp_path / 'out', device_type=DP_MODEL_OG_DUCKYPAD)
    assert [path.name for path in (tmp_path / 'out' / 'profile_P').iterdir()] == ['config.txt']


def _not_utf8_name(tmp_path: Path) -> tuple[dp_profile, Path]:
    return _compiled(_profile(f'caf{LONE_SURROGATE}')), tmp_path / 'out'


def _not_utf8_key_name(tmp_path: Path) -> tuple[dp_profile, Path]:
    profile = _compiled(_profile())
    key_at(profile, 0).name = LONE_SURROGATE
    return profile, tmp_path / 'out'


def _nul_in_name(tmp_path: Path) -> tuple[dp_profile, Path]:
    return _compiled(_profile('a\0b')), tmp_path / 'out'


def _target_is_a_file(tmp_path: Path) -> tuple[dp_profile, Path]:
    (tmp_path / 'out').write_bytes(b'')
    return _compiled(_profile()), tmp_path / 'out'


def _folder_exists(tmp_path: Path) -> tuple[dp_profile, Path]:
    (tmp_path / 'out' / 'profile_P').mkdir(parents=True)
    return _compiled(_profile()), tmp_path / 'out'


@pytest.mark.parametrize(
    ('build', 'cause'),
    [
        (_not_utf8_name, UnicodeEncodeError),
        (_not_utf8_key_name, UnicodeEncodeError),
        (_nul_in_name, (ValueError, OSError)),
        (_target_is_a_file, FileExistsError),
        (_folder_exists, FileExistsError),
    ],
)
def test_b78_a_real_write_error_is_a_save_error(
    build: Callable[[Path], tuple[dp_profile, Path]],
    cause: type[Exception] | tuple[type[Exception], ...],
    tmp_path: Path,
) -> None:
    profile, out = build(tmp_path)
    with pytest.raises(SaveError) as caught:
        _write(profile, out)
    assert isinstance(caught.value.__cause__, cause)
    assert str(caught.value) == f'Save Failed:\n\n{caught.value.__cause__}'


def _failing_hooks(error: Exception) -> SaveHooks:
    def status(message: str) -> None:
        del message
        raise error

    return SaveHooks(status=status)


def test_b78_a_full_disk_while_a_file_is_open_is_a_save_error(tmp_path: Path) -> None:
    error = OSError(28, 'No space left on device')
    with pytest.raises(SaveError, match=r'^Save Failed:\n\n\[Errno 28\] No space left on device$') as caught:
        _write(_compiled(_profile()), tmp_path / 'out', _failing_hooks(error))
    assert caught.value.__cause__ is error


@pytest.mark.parametrize('error', [TypeError('bug'), AttributeError('bug'), KeyError('bug'), AssertionError('bug')])
def test_b78_a_programming_error_propagates(error: Exception, tmp_path: Path) -> None:
    with pytest.raises(type(error)) as caught:
        _write(_compiled(_profile()), tmp_path / 'out', _failing_hooks(error))
    assert caught.value is error


@pytest.mark.parametrize('error', [OSError('disk gone'), TypeError('bug')])
def test_b78_save_never_syncs_after_a_failed_write(error: Exception, tmp_path: Path) -> None:
    """``save_click`` with the real tree write: an expected error shows its dialogs, a bug propagates."""
    (tmp_path / 'device').mkdir()
    state = make_session(profiles=[_profile()], root_path=str(tmp_path / 'device'))
    state.device.device_type = DP_MODEL_DUCKYPAD_PRO

    class FailingGui(RecordingGui):
        """Raises ``error`` at the first file the tree write reports."""

        def set(self, text: str, /) -> None:
            super().set(text)
            if text.startswith('Writing '):
                raise error

    gui = FailingGui()
    run = make_save_run(tmp_path, gui, state)
    if isinstance(error, OSError):
        run.save_click()
        expected = ['error:Save Failed:\n\ndisk gone', 'error:Backup save failed']
    else:
        with pytest.raises(TypeError, match='bug'):
            run.save_click()
        expected = []
    assert [call for call in gui.calls if not call.startswith('status:')] == expected
    assert list((tmp_path / 'device').iterdir()) == []
