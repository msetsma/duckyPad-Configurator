"""Pure helpers copied from duckypad_config.py: name cleaning and key-index maps."""

import pytest
from legacy_oracle import (
    clean_input,
    dp20_to_dp24_lookup_0idx,
    dp24_to_dp20_lookup_1idx,
    get_appropriate_key_index,
    make_dp_type,
)

from hid_common import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD
from shared import MAX_PROFILE_NAME_LEN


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
    assert clean_input(raw, limit, is_filename) == expected


def test_lookup_tables() -> None:
    assert dp24_to_dp20_lookup_1idx == {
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
    assert dp20_to_dp24_lookup_0idx == {dp20 - 1: dp24 - 1 for dp24, dp20 in dp24_to_dp20_lookup_1idx.items()}


def test_pro_target_is_identity() -> None:
    dp_obj = make_dp_type(DP_MODEL_DUCKYPAD_PRO)
    assert [get_appropriate_key_index(n, dp_obj) for n in range(-1, 70)] == list(range(-1, 70))


@pytest.mark.parametrize('device_type', [DP_MODEL_OG_DUCKYPAD, UNKNOWN_DEVICE])
def test_non_pro_target_uses_2020_map(device_type: int) -> None:
    """B6: unknown (255) is treated like a 2020."""
    dp_obj = make_dp_type(device_type)
    mapped = {n: get_appropriate_key_index(n, dp_obj) for n in range(1, 69)}
    assert {n: m for n, m in mapped.items() if m is not None} == dp24_to_dp20_lookup_1idx
