"""fw_window.check with pre-release firmware versions (B44 fixed)."""

import pytest

from dpconfig.domain import fw_window
from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD


@pytest.mark.parametrize('model', [DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD])
@pytest.mark.parametrize(
    ('version', 'expected'),
    [
        ('3.0.0-beta', fw_window.FwStatus.TOO_LOW),
        ('3.0.1-rc.1', fw_window.FwStatus.OK),
        ('3.10.0-beta', fw_window.FwStatus.OK),
        ('3.10.0rc2', fw_window.FwStatus.OK),
        ('3.10.1-beta', fw_window.FwStatus.TOO_HIGH),
        ('2.9.9', fw_window.FwStatus.TOO_LOW),
        ('3.0.0', fw_window.FwStatus.OK),
        ('3.10.0', fw_window.FwStatus.OK),
        ('3.10.1', fw_window.FwStatus.TOO_HIGH),
    ],
)
def test_pre_release_firmware_is_placed_in_the_window_b44(
    model: int, version: str, expected: fw_window.FwStatus
) -> None:
    assert fw_window.check(model, version) is expected


def test_malformed_version_still_raises() -> None:
    with pytest.raises(ValueError, match='invalid literal'):
        fw_window.check(DP_MODEL_DUCKYPAD_PRO, '3.x.0')


# Firmware fork builds keep upstream's major and minor and count builds in the patch from 101
# (msetsma/duckyPad-Pro doc/fork_plan.md §3, the same scheme in msetsma/duckyPad).
FORK_FIRST_PATCH = 101
SUPPORTED_MINORS = range(11)  # 3.0 to 3.10, the minors the window covers


def _fork_build(minor: int) -> str:
    return f'3.{minor}.{FORK_FIRST_PATCH}'


@pytest.mark.parametrize('model', [DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD])
def test_window_covers_every_supported_minor(model: int) -> None:
    window = fw_window.FW_WINDOWS[model]
    assert (window.min_version, window.max_version) == (f'3.{SUPPORTED_MINORS[0]}.0', f'3.{SUPPORTED_MINORS[-1]}.0')


@pytest.mark.parametrize('model', [DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD])
@pytest.mark.parametrize(
    'minor',
    [
        *SUPPORTED_MINORS[:-1],
        pytest.param(
            SUPPORTED_MINORS[-1],
            marks=pytest.mark.xfail(
                strict=True, reason='B187: the window ends at 3.10.0, so a fork build 3.10.101 is TOO_HIGH'
            ),
        ),
    ],
)
def test_fork_build_of_each_supported_minor_passes_the_window(model: int, minor: int) -> None:
    assert fw_window.check(model, _fork_build(minor)) is fw_window.FwStatus.OK


def test_fork_build_of_the_last_minor_is_too_high_b187() -> None:
    """B187 pinned: today's behaviour, until the owner decides how far the window reaches."""
    assert fw_window.check(DP_MODEL_DUCKYPAD_PRO, _fork_build(SUPPORTED_MINORS[-1])) is fw_window.FwStatus.TOO_HIGH
