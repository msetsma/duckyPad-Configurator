"""Characterize check_update.versiontuple (numbers only) and version_key (pre-release tags, B44)."""

import itertools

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


def test_versiontuple_compares_numerically() -> None:
    assert check_update.versiontuple('3.10.0') > check_update.versiontuple('3.9.0')
    assert check_update.versiontuple('v1.2') < check_update.versiontuple('1.2.0')


# Every VERSION_INPUTS entry versiontuple parses, in ascending order of version.
PLAIN_ASCENDING = ['0.0.0', 'v1.2', '1.2.3', '01.002.3', '1.2.3.4.5', '3.9.12', '3.10.0', '10']


@pytest.mark.parametrize('version', [v for v in VERSION_INPUTS if 'error' not in _describe(v)])
def test_version_key_of_plain_version_wraps_versiontuple(version: str) -> None:
    # B44 fix keeps every version that parsed before: same numbers, release rank 1.
    assert check_update.version_key(version) == (check_update.versiontuple(version), 1, ())


def test_version_key_keeps_plain_ordering() -> None:
    for older, newer in itertools.pairwise(PLAIN_ASCENDING):
        assert (check_update.version_key(older) < check_update.version_key(newer)) == (
            check_update.versiontuple(older) < check_update.versiontuple(newer)
        )
    assert check_update.version_key('1.2.3') == check_update.version_key('01.002.3')


@pytest.mark.parametrize(
    'ascending',
    [
        [
            '1.2.3-alpha',
            '1.2.3-alpha.1',
            '1.2.3-alpha.beta',
            '1.2.3-beta',
            '1.2.3-beta.2',
            '1.2.3-beta.11',
            '1.2.3-rc.1',
            '1.2.3',
        ],
        ['1.10.0b1', '1.10.0rc1', '1.10.0rc2', '1.10.0rc10', '1.10.0', '1.10.1-dev', '1.10.1'],
        ['v4.0.2', 'v4.0.3-beta.1', '4.0.3', 'v4.1.0-beta'],
    ],
)
def test_pre_release_sorts_below_its_release_b44(ascending: list[str]) -> None:
    keys = [check_update.version_key(v) for v in ascending]
    assert keys == sorted(keys)
    assert len(set(keys)) == len(keys)


def test_version_key_keeps_trailing_v_of_pre_release_b44() -> None:
    assert check_update.version_key('1.0.0-dev') != check_update.version_key('1.0.0-de')
    assert check_update.version_key('1.0.0-dev') == ((1, 0, 0), 0, ((1, 0, 'dev'),))
    assert check_update.version_key('1.0.0-v') == ((1, 0, 0), 0, ((1, 0, 'v'),))
    assert check_update.version_key('v1.0.0dev') == ((1, 0, 0), 0, ((1, 0, 'dev'),))


@pytest.mark.parametrize(
    'version', ['', 'v', '1..2', '1.2.x', 'V1.2.3', '1.2.3-', '1.2.3-beta..1', '-beta', '1.2.3_rc1']
)
def test_version_key_still_rejects_malformed(version: str) -> None:
    with pytest.raises(ValueError, match=r'.'):
        check_update.version_key(version)


def test_firmware_urls_are_unchanged() -> None:
    assert_golden_json(
        'check_update_urls.json',
        {
            'pc_app_release_url': check_update.pc_app_release_url,
            'firmware_url_dpp': check_update.firmware_url_dpp,
            'firmware_url_dp20': check_update.firmware_url_dp20,
        },
    )
