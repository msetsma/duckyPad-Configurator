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


# B187 fixed: a fork build numbers its versions on its own (owner decision 2026-12-10) and is
# placed by the fork API byte of the info reply, never by the version window.
FORK_VERSIONS = ['1.0.0', '0.0.1', '3.0.101', '3.10.101', '4.0.0', '255.255.255']


def _pad(model: int, version: str, fork_api: int | None) -> dict[str, object]:
    info: dict[str, object] = {'dp_model': model, 'fw_version': version}
    return info if fork_api is None else {**info, 'fork_api': fork_api}


@pytest.mark.parametrize('model', [DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD])
@pytest.mark.parametrize('version', FORK_VERSIONS)
def test_a_fork_build_is_ok_whatever_its_version_b187(model: int, version: str) -> None:
    assert fw_window.check_device(_pad(model, version, fw_window.FORK_API_MAX)) is fw_window.FwStatus.OK


@pytest.mark.parametrize('model', [DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD])
def test_a_newer_fork_api_is_too_high(model: int) -> None:
    pad = _pad(model, '1.0.0', fw_window.FORK_API_MAX + 1)
    assert fw_window.check_device(pad) is fw_window.FwStatus.TOO_HIGH


@pytest.mark.parametrize('fork_api', [None, fw_window.STOCK_FORK_API])
@pytest.mark.parametrize(
    ('version', 'expected'),
    [
        ('2.9.9', fw_window.FwStatus.TOO_LOW),
        ('3.3.5', fw_window.FwStatus.OK),
        ('3.10.101', fw_window.FwStatus.TOO_HIGH),
    ],
)
def test_stock_firmware_keeps_the_version_window(
    fork_api: int | None, version: str, expected: fw_window.FwStatus
) -> None:
    assert fw_window.check_device(_pad(DP_MODEL_DUCKYPAD_PRO, version, fork_api)) is expected


@pytest.mark.parametrize('fork_api', [None, 0, 1])
def test_an_unknown_model_is_unknown_also_for_a_fork(fork_api: int | None) -> None:
    assert fw_window.check_device(_pad(99, 'not a version', fork_api)) is fw_window.FwStatus.UNKNOWN


@pytest.mark.parametrize('value', ['1', None, 1.0])
def test_a_fork_api_that_is_not_an_int_counts_as_stock(value: object) -> None:
    assert fw_window.fork_api_of({'fork_api': value}) == fw_window.STOCK_FORK_API
