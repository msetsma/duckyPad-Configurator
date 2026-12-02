"""fw_window.check with pre-release firmware versions (B44 fixed)."""

import pytest

import fw_window
from device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD


@pytest.mark.parametrize('model', [DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD])
@pytest.mark.parametrize(
    ('version', 'expected'),
    [
        # A pre-release used to raise ValueError out of the Connect gate; it now sorts
        # below its release, so the window 3.0.0..3.10.0 holds 3.10.0-beta but not 3.0.0-beta.
        ('3.0.0-beta', fw_window.FwStatus.TOO_LOW),
        ('3.0.1-rc.1', fw_window.FwStatus.OK),
        ('3.10.0-beta', fw_window.FwStatus.OK),
        ('3.10.0rc2', fw_window.FwStatus.OK),
        ('3.10.1-beta', fw_window.FwStatus.TOO_HIGH),
        # Plain versions are unchanged.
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
