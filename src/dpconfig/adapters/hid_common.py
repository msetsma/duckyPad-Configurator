import logging
import sys
from collections.abc import Sequence
from datetime import datetime

import hid

from dpconfig.adapters import hid_open, hid_transport
from dpconfig.adapters.console_log import console


__all__ = [
    'DUCKYPAD_TO_PC_HID_BUF_SIZE',
    'HID_RESPONSE_BUSY',
    'HID_RESPONSE_EOF',
    'HID_RESPONSE_ERROR',
    'HID_RESPONSE_OK',
    'INFO_CAPABILITIES_BYTE',
    'INFO_FORK_API_BYTE',
    'PC_TO_DUCKYPAD_HID_BUF_SIZE',
    'all_dp_pids',
    'dp20_pid',
    'dpp_pid',
    'duckypad_sync_rtc',
    'get_all_dp_info',
    'get_duckypad_path',
    'get_empty_pc_to_duckypad_buf',
    'get_timestamp_and_utc_offset',
    'hid_txrx',
    'is_duckypad_pid',
    'make_dp_info_dict',
    'query_info',
    'scan_duckypads',
]

_logger = logging.getLogger(__name__)

dp20_pid = 0xd11c
dpp_pid = 0xd11d
all_dp_pids = [dp20_pid, dpp_pid]

def is_duckypad_pid(this_pid):
    return this_pid in all_dp_pids

def get_duckypad_path():
    dp_path_list = set()
    if 'win32' in sys.platform:
        for device_dict in hid.enumerate():
            if device_dict['vendor_id'] == 0x0483 and \
            is_duckypad_pid(device_dict['product_id']) and \
            device_dict['usage'] == 58:
                dp_path_list.add(device_dict['path'])
    else:
        for device_dict in hid.enumerate():
            if device_dict['vendor_id'] == 0x0483 and \
            is_duckypad_pid(device_dict['product_id']):
                dp_path_list.add(device_dict['path'])
    return list(dp_path_list)

PC_TO_DUCKYPAD_HID_BUF_SIZE = 64
DUCKYPAD_TO_PC_HID_BUF_SIZE = 64

HID_RESPONSE_OK = 0
HID_RESPONSE_ERROR = 1
HID_RESPONSE_BUSY = 2
HID_RESPONSE_EOF = 3

# Info reply bytes the firmware forks fill (0 on stock firmware): capability bits and the fork API version.
INFO_CAPABILITIES_BYTE = 20
INFO_FORK_API_BYTE = 21


def _reply_byte(hid_msg: Sequence[int], index: int) -> int:
    return hid_msg[index] if len(hid_msg) > index else 0


def make_dp_info_dict(hid_msg, hid_path):
    this_dict = {}
    this_dict['fw_version'] = f"{hid_msg[3]}.{hid_msg[4]}.{hid_msg[5]}"
    this_dict['dp_model'] = hid_msg[6]
    serial_number_uint32_t = int.from_bytes(hid_msg[7:11], byteorder='big')
    this_dict['serial'] = f'{serial_number_uint32_t:08X}'.upper()
    this_dict['capabilities'] = _reply_byte(hid_msg, INFO_CAPABILITIES_BYTE)
    this_dict['fork_api'] = _reply_byte(hid_msg, INFO_FORK_API_BYTE)
    this_dict['hid_path'] = hid_path
    this_dict['hid_msg'] = hid_msg
    return this_dict

def query_info(this_path: bytes) -> list[int]:
    """Send the info query (opcode 0) to one path; DeviceTimeoutError when it does not answer (B11)."""
    myh = hid.device()
    hid_open.open_path(myh, this_path)
    try:
        return hid_transport.exchange(myh, get_empty_pc_to_duckypad_buf(), 'reading device info')
    finally:
        myh.close()

def get_all_dp_info(dp_path_list):
    dp_info_list = []
    for this_path in dp_path_list:
        result = query_info(this_path)
        if result[2] != HID_RESPONSE_OK:
            continue
        this_dict = make_dp_info_dict(result, this_path)
        dp_info_list.append(this_dict)
    return dp_info_list

def scan_duckypads():
    all_dp_paths = get_duckypad_path()
    if len(all_dp_paths) == 0:
        return []
    try:
        dp_info_list = get_all_dp_info(all_dp_paths)
    except Exception:
        return None
    dp_info_list = sorted(dp_info_list, key=lambda tup: tup['serial'])
    return dp_info_list

def get_empty_pc_to_duckypad_buf():
    ptd_buf = [0] * PC_TO_DUCKYPAD_HID_BUF_SIZE
    ptd_buf[0] = 5   # HID Usage ID
    return ptd_buf

def hid_txrx(buf_64b, hid_obj):
    hid_obj.write(buf_64b)
    # B11
    duckypad_to_pc_buf = hid_obj.read(DUCKYPAD_TO_PC_HID_BUF_SIZE, hid_transport.READ_TIMEOUT_MS)
    return duckypad_to_pc_buf

def get_timestamp_and_utc_offset():
    now = datetime.now().astimezone()
    unix_timestamp = int(now.timestamp())
    utc_offset_minutes = int(now.utcoffset().total_seconds() // 60)
    return unix_timestamp, utc_offset_minutes

def duckypad_sync_rtc(hid_path):
    pc_to_duckypad_buf = get_empty_pc_to_duckypad_buf()
    unix_ts, utc_offset_minutes = get_timestamp_and_utc_offset()
    unix_ts_u8_list = list(unix_ts.to_bytes(4, 'little', signed=False))
    utc_offset_u8_list = list(utc_offset_minutes.to_bytes(2, 'little', signed=True))
    pc_to_duckypad_buf[2] = 0x1A    # Command: Set RTC
    pc_to_duckypad_buf[3] = unix_ts_u8_list[0]
    pc_to_duckypad_buf[4] = unix_ts_u8_list[1]
    pc_to_duckypad_buf[5] = unix_ts_u8_list[2]
    pc_to_duckypad_buf[6] = unix_ts_u8_list[3]
    pc_to_duckypad_buf[7] = utc_offset_u8_list[0]
    pc_to_duckypad_buf[8] = utc_offset_u8_list[1]
    _logger.debug('duckypad_sync_rtc packet: %s', pc_to_duckypad_buf)
    myh = hid.device()
    hid_open.open_path(myh, hid_path)
    try:
        result = hid_txrx(pc_to_duckypad_buf, myh)
    finally:
        myh.close()
    console.info('duckypad_sync_rtc: %s', result)
