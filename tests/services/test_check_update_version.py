"""Characterize check_update.versiontuple, including B44 (no pre-release tags)."""

import pytest

import check_update
from services.golden import assert_golden_json


VERSION_INPUTS = [
    '1.2.3',
    'v1.2.3',
    'vv1.2.3v',
    '3.10.0',
    '3.9.12',
    '10',
    '0.0.0',
    '01.002.3',
    ' 1.2.3 ',
    '1.2.3.4.5',
    'V1.2.3',
    '1.2.3-beta',
    '1.2.3rc1',
    'v4.0.3-beta.1',
    '1..2',
    '',
    'v',
    '1.2.x',
]


def _describe(version: str) -> dict[str, object]:
    try:
        parsed = check_update.versiontuple(version)
    except ValueError as exc:
        return {'error': type(exc).__name__}
    return {'tuple': list(parsed)}


def test_versiontuple_table_golden() -> None:
    table = {repr(v): _describe(v) for v in VERSION_INPUTS}
    assert_golden_json('versiontuple.json', table)


@pytest.mark.parametrize('tag', ['1.2.3-beta', '1.2.3rc1', 'v4.0.3-beta.1'])
def test_prerelease_tags_raise_b44(tag: str) -> None:
    # B44: versiontuple cannot parse pre-release tags; it raises ValueError.
    with pytest.raises(ValueError, match='invalid literal'):
        check_update.versiontuple(tag)


def test_versiontuple_compares_numerically() -> None:
    assert check_update.versiontuple('3.10.0') > check_update.versiontuple('3.9.0')
    assert check_update.versiontuple('v1.2') < check_update.versiontuple('1.2.0')


def test_firmware_urls_are_unchanged() -> None:
    assert_golden_json(
        'check_update_urls.json',
        {
            'pc_app_release_url': check_update.pc_app_release_url,
            'firmware_url_dpp': check_update.firmware_url_dpp,
            'firmware_url_dp20': check_update.firmware_url_dp20,
        },
    )
