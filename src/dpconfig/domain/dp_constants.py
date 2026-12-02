"""duckyPad device and profile constants (step L1b, from ``shared``).

0 to 19: mechanical switches
20 to 25: rotary encoders
26 to 35: spare gpio pins, unused
36 to 67: expansion channels
"""

__all__ = [
    'BUTTON_RE1_CCW',
    'BUTTON_RE1_CW',
    'BUTTON_RE1_PUSH',
    'BUTTON_RE2_CCW',
    'BUTTON_RE2_CW',
    'BUTTON_RE2_PUSH',
    'CHANNELS_PER_EXPANSION_MODULE',
    'EXP_BUTTON_START',
    'KEY_NAME_MAX_CHAR_PER_LINE',
    'MAX_EXPANSION_CHANNEL',
    'MAX_EXPANSION_MODULE_COUNT',
    'MAX_KEY_COUNT',
    'MAX_PROFILE_COUNT',
    'MAX_PROFILE_COUNT_DP20',
    'MAX_PROFILE_COUNT_PRO',
    'MAX_PROFILE_NAME_LEN',
    'MECH_OBSW_COUNT',
    'ONBOARD_SPARE_GPIO_COUNT',
    'ROTARY_ENCODER_SW_COUNT',
    'STDLIB_SOURCE_TAG_NO_SPACE',
    'SW_MATRIX_NUM_COLS',
    'SW_MATRIX_NUM_ROWS',
    'USER_HEADER_SOURCE_TAG_NO_SPACE',
    'is_expansion_button',
    'is_rotary_encoder_button',
    'profile_info_dot_txt',
    'user_header_dot_txt',
]

# In UTF-8 bytes. Both firmwares keep the newline after a 16-byte name in profile_info.txt and skip the profile.
MAX_PROFILE_NAME_LEN = 15
MAX_EXPANSION_MODULE_COUNT = 4
CHANNELS_PER_EXPANSION_MODULE = 8
MAX_EXPANSION_CHANNEL = MAX_EXPANSION_MODULE_COUNT * CHANNELS_PER_EXPANSION_MODULE

BUTTON_RE1_CW = 20
BUTTON_RE1_CCW = 21
BUTTON_RE1_PUSH = 22
BUTTON_RE2_CW = 23
BUTTON_RE2_CCW = 24
BUTTON_RE2_PUSH = 25

EXP_BUTTON_START = 36


def is_rotary_encoder_button(key_index_start_from_0: int) -> bool:
    """True for the six rotary-encoder slots (20 to 25)."""
    return BUTTON_RE1_CW <= key_index_start_from_0 <= BUTTON_RE2_PUSH


def is_expansion_button(key_index_start_from_0: int) -> bool:
    """True for the expansion-channel slots (36 to 67)."""
    return EXP_BUTTON_START <= key_index_start_from_0 < EXP_BUTTON_START + MAX_EXPANSION_CHANNEL


KEY_NAME_MAX_CHAR_PER_LINE = 7

SW_MATRIX_NUM_COLS = 4
SW_MATRIX_NUM_ROWS = 5
MECH_OBSW_COUNT = SW_MATRIX_NUM_COLS * SW_MATRIX_NUM_ROWS
ROTARY_ENCODER_SW_COUNT = 6
ONBOARD_SPARE_GPIO_COUNT = 10
# The highest profile number the app reads: older versions saved up to 64 profiles.
MAX_PROFILE_COUNT = 64
# The firmware loads numbers below its MAX_PROFILES (2020: 32, Pro: 64), and Save numbers profiles from 1.
MAX_PROFILE_COUNT_DP20 = 31
MAX_PROFILE_COUNT_PRO = 63
MAX_KEY_COUNT = MECH_OBSW_COUNT + ROTARY_ENCODER_SW_COUNT + ONBOARD_SPARE_GPIO_COUNT + MAX_EXPANSION_CHANNEL

profile_info_dot_txt = 'profile_info.txt'
user_header_dot_txt = 'user_header.txt'
STDLIB_SOURCE_TAG_NO_SPACE = 'USE_STDLIB'
USER_HEADER_SOURCE_TAG_NO_SPACE = 'USE_UH'
