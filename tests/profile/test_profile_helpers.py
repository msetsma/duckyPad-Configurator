"""Pure helpers: name cleaning (``profile_store``) and key-index maps (``key_layout``)."""

import pytest
from profile_support import check_golden

from dpconfig.adapters.profile_store import clean_input
from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD
from dpconfig.domain.dp_constants import MAX_PROFILE_NAME_LEN
from dpconfig.domain.key_layout import DP20_TO_DP24_LOOKUP_0IDX, DP24_TO_DP20_LOOKUP_1IDX, get_appropriate_key_index


UNKNOWN_DEVICE = 255


@pytest.mark.parametrize(
    ('raw', 'limit', 'is_filename', 'expected'),
    [
        ('My Profile', MAX_PROFILE_NAME_LEN, True, 'My Profile'),
        ('  lots   of    space  ', None, True, 'lots of space'),
        ('a<b>c:d"e/f\\g|h?i*j', None, True, 'abcdefghij'),
        ('a<b>c:d"e/f\\g|h?i*j', None, False, 'a<b>c:d"e/f\\g|h?i*j'),
        ('Café 日本 ok', None, True, 'Caf ok'),
        ('tab\there\nnewline', None, True, 'tabherenewline'),
        ('0123456789abcdefXYZ', MAX_PROFILE_NAME_LEN, True, '0123456789abcdef'),
        ('fifteen chars  x', MAX_PROFILE_NAME_LEN, True, 'fifteen chars x'),
        ('abcdefghijklmno  ', MAX_PROFILE_NAME_LEN, True, 'abcdefghijklmno'),
        ('', MAX_PROFILE_NAME_LEN, True, ''),
        ('<<>>', None, True, ''),
        ('~tilde~', None, True, '~tilde~'),
    ],
)
def test_clean_input(raw: str, limit: int | None, is_filename: bool, expected: str) -> None:
    assert clean_input(raw, limit, is_filename=is_filename) == expected


def test_lookup_tables() -> None:
    assert dict(DP24_TO_DP20_LOOKUP_1IDX) == {
        1: 1,
        2: 2,
        3: 3,
        5: 4,
        6: 5,
        7: 6,
        9: 7,
        10: 8,
        11: 9,
        13: 10,
        14: 11,
        15: 12,
        17: 13,
        18: 14,
        19: 15,
    }
    assert dict(DP20_TO_DP24_LOOKUP_0IDX) == {dp20 - 1: dp24 - 1 for dp24, dp20 in DP24_TO_DP20_LOOKUP_1IDX.items()}


def test_pro_target_is_identity() -> None:
    assert [get_appropriate_key_index(n, DP_MODEL_DUCKYPAD_PRO) for n in range(-1, 70)] == list(range(-1, 70))


@pytest.mark.parametrize('device_type', [DP_MODEL_OG_DUCKYPAD, UNKNOWN_DEVICE])
def test_non_pro_target_uses_2020_map(device_type: int) -> None:
    """B6: unknown (255) is treated like a 2020 (Connect no longer leaves it set, see test_connect_restore)."""
    mapped = {n: get_appropriate_key_index(n, device_type) for n in range(1, 69)}
    assert {n: m for n, m in mapped.items() if m is not None} == dict(DP24_TO_DP20_LOOKUP_1IDX)


CLEAN_INPUT_RAWS = (
    'My Profile',
    '  a   b  ',
    r'a<b>c:d"e/f\g|h?i*j',
    'Café 日本 ok',
    'tab\there',
    '0123456789abcdefXYZ',
)
INDEX_DEVICES = (DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD, UNKNOWN_DEVICE)


def test_clean_input_matrix_matches_golden() -> None:
    """Every raw name with and without the length limit, as a file name and as free text."""
    rows = [
        {
            'raw': raw,
            'limit': limit,
            'is_filename': is_filename,
            'result': clean_input(raw, limit, is_filename=is_filename),
        }
        for raw in CLEAN_INPUT_RAWS
        for limit in (None, MAX_PROFILE_NAME_LEN)
        for is_filename in (True, False)
    ]
    check_golden('helpers/clean_input.json', rows)


def test_key_layout_matches_golden() -> None:
    """Both lookup tables and the key number written for every index on each target (B6, B13)."""
    data = {
        'dp24_to_dp20_lookup_1idx': {str(k): v for k, v in DP24_TO_DP20_LOOKUP_1IDX.items()},
        'dp20_to_dp24_lookup_0idx': {str(k): v for k, v in DP20_TO_DP24_LOOKUP_0IDX.items()},
        'key_index_by_device': {
            str(device): {str(n): get_appropriate_key_index(n, device) for n in range(-2, 72)}
            for device in INDEX_DEVICES
        },
    }
    check_golden('helpers/key_layout.json', data)
